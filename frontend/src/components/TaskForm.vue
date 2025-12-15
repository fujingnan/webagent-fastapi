<template>
  <div class="card bg-base-200 shadow-xl border border-base-300">
    <form class="card-body space-y-4" @submit.prevent="handleSubmit">
      <h2 class="card-title text-brand">网页解析任务</h2>
      <label class="form-control w-full">
        <span class="label-text">目标 URL</span>
        <input
          v-model.trim="form.url"
          type="url"
          required
          placeholder="https://example.com/admin"
          class="input input-bordered bg-base-100"
        />
      </label>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <label class="form-control">
          <span class="label-text">最大深度</span>
          <input
            v-model.number="form.depth_limit"
            type="number"
            min="1"
            max="5"
            class="input input-bordered bg-base-100"
            placeholder="默认 3"
          />
        </label>
        <label class="form-control">
          <span class="label-text">最大页面数</span>
          <input
            v-model.number="form.max_pages"
            type="number"
            min="10"
            max="200"
            class="input input-bordered bg-base-100"
            placeholder="默认 100"
          />
        </label>
      </div>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <label class="form-control">
          <div class="label cursor-pointer justify-between">
            <span class="label-text">任务开始前先登录</span>
            <input
              v-model="form.require_login_first"
              type="checkbox"
              class="toggle toggle-primary"
              :disabled="form.skip_login || props.loginOptionsLocked"
            />
          </div>
          <span class="mt-1 text-xs text-slate-500">
            若检测到登录入口，将先打开登录页并等待你完成登录。
          </span>
        </label>
        <label class="form-control">
          <div class="label cursor-pointer justify-between">
            <span class="label-text">遇到登录/验证页直接跳过</span>
            <input
              v-model="form.skip_login"
              type="checkbox"
              class="toggle toggle-warning"
              :disabled="props.loginOptionsLocked"
            />
          </div>
          <span class="mt-1 text-xs text-slate-500">
            整个任务周期内遇到登录页只记录内容，不再弹出登录提示。
          </span>
        </label>
      </div>
      <button class="btn btn-primary" type="submit" :disabled="props.loading">
        <span v-if="props.loading" class="loading loading-spinner"></span>
        <span>{{ props.loading ? "正在派发" : "开始解析" }}</span>
      </button>
    </form>
  </div>
</template>

<script setup lang="ts">
import { reactive, watch } from "vue";

interface FormState {
  url: string;
  depth_limit?: number;
  max_pages?: number;
  require_login_first: boolean;
  skip_login: boolean;
}

const props = defineProps<{ loading: boolean; loginOptionsLocked?: boolean }>();
const emit = defineEmits<{ (e: "submit", payload: FormState): void }>();

const form = reactive<FormState>({
  url: "",
  depth_limit: undefined,
  max_pages: undefined,
  require_login_first: false,
  skip_login: false,
});

watch(
  () => form.skip_login,
  (skip) => {
    if (skip) {
      form.require_login_first = false;
    }
  },
);

function handleSubmit() {
  if (!form.url) return;
  emit("submit", { ...form });
}
</script>
