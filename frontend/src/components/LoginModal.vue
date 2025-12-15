<template>
  <div
    v-if="show"
    class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur"
  >
    <div
      class="w-full max-w-lg rounded-2xl border border-brand/40 bg-slate-900/95 p-6 text-slate-100 shadow-2xl"
    >
      <div class="flex items-start justify-between gap-4">
        <div>
          <p class="text-xs uppercase tracking-[0.35em] text-slate-500">登录检测</p>
          <h2 class="mt-2 text-2xl font-semibold text-brand">需要登录</h2>
          <p class="text-sm text-slate-400">请在完成浏览器登录后返回此处</p>
        </div>
        <button
          @click="closeModal"
          class="text-2xl leading-none text-slate-500 transition hover:text-slate-200"
        >
          ×
        </button>
      </div>

      <div class="mt-6 space-y-6">
        <div v-if="isDouyin" class="rounded-xl border border-indigo-500/40 bg-indigo-950/40 px-4 py-3 text-xs text-indigo-100">
          <p class="font-semibold mb-1">抖音特别说明</p>
          <p class="leading-relaxed">
            抖音风控较严格，登录操作发生在你的本地浏览器中，爬虫无法直接共享登录态。完成登录后，系统会尽量沿着可见入口继续多页爬取，但结果可能受风控影响存在不稳定或页数较少的情况。
          </p>
        </div>

        <div>
          <p class="mb-2 text-sm text-slate-300">请在浏览器中打开以下 URL 完成登录：</p>
          <div
            class="rounded-xl border border-emerald-400/40 bg-slate-950 px-4 py-3 font-mono text-sm text-emerald-300 shadow-inner break-all"
          >
            {{ loginUrl }}
          </div>
          <button
            @click="openLoginPage"
            class="mt-3 w-full rounded-xl border border-emerald-400/40 bg-emerald-500/20 px-4 py-2 text-sm font-semibold text-emerald-200 transition hover:bg-emerald-500/30"
          >
            打开登录页面
          </button>
        </div>

        <div>
          <p class="mb-2 text-sm font-medium text-slate-300">登录 Token (已自动生成)</p>
          <div
            class="rounded-xl border border-amber-400/30 bg-slate-800/80 px-4 py-3 font-mono text-xs text-amber-200 break-all"
          >
            {{ token }}
          </div>
          <p class="mt-2 text-xs text-slate-500">完成登录后点击下方按钮继续</p>
        </div>

        <div class="flex flex-col gap-3 sm:flex-row">
          <button
            @click="closeModal"
            class="flex-1 rounded-xl border border-slate-600/60 bg-slate-800/70 px-4 py-2 text-sm font-semibold text-slate-200 transition hover:bg-slate-700"
          >
            取消
          </button>
          <button
            @click="submitLogin"
            class="flex-1 rounded-xl bg-brand/80 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand"
          >
            我已完成登录
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps({
  show: { type: Boolean, required: true },
  loginUrl: { type: String, required: true },
  token: { type: String, required: true }
})

const isDouyin = computed(() => props.loginUrl.includes('douyin.com'))

const emit = defineEmits(['submit', 'close'])

const openLoginPage = () => {
  window.open(props.loginUrl, '_blank')
}

const submitLogin = () => {
  emit('submit', { token: props.token })
}

const closeModal = () => {
  emit('close')
}
</script>