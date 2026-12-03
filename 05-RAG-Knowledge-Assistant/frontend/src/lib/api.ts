export const API = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type Citation = {
  n: number;
  title: string;
  heading: string;
  url: string;
  snippet: string;
  score: number;
};

export type Step = { node: string; detail: string; ms: number };

export type ChatResponse = { answer: string; citations: Citation[]; steps: Step[] };

export type Health = {
  status: string;
  store: string;
  chunks: number;
  subjects: number;
  embedding_model: string;
  llm_mode: string;
  llm_model: string | null;
};

async function call<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, options);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // keep the generic message
    }
    throw new Error(message);
  }
  return response.json();
}

export const ragApi = {
  health: () => call<Health>("/health"),

  subjects: () => call<string[]>("/subjects"),

  chat: (message: string, session_id: string, subject: string) =>
    call<ChatResponse>("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, session_id, subject: subject || null }),
    }),
};

export function newSessionId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `s-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}
