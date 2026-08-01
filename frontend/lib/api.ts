import { getToken } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: string[];
  usedChunks?: UsedChunk[];
  question?: string; // câu hỏi đã tạo ra câu trả lời này (dùng khi gửi feedback 👍/👎)
  timestamp?: string;
};

export type UsedChunk = {
  id: string;
  source_url: string;
  score: number;
  text: string;
};

export type ChatResponse = {
  answer: string;
  nganh_quan_tam: string | null;
  needs_human: boolean;
  sources: string[];
};

export async function sendChatMessage(question: string, sessionId: string): Promise<ChatResponse> {
  const res = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, question }),
  });

  if (!res.ok) {
    throw new Error(`Lỗi gọi backend: ${res.status}`);
  }

  return res.json();
}

export type ChatStreamEvent =
  | { type: "delta"; text: string }
  | {
      type: "done";
      sources: string[];
      used_chunks: UsedChunk[];
      needs_human: boolean;
      nganh_quan_tam: string | null;
      suggestions: string[];
    }
  | { type: "error"; error_type: "quota_exceeded" | "connection" | "system_error"; message: string };

/**
 * Gọi /chat/stream, đọc dần từng sự kiện SSE (`data: {json}\n\n`) và yield ra
 * cho ChatWindow xử lý ngay khi nhận được — không cần đợi toàn bộ câu trả lời xong.
 *
 * Lỗi ở đây (fetch throw, res.ok=false) nghĩa là KHÔNG kết nối được tới chính backend
 * (mất mạng, backend chưa chạy...) — khác với sự kiện {type: "error"} yield ra từ trong
 * luồng, vốn là lỗi xảy ra ở backend SAU KHI đã kết nối thành công (vd Anthropic/Jina lỗi).
 */
export async function* streamChatMessage(
  question: string,
  sessionId: string
): AsyncGenerator<ChatStreamEvent> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, question }),
    });
  } catch {
    throw new Error("NETWORK_ERROR");
  }

  if (!res.ok || !res.body) {
    throw new Error("NETWORK_ERROR");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const rawEvent = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const line = rawEvent.replace(/^data:\s*/, "").trim();
      if (line) {
        yield JSON.parse(line) as ChatStreamEvent;
      }
    }
  }
}

/** Ghi nhận đánh giá 👍/👎 cho 1 câu trả lời cụ thể. */
export async function submitFeedback(
  sessionId: string,
  question: string,
  answer: string,
  rating: 1 | -1
): Promise<void> {
  const res = await fetch(`${API_URL}/chat/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, question, answer, rating }),
  });
  if (!res.ok) {
    throw new Error(`Lỗi gửi đánh giá: ${res.status}`);
  }
}

/**
 * Xoá toàn bộ lịch sử chat của phiên hiện tại.
 * - Đã đăng nhập: gửi kèm token, backend tự suy session_id từ token (không cần truyền sessionId).
 * - Khách: gửi session_id qua query param.
 */
export async function deleteChatHistory(sessionId: string): Promise<void> {
  const token = getToken();
  const headers: HeadersInit = token ? { Authorization: `Bearer ${token}` } : {};
  const url = token
    ? `${API_URL}/chat/history`
    : `${API_URL}/chat/history?session_id=${encodeURIComponent(sessionId)}`;

  const res = await fetch(url, { method: "DELETE", headers });
  if (!res.ok) {
    throw new Error(`Lỗi xoá lịch sử: ${res.status}`);
  }
}

export type LeadPayload = {
  name: string;
  contact: string; // SĐT hoặc email — backend lưu chung 1 field "contact"
};

export async function submitLead(
  lead: LeadPayload,
  sessionId: string
): Promise<{ success: boolean; session_id: string }> {
  const res = await fetch(`${API_URL}/leads`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, name: lead.name, contact: lead.contact }),
  });

  if (!res.ok) {
    throw new Error(`Lỗi gửi thông tin liên hệ: ${res.status}`);
  }

  return res.json();
}
