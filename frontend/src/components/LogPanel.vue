<template>
  <div class="card bg-base-200 border border-base-300 shadow-inner h-full">
    <div class="card-body">
      <div class="flex items-center justify-between">
        <h2 class="card-title text-brand">实时日志</h2>
        <div class="flex items-center gap-2">
          <span v-if="copySuccess" class="text-sm text-green-400 animate-pulse">
            ✓ 已复制
          </span>
          <span class="badge badge-outline">{{ props.logs.length }}</span>
        </div>
      </div>
      <div class="mt-4 h-80 overflow-y-auto space-y-3 pr-2 custom-scroll">
        <div
          v-for="(log, index) in orderedLogs"
          :key="`${log.type}-${index}`"
          class="rounded border border-base-300 bg-base-300/40 p-3 hover:bg-base-300/60 hover:border-slate-600/80 transition-all duration-200 cursor-pointer relative group"
        >
          <div class="flex items-center justify-between text-xs text-slate-400">
            <span>{{ log.timestamp || "实时" }}</span>
            <div class="flex items-center gap-2">
              <span class="uppercase tracking-wide text-brand">{{ log.type }}</span>
              <button
                @click.stop="copyLog(log)"
                class="opacity-0 group-hover:opacity-100 transition-opacity duration-200 p-1 hover:bg-slate-600/50 rounded"
                title="复制日志"
              >
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" class="w-4 h-4 text-slate-300">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M15.75 17.25v3.375c0 .621-.504 1.125-1.125 1.125h-9.75a1.125 1.125 0 01-1.125-1.125V7.875c0-.621.504-1.125 1.125-1.125h6.375m4.5 0H21m-9.75 0h3.375M9 12l3 3m0 0l3-3m-3 3V6.75" />
                </svg>
              </button>
            </div>
          </div>
          <p v-if="log.message" class="mt-1 text-base leading-relaxed">{{ log.message }}</p>
          <pre
            v-if="log.data"
            class="mt-2 text-sm leading-relaxed whitespace-pre-wrap text-slate-200"
          >{{ formatData(log.data) }}</pre>
        </div>
        <p v-if="!props.logs.length" class="text-sm text-slate-500">暂无日志，提交任务后开始显示。</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { LogEvent } from "@/types";

const props = defineProps<{ logs: LogEvent[] }>();

const orderedLogs = computed(() => [...props.logs].reverse());

const copySuccess = ref(false);

function formatData(data: Record<string, unknown>): string {
  try {
    return JSON.stringify(data, null, 2);
  } catch (error) {
    return String(data);
  }
}

function copyLog(log: LogEvent) {
  const message = log.message || "";
  const data = log.data ? formatData(log.data) : "";
  
  let logText = message;
  if (data) {
    logText += String.fromCharCode(10) + data;
  }
  
  // 创建临时文本区域来复制
  const textArea = document.createElement("textarea");
  textArea.value = logText;
  textArea.style.position = "fixed";
  textArea.style.left = "-999999px";
  textArea.style.top = "-999999px";
  document.body.appendChild(textArea);
  textArea.focus();
  textArea.select();
  
  try {
    const successful = document.execCommand("copy");
    document.body.removeChild(textArea);
    
    if (successful) {
      copySuccess.value = true;
      setTimeout(() => {
        copySuccess.value = false;
      }, 2000);
    } else {
      alert("复制失败，请手动复制");
    }
  } catch (err) {
    document.body.removeChild(textArea);
    console.error("复制失败:", err);
    alert("复制失败，请手动复制");
  }
}
</script>

<style scoped>
.custom-scroll::-webkit-scrollbar {
  width: 6px;
}
.custom-scroll::-webkit-scrollbar-thumb {
  background-color: rgba(56, 189, 248, 0.5);
  border-radius: 999px;
}
</style>
