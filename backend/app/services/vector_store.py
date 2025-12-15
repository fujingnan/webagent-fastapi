"""Milvus Lite powered vector storage."""

from __future__ import annotations

import logging
import os
import threading
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np
import chromadb
from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    connections,
    utility,
)
from sentence_transformers import SentenceTransformer

from app.config import get_settings

settings = get_settings()
project_root = Path(__file__).parent.parent.parent.parent.absolute()
embedding_model_dir = project_root / "storage/models/embedding/bge-large-zh-v1.5"

# ✅ 确保storage目录存在
storage_dir = project_root / "storage"
storage_dir.mkdir(exist_ok=True)
milvus_dir = storage_dir / "milvus"
milvus_dir.mkdir(exist_ok=True)
chroma_dir = storage_dir / "chroma"
chroma_dir.mkdir(exist_ok=True)

# ✅ 明确指定 .db 文件路径
milvus_path = settings.milvus_path or "storage/milvus/milvus.db"
if not milvus_path.endswith('.db'):
    milvus_path += '.db'
MILVUS_DB_PATH = project_root / milvus_path

# ✅ 确保milvus.db文件的目录存在
MILVUS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
# ✅ Milvus Lite 只能识别本地文件路径，不能带 sqlite:// 前缀
MILVUS_URI = str(MILVUS_DB_PATH)
MILVUS_URI_CACHE = MILVUS_DB_PATH.with_suffix(".uri")


@dataclass(slots=True)
class VectorHit:
    page_id: int
    score: float


def _load_cached_milvus_uri() -> Optional[str]:
    if MILVUS_URI_CACHE.exists():
        try:
            cached = MILVUS_URI_CACHE.read_text(encoding="utf-8").strip()
            return cached or None
        except OSError:
            return None
    return None


def _cache_milvus_uri(address: str, logger: logging.Logger) -> None:
    if not address:
        return
    try:
        MILVUS_URI_CACHE.write_text(address, encoding="utf-8")
        logger.info("Cached Milvus Lite socket at %s", address)
    except OSError as exc:
        logger.warning("Failed to cache Milvus Lite socket: %s", exc)


def _connect_milvus_lite(logger: logging.Logger) -> None:
    """连接到 Milvus（远程服务或本地 Lite），带重试和更健壮的错误处理。"""
    max_retries = 5
    retry_delay = 2  # 秒
    is_local = getattr(settings, "milvus_host", "local") == "local"

    for attempt in range(max_retries):
        try:
            # 先断开现有连接，避免连接冲突
            if connections.has_connection("default"):
                try:
                    connections.disconnect("default")
                    logger.info("Disconnected existing Milvus connection")
                except Exception as e:
                    logger.warning(f"Failed to disconnect existing Milvus connection: {e}")

            if is_local:
                # 本地 Lite 模式下，清理无效缓存并确保文件权限
                try:
                    MILVUS_URI_CACHE.unlink(missing_ok=True)
                    logger.info("Cleaned up Milvus socket cache")
                except OSError as e:
                    logger.warning(f"Failed to clean up Milvus socket cache: {e}")

                MILVUS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
                os.chmod(MILVUS_DB_PATH.parent, 0o755)

                if MILVUS_DB_PATH.exists():
                    os.chmod(MILVUS_DB_PATH, 0o644)

                logger.info(
                    "Connecting to Milvus Lite at %s (attempt %d/%d)",
                    MILVUS_URI,
                    attempt + 1,
                    max_retries,
                )

                connections.connect(
                    alias="default",
                    uri=str(MILVUS_DB_PATH),
                    timeout=30,
                )
            else:
                host = getattr(settings, "milvus_host", "localhost")
                port = getattr(settings, "milvus_port", 19530)
                logger.info(
                    "Connecting to remote Milvus at %s:%s (attempt %d/%d)",
                    host,
                    port,
                    attempt + 1,
                    max_retries,
                )
                connections.connect(
                    alias="default",
                    host=str(host),
                    port=str(port),
                    timeout=30,
                )

            # 验证连接是否成功
            if connections.has_connection("default"):
                logger.info("Successfully connected to Milvus")
                return
            else:
                logger.warning("Milvus connection created but not found in connections list")

        except Exception as e:
            logger.warning(
                "Failed to connect to Milvus (attempt %d/%d): %s",
                attempt + 1,
                max_retries,
                e,
                exc_info=True,
            )

            if is_local and "Open local milvus failed" in str(e):
                logger.warning("Local Milvus file might be locked or corrupted, retrying...")
                if attempt == max_retries - 2:
                    backup_path = MILVUS_DB_PATH.with_suffix(".db.backup")
                    try:
                        if MILVUS_DB_PATH.exists():
                            MILVUS_DB_PATH.rename(backup_path)
                            logger.info(f"Renamed corrupted Milvus DB to {backup_path}")
                    except Exception as rename_e:
                        logger.warning(f"Failed to backup Milvus DB: {rename_e}")

            if attempt == max_retries - 1:
                raise

            import time

            time.sleep(retry_delay * (2 ** attempt))

    raise RuntimeError(f"Failed to connect to Milvus after {max_retries} attempts")


