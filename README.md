# Web Agent 控制台

🚀 **智能网页解析与探索平台** - 基于 Playwright 的自动化网站探索、内容采集和智能问答系统

## ✨ 核心特性

- 🔍 **智能网站探索**：基于 Playwright 的自动化浏览器控制，支持广度优先搜索，智能识别页面类型
- 🧠 **AI 驱动分析**：集成多种大语言模型（OpenAI/OpenRouter/vLLM），提供页面摘要和智能问答
- 📊 **向量检索系统**：默认使用 Milvus Lite（或 Windows 上的 Chroma）存储页面向量，支持语义相似性检索
- 🔐 **登录处理机制**：自动检测登录页面，支持人工干预和登录态持久化
- 📡 **实时监控面板**：Vue 3 + DaisyUI 构建的现代化控制台，实时展示任务状态和日志
- 🔄 **分布式任务调度**：基于 Celery + Redis 的异步任务处理，支持高并发爬取
- 🐳 **容器化部署**：Docker Compose 一键部署，支持本地开发和生产环境

## 🎯 使用场景

- **网站架构分析**：自动梳理网站的功能结构和导航路径
- **内容管理系统**：批量采集和管理网站内容
- **竞品分析**：快速分析竞争对手网站的功能布局
- **知识库构建**：将网站内容转化为可问答的知识库
- **自动化测试**：为网站自动化测试提供页面结构数据

## ✨ 特性概览

- **全自动爬取**：Playwright headless 浏览器、多上下文并发、第三方域名深度限制与去重策略。
- **任务调度**：FastAPI 提交任务 → Celery/Redis 分发 → WebSocket 实时日志，支持取消与登录暂停/续跑。
- **语义理解**：使用 Milvus Lite 存储页面向量，结合 sentence-transformers + MCP (vLLM/OpenRouter) 生成摘要、QA 回答与引用来源。
- **可视化控制台**：URL 表单、任务状态、实时日志、登录提醒、功能路径流、页面清单与 QA 面板一站式呈现。
- **容器化部署**：Docker Compose 拉起 MySQL、Redis、vLLM、后端、前端、Celery、Nginx；本地脚本 `scripts/setup_local.sh` 自动准备依赖。

## 🏗️ 技术架构

### 分层技术栈

| 层级 | 技术选型 | 核心功能 |
|------|----------|----------|
| **前端展示层** | Vue 3 + TypeScript + Vite | 现代化用户界面、实时监控、交互控制 |
| **API 服务层** | FastAPI + SQLAlchemy + Pydantic | RESTful API、数据验证、异步处理 |
| **任务调度层** | Celery + Redis | 分布式任务队列、状态管理、负载均衡 |
| **浏览器控制层** | Playwright + Python | 页面自动化、登录态保持、内容抓取 |
| **数据存储层** | MySQL 8.0 + Milvus Lite | 结构化数据、向量存储、语义检索 |
| **AI 服务层** | sentence-transformers + MCP | 文本向量化、多模型推理、智能问答 |
| **容器化层** | Docker + Docker Compose + Nginx | 服务编排、反向代理、负载均衡 |

### 核心依赖

```yaml
后端主要依赖:
  - fastapi>=0.100.0          # Web 框架
  - playwright>=1.40.0         # 浏览器自动化
  - celery>=5.3.0             # 任务队列
  - sqlalchemy>=2.0.0          # ORM 框架
  - pymilvus>=2.3.0           # 向量数据库
  - sentence-transformers>=2.2.0 # 文本向量化

前端主要依赖:
  - vue@^3.3.0               # 前端框架
  - typescript@^5.0.0         # 类型系统
  - tailwindcss@^3.3.0         # CSS 框架
  - daisyui@^4.0.0            # UI 组件库
```

## 🗂️ 项目结构

