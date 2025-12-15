<template>
  <div class="card bg-slate-900/90 border border-slate-700/80 h-full">
    <div class="card-body">
      <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div class="flex items-center gap-3">
          <h2 class="card-title text-brand">页面清单</h2>
          <span class="badge badge-outline">{{ filteredPages.length }}</span>
        </div>
        <label class="input input-sm input-bordered bg-base-100/80 text-slate-100 flex items-center gap-2 w-full sm:w-80">
          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" class="h-4 w-4 text-slate-400">
            <path stroke-linecap="round" stroke-linejoin="round" d="m21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z" />
          </svg>
          <input
            v-model="searchQuery"
            type="text"
            class="grow bg-transparent placeholder:text-slate-500 focus:outline-none"
            placeholder="搜索标题、URL 或页面摘要关键词"
          />
        </label>
      </div>

      <p v-if="props.pages.length" class="mt-2 text-sm text-slate-400">
        共 {{ props.pages.length }} 页，当前显示 {{ filteredPages.length }} 页
        <span v-if="searchQuery" class="text-slate-300">（筛选“{{ searchQuery }}”）</span>
      </p>

      <div v-if="!props.pages.length" class="mt-6 text-center text-sm text-slate-500">
        等待爬虫写入页面数据...
      </div>

      <div v-else class="mt-4 max-h-80 overflow-y-auto overflow-x-auto pr-2 custom-scroll">
        <table class="table table-zebra table-fixed w-full">
          <thead>
            <tr class="text-lg uppercase tracking-wide text-slate-300">
              <th class="w-16 text-center">序号</th>
              <th class="w-20 text-center">深度</th>
              <th class="w-96 text-left">标题 / URL</th>
              <th class="w-1/3 text-center">类型</th>
              <th class="w-1/3 text-left">摘要</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(page, index) in filteredPages" :key="page.id" class="hover">
              <td class="align-middle text-sm text-slate-300 text-center py-3">{{ index + 1 }}</td>
              <td class="align-middle text-sm text-slate-300 text-center py-3">{{ page.depth }}</td>
              <td class="align-top text-left py-3">
                <p class="font-semibold text-base truncate mb-1" :title="page.title || '未命名页面'">
                  {{ page.title || '未命名页面' }}
                </p>
                <a
                  :href="page.url"
                  target="_blank"
                  class="block text-xs text-brand underline truncate"
                  :title="page.url"
                >
                  {{ page.url }}
                </a>
              </td>
              <td class="align-middle text-center py-3">
                <span 
                  class="badge text-sm font-medium px-3 py-2"
                  :class="getPageTypeClass(page.page_type)"
                >
                  {{ page.page_type }}
                </span>
              </td>
              <td class="align-top text-sm text-slate-100 leading-relaxed py-3 px-3 text-left">
                <div 
                  class="summary-container relative"
                  @mouseenter="showTooltip($event, page.summary || '暂无摘要')"
                  @mouseleave="hideTooltip"
                >
                  <p class="line-clamp-3">
                    {{ page.summary || '暂无摘要' }}
                  </p>
                </div>
              </td>
            </tr>
            <tr v-if="!filteredPages.length && searchQuery">
              <td colspan="5" class="text-center text-sm text-slate-500">
                没有找到与“{{ searchQuery }}”相关的页面，请尝试其他关键词。
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    
    <!-- 自定义tooltip -->
    <teleport to="body">
      <div
        v-if="tooltipVisible"
        class="custom-tooltip"
        :style="{
          left: tooltipPosition.x + 'px',
          top: tooltipPosition.y + 'px',
          transform: tooltipPosition.transform
        }"
      >
        <div class="tooltip-content">
          {{ tooltipContent }}
        </div>
      </div>
    </teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, nextTick } from "vue";
import type { PageSummary } from "@/types";

const props = defineProps<{ pages: PageSummary[] }>();

const searchQuery = ref("");
const tooltipVisible = ref(false);
const tooltipContent = ref("");
const tooltipPosition = ref({ x: 0, y: 0, transform: 'translateY(-100%)' });