class VectorStore:
    """Wrapper around Milvus Lite for semantic search."""

    _instance: Optional["VectorStore"] = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self.collection_name = "page_embeddings"
        self.dim = 1024
        self._model_lock = threading.Lock()
        self._lock = threading.Lock()  # 添加缺失的_lock属性
        self._model: Optional[SentenceTransformer] = None

        # ✅ 确保 .db 目录存在（Path 自动处理）
        MILVUS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        print(f"📁 Milvus DB path: {MILVUS_DB_PATH}")

        # ✅ 连接 Milvus Lite —— 多进程复用 unix socket，避免重复启动
        logger = logging.getLogger(__name__)

        try:
            print(f"📁 Milvus DB path: {MILVUS_DB_PATH}")
            _connect_milvus_lite(logger)
            logger.info("Milvus Lite connected successfully.")
            print("✅ Milvus Lite connected.")
        except Exception as e:
            error_msg = f"Failed to connect Milvus at {MILVUS_DB_PATH}: {e}"
            logger.error(error_msg, exc_info=True)
            print(f"❌ {error_msg}")
            raise RuntimeError(error_msg)

        self._ensure_collection()
        self.collection = Collection(self.collection_name)
        self.collection.load()
        
        # ✅ 在初始化时预加载embedding模型
        print("📦 Loading embedding model during initialization...")
        self._model = SentenceTransformer(str(embedding_model_dir))
        print("✅ Embedding model loaded successfully.")
        
        self._initialized = True

    @property
    def model(self) -> SentenceTransformer:
        """Get embedding model (loaded during initialization)."""
        if self._model is None:
            raise RuntimeError("Embedding model not initialized. Call __init__ first.")
        return self._model

    def _ensure_collection(self) -> None:
        if utility.has_collection(self.collection_name):
            return
        fields = [
            FieldSchema(name="page_id", dtype=DataType.INT64, is_primary=True, auto_id=False),
            FieldSchema(name="site_id", dtype=DataType.INT64),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.dim),
        ]
        schema = CollectionSchema(fields, description="Web agent page embeddings")
        collection = Collection(self.collection_name, schema)
        index_params = {
            "metric_type": "IP",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128},
        }
        collection.create_index(field_name="embedding", index_params=index_params)
        collection.flush()

    def upsert_page(self, page_id: int, site_id: int, text: str) -> None:
        """Insert or update a page embedding."""
        import logging
        logger = logging.getLogger(__name__)
        
        if not text.strip():
            logger.warning(f"Empty text for page_id {page_id}, skipping upsert")
            print(f"⚠️ Empty text for page_id {page_id}, skipping upsert")
            return
        
        logger.info(f"Upserting page {page_id} with text length: {len(text)}")
        print(f"🔄 Upserting page {page_id} with text length: {len(text)}")
        
        try:
            vector = self.model.encode(text[:2000], normalize_embeddings=True)
            vector_list = vector.tolist()
        except Exception as e:
            error_msg = f"Failed to encode text for page {page_id}: {e}"
            logger.error(error_msg)
            print(f"❌ {error_msg}")
            raise RuntimeError(error_msg)
        
        with self._lock:
            try:
                # Collection is already loaded in __init__, no need to load again
                # Delete existing page if it exists
                delete_result = self.collection.delete(f"page_id == {page_id}")
                logger.info(f"Deleted existing page {page_id}: {delete_result.delete_count} records")

                # Insert new data - correct format for Milvus
                # Each field should be a list containing the values for that field
                data = [
                    [page_id],      # page_id field - list with one page_id
                    [site_id],      # site_id field - list with one site_id  
                    [vector_list]   # embedding field must be a list of vectors, even for a single record
                ]
                
                logger.info(f"Inserting data: page_id={page_id}, site_id={site_id}, vector_dim={len(vector_list)}")

                insert_result = self.collection.insert(data)
                logger.info(f"Insert result: {insert_result.primary_keys}")

                self.collection.flush()
                
                # Verify insertion by counting
                count_result = self.collection.num_entities
                logger.info(f"Total entities in collection after insert: {count_result}")
                print(f"✅ Successfully upserted page {page_id}")
                
            except Exception as e:
                error_msg = f"Failed to upsert page {page_id}: {e}"
                logger.error(error_msg, exc_info=True)
                print(f"❌ {error_msg}")
                import traceback
                traceback.print_exc()
                raise RuntimeError(error_msg)

    def search(self, site_id: int, query: str, limit: int = 5) -> List[VectorHit]:
        if not query.strip():
            return []
        vector = self.model.encode(query, normalize_embeddings=True)
        vector_list = vector.tolist()
        with self._lock:
            if not utility.has_collection(self.collection_name):
                return []
            # Collection is already loaded in __init__, no need to load again
            results = self.collection.search(
                data=[vector_list],
                anns_field="embedding",
                param={"metric_type": "IP", "params": {"nprobe": 16}},
                expr=f"site_id == {site_id}",
                limit=limit,
                output_fields=["page_id"],
            )
        hits: List[VectorHit] = []
        if not results:
            return hits
        for hit in results[0]:
            entity = hit.entity
            page_id = int(entity.get("page_id")) if entity else int(hit.id)
            hits.append(VectorHit(page_id=page_id, score=float(hit.score)))
        return hits