```
.
├── backend/                # FastAPI + Celery + Playwright 服务
│   ├── app/
│   │   ├── routers/        # /api, /ws 等路由
│   │   ├── services/       # crawler、QA、task manager 等核心逻辑
│   │   ├── models.py       # ORM 模型（Site/Page/FunctionalPath/CrawlTask）
│   │   └── main.py         # FastAPI 入口
│   ├── db/init.sql         # MySQL 初始化脚本
│   └── Dockerfile
├── frontend/               # Vue 3 控制台
│   ├── src/components/     # TaskForm、LogPanel、QASection 等
│   ├── src/api/client.ts   # 与后端交互的封装
│   └── Dockerfile
├── nginx/                  # 统一反向代理，暴露 http://localhost
├── storage/                # Milvus Lite / 模型缓存等持久化目录
├── scripts/setup_local.sh  # 本地初始化脚本
├── docker-compose.yml      # 一键启动所有服务
├── .env     # 环境变量
└── README.md / docs/环境配置指南.md
```

## ⚙️ 环境变量（节选）

| 变量 | 说明 |
| --- | --- |
| `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB` | 数据库连接信息，Compose 默认与服务名一致 |
| `REDIS_URL` | Celery、登录令牌与日志推送使用的 Redis DSN |
| `MILVUS_PATH` | Milvus Lite 数据文件路径（宿主机 `storage/milvus`） |
| `MODEL_MODE` | `local` 使用 vLLM 容器，`api` 使用云端大模型（优先 OpenAI，其次 OpenRouter） |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | 走 OpenRouter 时必填 |
| `VLLM_ENDPOINT`, `VLLM_MODEL`, `HF_TOKEN` | 本地 vLLM 推理接口与 HuggingFace Token |
| `PLAYWRIGHT_MAX_CONTEXTS`, `MAX_CRAWL_DEPTH`, `MAX_PAGES` | 爬虫并发与限制参数 |
| `THIRD_PARTY_WHITELIST`, `THIRD_PARTY_MAX_DEPTH` | 允许的外部域名及其最大深度 |
| `FRONTEND_ORIGIN`, `TASK_LOG_CHANNEL_PREFIX` | CORS & WebSocket 日志频道配置 |

> 首次运行前打开`.env`（如仓库中存在该文件），并补齐必要的 API Key / Token。

## 🚀 快速开始

### 🐳 方案一：Docker Compose（推荐）

**一键启动完整系统：**

```bash
# 1. 克隆项目
git clone <repository-url>
cd webagent-fastapi

# 2. 配置环境变量
# 打开.env  # 如仓库中存在该模板文件
# 或手动创建 .env 并参考 docs/环境配置指南.md
# 编辑 .env 文件，配置必要的 API Key 和数据库信息

# 3. 启动所有服务
docker compose up --build

# 4. 访问应用
# 前端控制台: http://localhost
# 后端健康检查: http://localhost:8000/health
```

**Docker Compose 包含的服务：**
- 🌐 **Nginx**: 反向代理和静态资源服务
- ⚡ **FastAPI**: 后端 API 服务
- 🗄️ **MySQL**: 主数据库
- 📊 **Redis**: 缓存和消息队列
- 🤖 **Celery**: 任务调度和工作进程
- 🧠 **vLLM**: 本地大语言模型（可选）
- 🎨 **Vue 3**: 前端控制台

### 💻 方案二：本地开发环境

**系统要求：**
- Python 3.10+
- Node.js 18+
- MySQL 8.0+
- Redis 7.0+
- Chromium 浏览器

**本地开发步骤：**

```bash
# 1. 环境初始化
bash scripts/setup_local.sh
# 该脚本会：
# - 创建 Python 虚拟环境
# - 安装后端依赖和 Playwright 浏览器
# - 安装前端依赖

# 2. 启动后端服务
source .venv/bin/activate
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 3. 启动 Celery 工作进程（新终端）
source .venv/bin/activate
cd backend
celery -A app.celery_app.celery_app worker -l info

# 4. 启动前端开发服务器（新终端）
cd frontend
npm run dev

# 5. 初始化数据库（如果使用本地 MySQL）
mysql -u root -p < backend/db/init.sql
```

### ⚙️ 环境配置

创建 `.env` 文件并配置以下关键参数：

```bash
# 数据库配置
MYSQL_HOST=localhost
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DB=webagent

# Redis 配置
REDIS_URL=redis://localhost:6379/0

# AI 模型配置（三选一）
# 方案1: OpenAI
OPENAI_API_KEY=your_openai_key
OPENAI_MODEL=gpt-4o-mini

# 方案2: OpenRouter
OPENROUTER_API_KEY=your_openrouter_key
OPENROUTER_MODEL=qwen2-72b-instruct

# 方案3: 本地 vLLM
MODEL_MODE=local
VLLM_ENDPOINT=http://localhost:8001/v1/chat/completions
VLLM_MODEL=qwen2-7b-instruct

# 爬虫配置
MAX_CRAWL_DEPTH=3
MAX_PAGES=100
PLAYWRIGHT_MAX_CONTEXTS=3
```

