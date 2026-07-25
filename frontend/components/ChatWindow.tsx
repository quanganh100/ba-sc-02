"use client";

import { useState, useRef, useEffect } from "react";
import { ChatMessage, sendChatMessage } from "@/lib/api";
import MessageBubble from "./MessageBubble";

const WELCOME_MESSAGE: ChatMessage = {
  role: "assistant",
  content:
    "Chào bạn! Mình là trợ lý tư vấn tuyển sinh Đại học Arizona State University (ASU). " +
    "Bạn có thể hỏi mình về điều kiện nhập học, học phí, học bổng, ngành học, hoặc bất kỳ thắc mắc nào về ASU nhé.",
};

export default function ChatWindow() {
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MESSAGE]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsHumanNotice, setNeedsHumanNotice] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, isLoading]);

  async function handleSend() {
    const trimmed = input.trim();
    if (!trimmed || isLoading) return;

    const userMessage: ChatMessage = { role: "user", content: trimmed };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setIsLoading(true);
    setError(null);

    try {
      // Backend chỉ nhận session_id + question hiện tại (không gửi kèm history —
      // ngữ cảnh nhiều lượt không được server lưu ngoài phần "ngành quan tâm" theo session).
      const response = await sendChatMessage(trimmed);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: response.answer, sources: response.sources },
      ]);
      setNeedsHumanNotice(response.needs_human);
    } catch (err) {
      setError("Không thể kết nối tới máy chủ tư vấn. Vui lòng thử lại sau ít phút.");
    } finally {
      setIsLoading(false);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  return (
    <div className="flex flex-col h-full">
      <div ref={scrollRef} className="chat-scroll flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        {messages.map((msg, i) => (
          <MessageBubble key={i} message={msg} />
        ))}

        {isLoading && (
          <div className="flex justify-start mb-4">
            <div className="bg-white border border-neutral-200 rounded-chat rounded-bl-md px-4 py-3 shadow-sm">
              <span className="flex gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-maroon/40 animate-bounce [animation-delay:-0.3s]" />
                <span className="w-1.5 h-1.5 rounded-full bg-maroon/40 animate-bounce [animation-delay:-0.15s]" />
                <span className="w-1.5 h-1.5 rounded-full bg-maroon/40 animate-bounce" />
              </span>
            </div>
          </div>
        )}

        {needsHumanNotice && (
          <p className="text-sm text-maroon bg-gold/20 border border-gold/40 rounded-lg px-3 py-2 mb-4">
            Đã ghi nhận yêu cầu hỗ trợ trực tiếp — nhân viên tuyển sinh sẽ liên hệ bạn sớm.
          </p>
        )}

        {error && (
          <p className="text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">
            {error}
          </p>
        )}
      </div>

      <div className="border-t border-neutral-200 bg-white px-4 py-3 sm:px-6">
        <div className="flex items-end gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Nhập câu hỏi của bạn về ASU..."
            rows={1}
            className="flex-1 resize-none rounded-xl border border-neutral-300 px-3 py-2.5 text-[15px] focus:outline-none focus:ring-2 focus:ring-maroon/40 focus:border-maroon/40"
          />
          <button
            onClick={handleSend}
            disabled={isLoading || !input.trim()}
            className="rounded-xl bg-maroon px-4 py-2.5 text-white text-sm font-medium hover:bg-maroon-dark disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            Gửi
          </button>
        </div>
      </div>
    </div>
  );
}
