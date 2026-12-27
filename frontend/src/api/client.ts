import axios from "axios";

// ---------------------------------------------------------------- 类型
export interface TokenOut {
  access_token: string;
  expires_in: number;
}

export interface DocumentItem {
  id: number;
  deck_id: number | null;
  filename: string;
  attempt: number;
  preview: boolean;
  file_type: string;
  mode: string;
  status: string;
  char_count: number;
  chunk_count: number;
  card_count: number;
  error_msg: string | null;
  created_at: string;
}

export interface CardItem {
  id: number;
  document_id: number;
  source_chunk_id: number | null;
  kind: "qa" | "outline";
  question: string;
  answer: string;
  favorite: boolean;
  paused: boolean;
  edited_by_user: boolean;
  interval_days: number;
  next_review_at: string | null;
}

export interface SourceOut {
  chunk_id: number;
  content: string;
  char_start: number;
  char_end: number;
  before: string;
  after: string;
}

export interface StatsOut {
  total_cards: number;
  due_today: number;
  mastered: number;
  unseen: number;
  learning: number;
  consolidating: number;
  daily_goal: number;
  heatmap: { date: string; reviewed: number }[];
  streak_days: number;
  daily: { date: string; reviewed: number }[];
}

// ---------------------------------------------------------------- 客户端
export const TOKEN_KEY = "learncard_token";

export const client = axios.create({ baseURL: "/api", timeout: 120000 });

client.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

client.interceptors.response.use(
  (resp) => resp,
  (error) => {
    const url = error.config?.url || "";
    if (error.response?.status === 401 && !url.startsWith("/auth/") && url !== "/me"
        && error.config?.headers?.Authorization === "Bearer " + getToken()) {
      clearToken();
      location.replace("/documents");
    }
    return Promise.reject(error);
  },
);

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem("learncard_email");
}

export interface Account {
  id: number;
  email: string;
  is_guest: boolean;
  guest_expires_at: string | null;
  model_enabled: boolean;
  personal_key: boolean;
}

async function loadAccount(): Promise<Account> {
  const token = getToken();
  if (token) {
    try {
      return (await client.get<Account>("/me")).data;
    } catch (error) {
      if (!axios.isAxiosError(error) || error.response?.status !== 401) throw error;
      if (getToken() === token) clearToken();
    }
  }
  const { data } = await client.post<TokenOut>("/auth/guest");
  setToken(data.access_token);
  return (await client.get<Account>("/me")).data;
}

// 串行处理首次访问，避免两个标签页同时创建不同的体验账号。
let initializing: Promise<Account> | undefined;
export function openAccount(): Promise<Account> {
  if (!initializing) {
    const start = async (): Promise<Account> => {
      if (navigator.locks) return await navigator.locks.request("learncard-session", loadAccount);
      return loadAccount();
    };
    initializing = start().finally(() => { initializing = undefined; });
  }
  return initializing;
}

export function errMsg(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (error.response?.status === 429) return "操作过于频繁，请稍后再试";
    if (Array.isArray(detail)) return detail.map((item) => item.msg).join("，");
  }
  return error instanceof Error ? error.message : "请求失败";
}

// ---------------------------------------------------------------- SSE
export interface ProgressEvent {
  attempt?: number;
  stage: "pending" | "parsing" | "generating" | "done" | "failed" | "cancelled";
  done?: number;
  total?: number;
  card_count?: number;
  message?: string;
}

/**
 * EventSource 不能带 Authorization header，这里用 fetch + ReadableStream 手写解析。
 */
export async function streamProgress(
  documentId: number,
  onEvent: (e: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken();
  const resp = await fetch(`/api/documents/${documentId}/stream`, {
    signal,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!resp.ok || !resp.body) throw new Error("无法建立进度连接");

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      let event = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7).trim();
        if (line.startsWith("data: ")) data = line.slice(6).trim();
      }
      if (!data) continue;
      try {
        const payload = JSON.parse(data);
        onEvent({ ...payload, stage: payload.stage ?? event });
      } catch {
        // 忽略解析失败的心跳
      }
    }
  }
}
