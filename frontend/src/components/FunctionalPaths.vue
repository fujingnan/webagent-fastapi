<template>
  <div class="card bg-slate-900/90 border border-slate-700/80 h-full">
    <div class="card-body space-y-4">
      <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h2 class="card-title text-brand">功能路径</h2>
        <label class="input input-sm input-bordered bg-base-100/80 text-slate-100 flex items-center gap-2 w-full sm:w-72">
          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" class="h-4 w-4 text-slate-400">
            <path stroke-linecap="round" stroke-linejoin="round" d="m21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z" />
          </svg>
          <input
            v-model="searchQuery"
            type="text"
            class="grow bg-transparent placeholder:text-slate-500 focus:outline-none"
            placeholder="搜索按钮、路径或页面 ID"
          />
        </label>
      </div>

      <div v-if="!props.paths.length" class="text-sm text-slate-500">暂无路径，等待爬取完成。</div>

      <div v-else class="space-y-3">
        <p class="text-sm text-slate-400">
          {{ filteredPaths.length }} 条结果
          <span v-if="searchQuery" class="text-slate-300">（筛选"{{ searchQuery }}"）</span>
        </p>

        <div v-if="filteredPaths.length" class="max-h-80 space-y-3 overflow-y-auto pr-1 custom-scroll">
          <div
            v-for="path in filteredPaths"
            :key="path.id"
            class="rounded-lg border border-base-300/70 bg-slate-900/60 p-4 shadow-sm hover:bg-slate-800/70 hover:border-slate-600/80 transition-all duration-200 cursor-pointer"
          >
            <div class="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-300">
              <span class="font-mono text-slate-400">页面 {{ path.page_id }}</span>
            </div>
            <div
              class="mt-3 rounded bg-slate-900/60 px-3 py-2"
            >
              <div 
                class="path-container relative"
                @mouseenter="showTooltip($event, formatActionPath(path.action_path))"
                @mouseleave="hideTooltip"
              >
                <p class="text-base font-semibold text-slate-100 leading-relaxed break-words line-clamp-2">
                  {{ formatActionPath(path.action_path) }}
                </p>
              </div>
            </div>
          </div>
        </div>

        <div
          v-else
          class="rounded-lg border border-dashed border-base-300/70 bg-base-100/20 p-6 text-center text-sm text-slate-500"
        >
          没找到与"{{ searchQuery }}"相关的路径，请尝试其他关键词。
        </div>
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
import type { FunctionalPath } from "@/types";

const props = defineProps<{ paths: FunctionalPath[] }>();

const searchQuery = ref("");
const tooltipVisible = ref(false);
const tooltipContent = ref("");
const tooltipPosition = ref({ x: 0, y: 0, transform: 'translateY(-100%)' });

const showTooltip = (event: MouseEvent, content: string) => {
  if (!content) return;
  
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

const filteredPaths = computed(() => {
  if (!props.paths.length) {
    return [];
  }

  const keyword = searchQuery.value.trim().toLowerCase();
  if (!keyword) {
    return props.paths;
  }

  return props.paths.filter((path) => {
    const labelMatch = path.action_label?.toLowerCase().includes(keyword);
    const stepsMatch = path.action_path.some((step) => step.toLowerCase().includes(keyword));
    const pageMatch = String(path.page_id).includes(keyword);
    return Boolean(labelMatch || stepsMatch || pageMatch);
  });
});

function formatActionPath(steps: string[]): string {
  return steps.join(" → ") || "";
}
</script>

<style scoped>
/* 路径容器样式 */
.path-container {
  cursor: pointer;
  position: relative;
}

/* 路径文本显示 - 支持多行显示 */
.path-container p {
  display: -webkit-box;
  -webkit-line-clamp: 2; /* 最多显示2行 */
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-word;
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

.custom-scroll::-webkit-scrollbar {
  width: 6px;
}

.custom-scroll::-webkit-scrollbar-thumb {
  background-color: rgba(56, 189, 248, 0.5);
  border-radius: 999px;
}
</style>
