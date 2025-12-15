import type {
  FunctionalPath,
  PageSummary,
  QAResponsePayload,
  TaskCreatePayload,
  TaskInfo,
  TaskResponsePayload,
  TaskStatusPayload,
} from "@/types";

const API_BASE = import.meta.env.VITE_API_BASE || "/api";

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || response.statusText);
  }
  return (await response.json()) as T;
}

export async function createTask(payload: TaskCreatePayload): Promise<TaskInfo> {
  const response = await fetch(`${API_BASE}/tasks`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await handleResponse<TaskResponsePayload>(response);
  return { taskId: data.task_id, siteId: data.site_id, status: data.status };
}

export async function cancelTask(taskId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/tasks/${taskId}`, { method: "DELETE" });
  await handleResponse(response);
}

export async function fetchTaskStatus(taskId: string): Promise<TaskStatusPayload> {
  const response = await fetch(`${API_BASE}/tasks/${taskId}`);
  return handleResponse<TaskStatusPayload>(response);
}

export async function resumeLogin(taskId: string, token: string): Promise<void> {
  const response = await fetch(`${API_BASE}/tasks/${taskId}/login/resume`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
  await handleResponse(response);
}

export async function fetchPages(siteId: number): Promise<PageSummary[]> {
  const response = await fetch(`${API_BASE}/sites/${siteId}/pages`);
  return handleResponse<PageSummary[]>(response);
}

export async function fetchPaths(siteId: number): Promise<FunctionalPath[]> {
  const response = await fetch(`${API_BASE}/sites/${siteId}/paths`);
  return handleResponse<FunctionalPath[]>(response);
}

export async function queryQA(siteId: number, question: string): Promise<QAResponsePayload> {
  const response = await fetch(`${API_BASE}/qa/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ site_id: siteId, question }),
  });
  return handleResponse<QAResponsePayload>(response);
}