class ChromaVectorStore:
    """Chroma-based vector store, mainly for Windows and lightweight setups."""

    _instance: Optional["ChromaVectorStore"] = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._model_lock = threading.Lock()
        self._lock = threading.Lock()
        self._model: Optional[SentenceTransformer] = None

        chroma_host = getattr(settings, "chroma_host", "local")
        chroma_port = getattr(settings, "chroma_port", 8000)
        if chroma_host == "local":
            print(f"📁 Chroma DB path: {chroma_dir}")
            self._client = chromadb.PersistentClient(path=str(chroma_dir))
        else:
            print(f"🌐 Connecting to remote Chroma at {chroma_host}:{chroma_port}")
            self._client = chromadb.HttpClient(host=str(chroma_host), port=int(chroma_port))
        self._collection = self._client.get_or_create_collection(
            name="page_embeddings",
            metadata={"hnsw:space": "cosine"},
        )

        print("📦 Loading embedding model for ChromaVectorStore...")
        self._model = SentenceTransformer(str(embedding_model_dir))
        print("✅ Embedding model loaded for ChromaVectorStore.")

        self._initialized = True

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            raise RuntimeError("Embedding model not initialized. Call __init__ first.")
        return self._model

    def upsert_page(self, page_id: int, site_id: int, text: str) -> None:
        import logging

        logger = logging.getLogger(__name__)
        if not text.strip():
            logger.warning(f"Empty text for page_id {page_id}, skipping upsert")
            print(f"⚠️ Empty text for page_id {page_id}, skipping upsert")
            return

        logger.info(f"[ChromaVectorStore] Upserting page {page_id} with text length: {len(text)}")
        print(f"🔄 [ChromaVectorStore] Upserting page {page_id} with text length: {len(text)}")

        try:
            vector = self.model.encode(text[:2000], normalize_embeddings=True)
            vector_list = vector.tolist()
        except Exception as e:
            error_msg = f"Failed to encode text for page {page_id}: {e}"
            logger.error(error_msg)
            print(f"❌ {error_msg}")
            raise RuntimeError(error_msg)

        doc_id = f"{site_id}:{page_id}"
        with self._lock:
            self._collection.upsert(
                ids=[doc_id],
                embeddings=[vector_list],
                metadatas=[{"page_id": int(page_id), "site_id": int(site_id)}],
            )

    def search(self, site_id: int, query: str, limit: int = 5) -> List[VectorHit]:
        if not query.strip():
            return []

        query_vector = self.model.encode(query, normalize_embeddings=True)
        query_list = query_vector.tolist()

        with self._lock:
            results = self._collection.query(
                query_embeddings=[query_list],
                n_results=limit,
                where={"site_id": int(site_id)},
                include=["metadatas", "distances"],
            )

        hits: List[VectorHit] = []
        metadatas = results.get("metadatas") or []
        distances = results.get("distances") or []
        if not metadatas:
            return hits

        for meta_list, dist_list in zip(metadatas, distances):
            for meta, distance in zip(meta_list, dist_list):
                page_id = int(meta.get("page_id"))
                dist_value = float(distance) if distance is not None else 0.0
                score = float(1.0 - dist_value)
                hits.append(VectorHit(page_id=page_id, score=score))

        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:limit]


# ✅ 惰性获取实例（不自动创建），按配置选择后端
def get_vector_store():
    backend = getattr(settings, "vector_backend", "auto").lower()

    # auto 模式：Windows 默认用 Chroma，其它系统默认用 Milvus Lite
    if backend == "auto":
        if platform.system().lower().startswith("win"):
            return ChromaVectorStore()
        return VectorStore()

    if backend == "chroma":
        return ChromaVectorStore()

    # 显式指定 milvus 或未知值时，回退到 Milvus Lite
    return VectorStore()


# ✅ 提供给 lifespan 预热用，仅在使用 Milvus 时生效
def ensure_milvus_ready():
    """Ensure Milvus path exists and connection is possible."""
    backend = getattr(settings, "vector_backend", "auto").lower()
    # 仅在明确使用 Milvus 时预热；Windows+auto 下会使用 Chroma
    if backend != "milvus":
        return
    MILVUS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _connect_milvus_lite(logging.getLogger(__name__))


__all__ = [
    "get_vector_store",
    "VectorStore",
    "ChromaVectorStore",
    "VectorHit",
    "ensure_milvus_ready",
]
