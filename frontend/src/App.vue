<template>
  <div class="min-h-screen bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 text-slate-100">
    <header class="border-b border-white/5 bg-slate-950/70 backdrop-blur">
      <div class="container mx-auto flex flex-col gap-4 px-4 py-6 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <p class="text-sm uppercase tracking-[0.4em] text-slate-500">Web Agent</p>
          <h1 class="text-3xl font-semibold text-brand">网页解析智能体控制台</h1>
          <p class="text-sm text-slate-400">Playwright · FastAPI · MCP · Milvus</p>
        </div>
        <div class="flex flex-wrap gap-3">
          <button class="btn btn-outline btn-sm" @click="refreshArtifacts" :disabled="!siteId">
            刷新数据
          </button>
          <button
            v-if="isRunning && task"
            class="btn btn-error btn-sm"
            @click="cancelCurrent"
          >
            取消任务
          </button>
        </div>
      </div>
    </header>

    <main class="container mx-auto space-y-8 px-4 py-8">
      <!-- Task Form + Status Card -->
      <section class="grid gap-6 lg:grid-cols-3">
        <div class="lg:col-span-2">
          <TaskForm :loading="creating" :login-options-locked="isRunning" @submit="startTask" />
        </div>
        <div class="card bg-base-200 border border-base-300">
          <div class="card-body space-y-4">
            <div class="flex items-center justify-between">
              <h2 class="card-title text-brand">任务状态</h2>
              <span class="badge" :class="statusBadge">{{ statusLabel }}</span>
            </div>
            <div class="space-y-2 text-sm">
              <p>
                <span class="text-slate-500">任务 ID：</span>
                <span class="font-mono">{{ task?.taskId || '—' }}</span>
              </p>
              <p>
                <span class="text-slate-500">站点 ID：</span>
                <span class="font-mono">{{ task?.siteId || '—' }}</span>
              </p>
              <p>
                <span class="text-slate-500">页面 / 路径：</span>
                <span>{{ pages.length }} / {{ paths.length }}</span>
              </p>
            </div>

            <div
              v-if="isRunning"
              class="rounded-lg border border-brand/30 bg-brand/5 p-3 shadow-inner"
            >
              <div class="flex items-center gap-3">
                <span class="loading loading-spinner loading-sm text-brand"></span>
                <div>
                  <p class="text-sm font-semibold text-brand">正在探索页面...</p>
                  <p class="text-xs text-slate-400">
                    {{ latestLogSummary || "等待最新日志..." }}
                  </p>
                </div>
              </div>
              <div class="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-900/60">
                <div class="animate-progress h-full w-full bg-gradient-to-r from-brand/20 via-brand to-brand/20"></div>
              </div>
            </div>

            <p v-if="errorMessage" class="text-sm text-error">{{ errorMessage }}</p>
          </div>
        </div>
      </section>

      <!-- Logs + QA -->
      <section class="grid gap-6 lg:grid-cols-3">
        <div class="lg:col-span-2">
          <LogPanel :logs="logs" />
        </div>
        <QASection
          :key="task?.taskId || 'qa'"
          :site-id="siteId"
          :loading="qaLoading"
          :answer="qaAnswer"
          :sources="qaSources"
          @ask="handleAsk"
        />
      </section>

      <!-- Paths -->
      <section>
        <FunctionalPaths :paths="paths" />
      </section>

      <!-- Pages -->
      <section>
        <PagesList :pages="pages" />
      </section>
    </main>

    <!-- ✅ LoginModal: Top-level, not inside card-body -->
    <LoginModal
      v-if="loginPrompt"
      :show="true"
      :login-url="loginPrompt.url"
      :token="loginPrompt.token"
      @submit="resumeLoginFlow"
      @close="loginPrompt = null"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
import TaskForm from "./components/TaskForm.vue";
import LogPanel from "./components/LogPanel.vue";
import QASection from "./components/QASection.vue";
import FunctionalPaths from "./components/FunctionalPaths.vue";
import PagesList from "./components/PagesList.vue";
import LoginModal from "./components/LoginModal.vue"; // ⚠️ 确保已导入！
import {
  cancelTask,
  createTask,
  fetchPages,
  fetchPaths,
  fetchTaskStatus,
  queryQA,
  resumeLogin,
} from "@/api/client";
import type { FunctionalPath, LogEvent, PageSummary, TaskCreatePayload, TaskInfo } from "@/types";