const showTooltip = (event: MouseEvent, content: string) => {
  if (!content || content === '暂无摘要') return;
  
  const target = event.target as HTMLElement;
  const rect = target.getBoundingClientRect();
  
  tooltipContent.value = content;
  
  // 计算tooltip应该显示在上方还是下方
  const viewportHeight = window.innerHeight;
  const spaceBelow = viewportHeight - rect.bottom;
  const spaceAbove = rect.top;
  const tooltipHeight = Math.min(300, content.length * 20); // 估算tooltip高度
  
  let y, transform;
  if (spaceAbove > spaceBelow) {
    // 上方空间更多，显示在上方
    y = rect.top - 10;
    transform = 'translateY(-100%)';
  } else {
    // 下方空间更多，显示在下方
    y = rect.bottom + 10;
    transform = 'translateY(0)';
  }
  
  tooltipPosition.value = {
    x: rect.left,
    y: y,
    transform: transform
  };
  
  nextTick(() => {
    tooltipVisible.value = true;
  });
};

const hideTooltip = () => {
  tooltipVisible.value = false;
};

// 根据页面类型返回对应的样式类
const getPageTypeClass = (pageType: string) => {
  const typeClasses: Record<string, string> = {
    'FUNCTIONAL': 'bg-teal-500/30 text-teal-100 border border-teal-400/40',
    'CONTENT_STREAM': 'bg-cyan-500/30 text-cyan-100 border border-cyan-400/40',
    'LOGIN': 'bg-emerald-500/30 text-emerald-100 border border-emerald-400/40',
    'THIRD_PARTY': 'bg-green-500/30 text-green-100 border border-green-400/40',
    'STATIC': 'bg-sky-500/30 text-sky-100 border border-sky-400/40'
  };
  
  return typeClasses[pageType] || 'bg-slate-500/20 text-slate-300 border border-slate-400/30';
};

const filteredPages = computed(() => {
  if (!props.pages.length) {
    return [];
  }

  const keyword = searchQuery.value.trim().toLowerCase();
  if (!keyword) {
    return props.pages;
  }

  return props.pages.filter((page) => {
    const title = (page.title || "").toLowerCase();
    const url = page.url.toLowerCase();
    const summary = (page.summary || "").toLowerCase();
    const typeText = String(page.page_type || "").toLowerCase();

    return (
      title.includes(keyword) ||
      url.includes(keyword) ||
      summary.includes(keyword) ||
      typeText.includes(keyword)
    );
  });
});
</script>

<style scoped>
.custom-scroll::-webkit-scrollbar {
  width: 6px;
}

.custom-scroll::-webkit-scrollbar-thumb {
  background-color: rgba(56, 189, 248, 0.5);
  border-radius: 999px;
}

/* 增加表格行间距 */
.table tbody tr {
  border-bottom: 1px solid rgba(148, 163, 184, 0.1);
}

.table tbody tr:hover {
  background-color: rgba(56, 189, 248, 0.1);
}

/* 确保表格单元格有足够的高度 */
.table td {
  vertical-align: middle;
}

/* 摘要列的文本显示 - 支持多行显示 */
.table td:last-child p {
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 3; /* 最多显示3行 */
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-word;
}

/* 摘要容器样式 */
.summary-container {
  cursor: pointer;
  position: relative;
}

/* 自定义tooltip样式 */
.custom-tooltip {
  position: fixed;
  z-index: 9999;
  pointer-events: auto;
}

.tooltip-content {
  background: rgba(255, 255, 255, 0.95);
  color: #1f2937;
  padding: 12px 16px;
  border-radius: 8px;
  box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
  max-width: 400px;
  max-height: 300px;
  overflow-y: auto;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
  border: 1px solid rgba(0, 0, 0, 0.1);
  backdrop-filter: blur(10px);
}

/* tooltip滚动条样式 */
.tooltip-content::-webkit-scrollbar {
  width: 6px;
}

.tooltip-content::-webkit-scrollbar-thumb {
  background-color: rgba(0, 0, 0, 0.3);
  border-radius: 3px;
}

.tooltip-content::-webkit-scrollbar-track {
  background-color: rgba(0, 0, 0, 0.1);
  border-radius: 3px;
}

/* 表头样式优化 */
.table thead th {
  background-color: rgba(15, 23, 42, 0.9);
  border-bottom: 2px solid rgba(56, 189, 248, 0.4);
  font-weight: 600;
  font-size: 1.125rem;
  padding: 16px 12px;
  letter-spacing: 0.025em;
}

/* Badge 样式优化 */
.badge {
  transition: all 0.2s ease;
  font-size: 0.875rem;
  padding: 8px 12px;
  border-radius: 9999px;
  font-weight: 600;
}

.badge:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.4);
}
</style>