## 🎯 功能特性详解

### 📋 前端控制台功能

- **🎯 任务管理**
  - 智能任务表单，支持 URL、深度、页数等参数配置
  - 实时任务状态监控和进度展示
  - 任务取消以及登录暂停/续跑控制

- **📊 实时日志**
  - WebSocket 连接的实时日志流
  - 分类日志展示：导航、页面处理、错误、完成等
  - 一键复制日志、自动滚动等调试辅助功能

- **🔐 登录处理**
  - 自动检测登录页面并提示用户
  - Token 机制确保登录状态安全
  - 支持多种登录方式：手动登录、CDP连接

- **📁 数据展示**
  - 页面清单：标题、URL、类型、摘要等详细信息
  - 功能路径：页面间的操作路径和导航结构
  - 支持搜索、排序和筛选功能

- **🤖 智能问答**
  - 基于网站内容的自然语言问答
  - 向量检索 + AI 推理的 RAG 架构
  - 答案来源引用和可信度评分

### 🤖 后端服务能力

- **🕷️ 智能爬虫**
  - 基于 Playwright 的真实浏览器自动化
  - 广度优先搜索算法，支持深度和页数限制
  - 智能页面分类：登录页、内容流、功能性页面等
  - 第三方域名控制和白名单管理

- **📝 页面分析**
  - AI 驱动的页面摘要生成
  - 功能路径提取和XPath定位
  - 表单字段和按钮识别
  - 向量化存储支持语义检索

- **⚡ 高性能调度**
  - Celery 分布式任务处理
  - Redis 消息队列和状态缓存
  - 支持并发爬取和负载均衡

- **🧠 AI 模型集成**
  - 多模型支持：OpenAI、OpenRouter、本地vLLM
  - 自动故障转移和错误处理
  - 可配置的模型参数和提示词

## 🔌 API & WebSocket 速查

| 方法 | 路径 | 描述 |
| --- | --- | --- |
| `POST` | `/api/tasks` | 创建爬虫任务（返回 `task_id` / `site_id`） |
| `GET` | `/api/tasks/{task_id}` | 查看任务状态 |
| `DELETE` | `/api/tasks/{task_id}` | 取消任务（标记并发送取消事件） |
| `GET` | `/api/sites/{site_id}/pages` | 获取站点下的页面摘要 |
| `GET` | `/api/sites/{site_id}/paths` | 获取功能路径信息 |
| `POST` | `/api/tasks/{task_id}/login/resume` | 登录完成后恢复爬虫（携带 token） |
| `POST` | `/api/qa/query` | 基于站点语料的自然语言问答 |
| `WS` | `/ws/tasks/{task_id}` | 订阅日志事件（状态、登录提示、完成/失败等） |

## 🔄 数据流 & 登录策略

1. 前端提交 URL → FastAPI 创建 `Site` + `CrawlTask` 并投递 Celery。
2. Worker 使用 Playwright 广度搜索目标站点：
   - 同域链接常规抓取，第三方域名根据白名单及 `THIRD_PARTY_MAX_DEPTH` 限制。
   - 每页提取 DOM、摘要、操作组件并写入 MySQL + Milvus 向量。
3. 通过 Redis 发布日志事件，前端 WebSocket 实时展示。
4. 遇到登录页会发出 `login_required` 事件，用户人工处理后执行 `/login/resume` 继续。
5. 完成后可刷新数据或直接等待 `finished` 事件，QA 模块即可使用该站点的数据。

## 🧪 常用命令