const creating = ref(false);
const task = ref<TaskInfo | null>(null);
const logs = ref<LogEvent[]>([]);
const pages = ref<PageSummary[]>([]);
const paths = ref<FunctionalPath[]>([]);
const wsRef = ref<WebSocket | null>(null);
const status = ref("idle");
const loginPrompt = ref<{ token: string; url: string } | null>(null);
const errorMessage = ref<string | null>(null);
const qaLoading = ref(false);
const qaAnswer = ref<string | undefined>(undefined);
const qaSources = ref<PageSummary[] | undefined>(undefined);

const RUNNING_STATES = ["queued", "running", "STARTED", "paused"] as const;
type RunningStatus = (typeof RUNNING_STATES)[number];
const siteId = computed(() => task.value?.siteId);
const isRunning = computed(() => RUNNING_STATES.includes(status.value as RunningStatus));

const statusLabel = computed(() => {
  const mapping: Record<string, string> = {
    idle: "未开始",
    queued: "排队中",
    running: "执行中",
    STARTED: "执行中",
    cancelled: "已取消",
    paused: "等待登录",
    failed: "失败",
    completed: "完成",
    SUCCESS: "完成",
  };
  return mapping[status.value] || status.value;
});

const statusBadge = computed(() => {
  if (["completed", "SUCCESS"].includes(status.value)) return "badge-success";
  if (["failed"].includes(status.value)) return "badge-error";
  if (["paused"].includes(status.value)) return "badge-warning";
  return "badge-info";
});

const latestLogSummary = computed(() => {
  if (!logs.value.length) {
    return null;
  }

  const lastLog = logs.value[logs.value.length - 1];
  if (lastLog.message) {
    return lastLog.message;
  }
  if (lastLog.type) {
    return `最新事件：${lastLog.type}`;
  }
  return null;
});

async function stopActiveTaskIfNeeded() {
  if (!task.value) {
    wsRef.value?.close();
    wsRef.value = null;
    return;
  }

  if (RUNNING_STATES.includes(status.value as RunningStatus)) {
    try {
      await cancelTask(task.value.taskId);
      logs.value.push({
        type: "info",
        message: "已自动取消上一个任务",
        timestamp: new Date().toLocaleTimeString(),
      });
    } catch (error) {
      logs.value.push({
        type: "error",
        message: `取消上一任务失败: ${(error as Error).message}`,
        timestamp: new Date().toLocaleTimeString(),
      });
    }
  }

  wsRef.value?.close();
  wsRef.value = null;
  task.value = null;
  status.value = "idle";
  loginPrompt.value = null;
}

async function startTask(payload: TaskCreatePayload) {
  creating.value = true;
  errorMessage.value = null;
  try {
    await stopActiveTaskIfNeeded();
    const info = await createTask(payload);
    task.value = info;
    status.value = info.status;
    logs.value = [];
    pages.value = [];
    paths.value = [];
    qaAnswer.value = undefined;
    qaSources.value = undefined;
    loginPrompt.value = null;
    connectSocket(info.taskId);
  } catch (error) {
    errorMessage.value = (error as Error).message;
  } finally {
    creating.value = false;
  }
}

