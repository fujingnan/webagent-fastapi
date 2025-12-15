<template>
  <div class="card bg-slate-900/90 border border-slate-700/80 h-full">
    <div class="card-body space-y-4">
      <div class="flex items-center justify-between">
        <h2 class="card-title text-brand">自然语言问答</h2>
        <span v-if="!props.siteId" class="badge badge-outline">等待站点</span>
      </div>
      <textarea
        v-model.trim="question"
        class="textarea textarea-bordered bg-base-100"
        rows="3"
        placeholder="例如：如何修改账户名？"
        :disabled="!props.siteId || props.loading"
      ></textarea>
      <button class="btn btn-secondary w-full" :disabled="!canAsk" @click="handleAsk">
        <span v-if="props.loading" class="loading loading-spinner"></span>
        <span>{{ props.loading ? "回答生成中" : "发起提问" }}</span>
      </button>
      <div v-if="props.answer" class="space-y-3">
        <div>
          <p class="text-xs uppercase tracking-widest text-slate-400">回答</p>
          <p class="mt-1 text-sm leading-relaxed">{{ props.answer }}</p>
        </div>
        <div v-if="props.sources?.length">
          <p class="text-xs uppercase tracking-widest text-slate-400">参考页面</p>
          <ul class="mt-1 space-y-1 text-sm">
            <li v-for="source in props.sources" :key="source.id" class="leading-relaxed">
              <a
                :href="source.url"
                target="_blank"
                rel="noopener noreferrer"
                class="text-brand underline decoration-dotted hover:decoration-solid"
              >
                {{ source.title || source.url }}
              </a>
              <span class="text-slate-400"> · 深度 {{ source.depth }}</span>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { PageSummary } from "@/types";

const props = defineProps<{
  siteId?: number;
  loading: boolean;
  answer?: string;
  sources?: PageSummary[];
}>();
const emit = defineEmits<{ (e: "ask", question: string): void }>();

const question = ref("");

const canAsk = computed(() => Boolean(props.siteId && question.value.trim() && !props.loading));

function handleAsk() {
  if (!canAsk.value) return;
  emit("ask", question.value.trim());
}
</script>