| 场景 | 命令 |
| --- | --- |
| 启动后端（本地） | `uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| Celery Worker | `celery -A app.celery_app.celery_app worker -l info` |
| Celery Beat | `celery -A app.celery_app.celery_app beat -l info` |
| 前端开发服务器 | `npm run dev -- --host 0.0.0.0 --port 4173` |
| Docker 一键启动 | `docker compose up --build` |

## 🔧 故障排查

- **Playwright 无法启动**：检查容器是否使用 `mcr.microsoft.com/playwright/python` 基础镜像；本地需执行 `playwright install chromium`。
- **模型下载缓慢**：配置 `HF_TOKEN` 或切换至 OpenRouter（`MODEL_MODE=api`）。
- **WebSocket 无日志**：确认前端 `.env` 中的 `VITE_WS_BASE`/`VITE_API_BASE` 与 Nginx 反代一致，或直接使用 `window.location` 回退逻辑。
- **登录继续失败**：确认 `/tasks/{task_id}/login/resume` 请求使用当前 token，Redis TTL 默认与 `LOGIN_WAIT_TIMEOUT` 一致。

## 📚 项目文档

### 📖 详细文档
- **[工程设计说明](docs/工程设计说明.md)** - 系统架构和设计原理
- **[代码调用关系和数据流](docs/代码调用关系和数据流.md)** - 详细的代码间调用流程和数据流转逻辑
- **[代码说明总览](docs/代码说明总览.md)** - 逐文件代码详解
- **[环境配置指南](docs/环境配置指南.md)** - 环境初始化和部署说明
- **[详细代码说明文档](docs/详细代码说明文档.md)** - 对项目关键代码的详细说明

### 🔧 开发工具
- `scripts/setup_local.sh` - 本地开发环境自动配置
- `docker-compose.yml` - 容器化部署编排
- `backend/db/init.sql` - 数据库初始化脚本

## 🎯 API 接口总览

| 方法 | 路径 | 描述 | 参数 |
|------|------|------|------|
| `POST` | `/api/tasks` | 创建爬虫任务 | `{url, depth_limit, max_pages, require_login_first, skip_login}` |
| `GET` | `/api/tasks/{task_id}` | 查询任务状态 | - |
| `DELETE` | `/api/tasks/{task_id}` | 取消任务 | - |
| `GET` | `/api/sites/{site_id}/pages` | 获取页面列表 | - |
| `GET` | `/api/sites/{site_id}/paths` | 获取功能路径 | - |
| `POST` | `/api/tasks/{task_id}/login/resume` | 登录续跑 | `{token}` |
| `POST` | `/api/qa/query` | 智能问答 | `{site_id, question}` |
| `WS` | `/ws/tasks/{task_id}` | 实时日志流 | - |

## 🐛 故障排查

### 常见问题

**🌐 网络相关问题**
```bash
# 检查端口占用
netstat -tulpn | grep :8000
netstat -tulpn | grep :6379

# 测试服务连通性
curl http://localhost:8000/health
redis-cli ping
```

**🧠 AI 模型问题**
```bash
# 检查 OpenAI API 连接
curl -H "Authorization: Bearer $OPENAI_API_KEY" \
     https://api.openai.com/v1/models

# 检查 vLLM 服务
curl http://localhost:8001/v1/models
```

**🕷️ 爬虫问题**
```bash
# 安装 Playwright 浏览器
playwright install chromium

# 检查浏览器权限
ls -la storage/playwright_user_data/
```

**📊 数据库问题**
```sql
-- 检查表结构
SHOW TABLES;
DESCRIBE sites;
DESCRIBE pages;

-- 重置任务状态
UPDATE crawl_tasks SET status = 'failed' WHERE task_id = 'your_task_id';
```

### 日志查看

```bash
# Docker 环境日志
docker compose logs -f backend
docker compose logs -f celery
docker compose logs -f frontend

# 本地环境日志
tail -f storage/logs/backend.log
tail -f storage/logs/celery.log
```

## 🤝 贡献指南

### 开发流程
1. Fork 项目并创建功能分支
2. 本地测试确保功能正常
3. 添加必要的测试和文档
4. 提交 Pull Request

### 代码规范
- 后端使用 Black 和 isort 格式化
- 前端使用 ESLint 和 Prettier 格式化
- 所有新功能需要添加注释和文档

### 扩展方向
- 🔄 添加更多 AI 模型支持（Claude、Gemini 等）
- 📊 增加数据可视化和分析功能
- 🔌 插件化页面分类器
- 🚀 支持分布式爬虫集群
- 📱 添加移动端界面支持

---

**🎉 感谢使用 Web Agent！如有问题或建议，欢迎提交 Issue 或 Pull Request。**