function connectSocket(taskId: string) {
  if (wsRef.value) {
    wsRef.value.close();
    wsRef.value = null;
  }

  const wsBase = import.meta.env.VITE_WS_BASE || `${window.location.origin.replace("http", "ws")}/ws`;
  const socket = new WebSocket(`${wsBase}/tasks/${taskId}`);
  const socketTaskId = taskId;

  socket.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data);
      logs.value.push({ ...payload, timestamp: new Date().toLocaleTimeString() });
      handleLogEvent(payload);
    } catch (error) {
      logs.value.push({ type: "raw", message: event.data, timestamp: new Date().toLocaleTimeString() });
    }
  };

  socket.onopen = () => {
    logs.value.push({
      type: "connected",
      message: "WebSocket 已连接",
      timestamp: new Date().toLocaleTimeString()
    });
  };

  socket.onclose = (event) => {
    logs.value.push({
      type: "disconnected",
      message: `WebSocket 已断开 (代码: ${event.code})`,
      timestamp: new Date().toLocaleTimeString()
    });

    if (wsRef.value === socket) {
      wsRef.value = null;
    }

    const shouldReconnect =
      task.value?.taskId === socketTaskId &&
      RUNNING_STATES.includes(status.value as RunningStatus) &&
      event.code !== 1000;

    if (shouldReconnect) {
      setTimeout(() => {
        if (task.value?.taskId !== socketTaskId) {
          return;
        }
        logs.value.push({
          type: "info",
          message: "尝试重新连接...",
          timestamp: new Date().toLocaleTimeString()
        });
        connectSocket(socketTaskId);
      }, 3000);
    }
  };

  socket.onerror = (error) => {
    logs.value.push({
      type: "error",
      message: `WebSocket 错误: ${error}`,
      timestamp: new Date().toLocaleTimeString()
    });
  };

  wsRef.value = socket;
}

async function syncTaskStatusFromServer(taskId: string) {
  try {
    const statusResp = await fetchTaskStatus(taskId);
    status.value = statusResp.status;
  } catch (error) {
    logs.value.push({
      type: "error",
      message: `获取任务状态失败: ${(error as Error).message}`,
      timestamp: new Date().toLocaleTimeString(),
    });
  }
}

function handleLogEvent(event: Record<string, any>) {
  if (event.type === "connected" && task.value?.taskId) {
    void syncTaskStatusFromServer(task.value.taskId);
  }

  if (event.status) {
    status.value = event.status;
    if (["completed", "SUCCESS", "failed", "cancelled"].includes(event.status)) {
      refreshArtifacts();
    }
  }
  if (event.type === "login_required") {
    loginPrompt.value = { token: event.token, url: event.url };
    status.value = "paused";
  }
  if (event.type === "login_continue" || event.type === "login_resumed" || event.type === "login_success") {
    loginPrompt.value = null;
    // 登录完成后，如果之前处于暂停状态，则恢复为执行中，避免任务一直显示“等待登录”
    if (status.value === "paused") {
      status.value = "running";
    }
  }
  if (event.type === "finished" && siteId.value) {
    refreshArtifacts();
  }
}

async function refreshArtifacts() {
  if (!siteId.value) return;
  try {
    const [pageList, pathList] = await Promise.all([
      fetchPages(siteId.value),
      fetchPaths(siteId.value),
    ]);
    pages.value = pageList;
    paths.value = pathList;
  } catch (error) {
    errorMessage.value = (error as Error).message;
  }
}

async function handleAsk(question: string) {
  if (!siteId.value) return;
  qaLoading.value = true;
  qaAnswer.value = undefined;
  qaSources.value = undefined;
  try {
    const response = await queryQA(siteId.value, question);
    qaAnswer.value = response.answer;
    qaSources.value = response.sources;
  } catch (error) {
    qaAnswer.value = `回答失败：${(error as Error).message}`;
  } finally {
    qaLoading.value = false;
  }
}

async function resumeLoginFlow() {
  if (!task.value || !loginPrompt.value) return;
  try {
    await resumeLogin(task.value.taskId, loginPrompt.value.token);
  } catch (error) {
    errorMessage.value = (error as Error).message;
  }
}

async function cancelCurrent() {
  if (!task.value) return;
  await cancelTask(task.value.taskId);
  status.value = "cancelled";
  wsRef.value?.close();
  wsRef.value = null;
}

onBeforeUnmount(() => {
  wsRef.value?.close();
});
</script>

<style scoped>
.animate-progress {
  animation: progressShimmer 1.6s linear infinite;
  background-size: 200% 100%;
}

@keyframes progressShimmer {
  0% {
    background-position: 0% 50%;
  }
  100% {
    background-position: 200% 50%;
  }
}
</style>
