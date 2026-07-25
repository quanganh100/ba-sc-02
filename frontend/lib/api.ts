const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const SESSION_STORAGE_KEY = "da2_session_id";

/** Lấy session_id đang dùng, tạo mới nếu chưa có (giữ suốt phiên trình duyệt, giống st.session_state bên Streamlit cũ). */
export function getSessionId(): string {
  if (typeof window === "undefined") return "server-side";
  let id = sessionStorage.getItem(SESSION_STORAGE_KEY);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(SESSION_STORAGE_KEY, id);
  }
  return id;
}

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: string[];
};

export type ChatResponse = {
  answer: string;
  nganh_quan_tam: string | null;
  needs_human: boolean;
  sources: string[];
};

export async function sendChatMessage(question: string): Promise<ChatResponse> {
  const res = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: getSessionId(),
      question,
    }),
  });

  if (!res.ok) {
    throw new Error(`Lỗi gọi backend: ${res.status}`);
  }

  return res.json();
}

export type LeadPayload = {
  name: string;
  contact: string; // SĐT hoặc email — backend lưu chung 1 field "contact"
};

export async function submitLead(lead: LeadPayload): Promise<{ success: boolean; session_id: string }> {
  const res = await fetch(`${API_URL}/leads`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: getSessionId(),
      name: lead.name,
      contact: lead.contact,
    }),
  });

  if (!res.ok) {
    throw new Error(`Lỗi gửi thông tin liên hệ: ${res.status}`);
  }

  return res.json();
}
