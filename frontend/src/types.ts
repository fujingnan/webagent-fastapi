export interface TaskCreatePayload {
  url: string;
  depth_limit?: number;
  max_pages?: number;
  require_login_first?: boolean;
  skip_login?: boolean;
}

export interface TaskResponsePayload {
  task_id: string;
  site_id: number;
  status: string;
}

export interface TaskStatusPayload {
  task_id: string;
  status: string;
  error?: string | null;
}

export interface TaskInfo {
  taskId: string;
  siteId: number;
  status: string;
}

export interface LogEvent {
  type: string;
  data?: Record<string, unknown>;
  message?: string;
  timestamp?: string;
}

export interface PageSummary {
  id: number;
  url: string;
  depth: number;
  title?: string | null;
  summary?: string | null;
  page_type: string;
}

export interface FunctionalPath {
  id: number;
  action_path: string[];
  action_label: string;
  xpath?: string | null;
  page_id: number;
}

export interface QAResponsePayload {
  answer: string;
  confidence: number;
  sources: PageSummary[];
}
