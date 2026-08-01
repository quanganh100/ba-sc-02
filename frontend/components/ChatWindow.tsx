"use client";

import { useState, useRef, useEffect } from "react";
import { ChatMessage, streamChatMessage, deleteChatHistory } from "@/lib/api";
import { useSessionId, resetGuestSession } from "@/lib/useSessionId";
import { useAuth } from "@/components/AuthProvider";
import MessageBubble from "./MessageBubble";

function timeNow(): string {
  return new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

const WELCOME_MESSAGE: ChatMessage = {
  role: "assistant",
  content:
    "Chào bạn! Mình là trợ lý tư vấn tuyển sinh Đại học Arizona State University (ASU). " +
    "Bạn có thể hỏi mình về điều kiện nhập học, học phí, học bổng, ngành học, hoặc bất kỳ thắc mắc nào về ASU nhé.",
};

export default function ChatWindow() {
  const sessionId = useSessionId();
  const { user } = useAuth();
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MESSAGE]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsHumanNotice, setNeedsHumanNotice] = useState(false);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [lastQuestion, setLastQuestion] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, isLoading]);

  async function askQuestion(question: string, replaceLastAssistant = false) {
    if (!question.trim() || isLoading) return;

    setError(null);
    setSuggestions([]);
    setNeedsHumanNotice(false);
    setLastQuestion(question);
    setIsLoading(true);

    setMessages((prev) => {
      const base = replaceLastAssistant ? prev.slice(0, -1) : prev;
      return replaceLastAssistant
        ? base
        : [...base, { role: "user", content: question, timestamp: timeNow() }];
    });

    // Bong bóng assistant rỗng, gắn sẵn "question" để dùng khi gửi feedback 👍/👎 sau này
    setMessages((prev) => [...prev, { role: "assistant", content: "", question, timestamp: timeNow() }]);

    try {
      for await (const event of streamChatMessage(question, sessionId)) {
        if (event.type === "delta") {
          setMessages((prev) => {
            const updated = [...prev];
            const last = updated[updated.length - 1];
            updated[updated.length - 1] = { ...last, content: last.content + event.text };
            return updated;
          });
        } else if (event.type === "done") {
          setMessages((prev) => {
            const updated = [...prev];
            const last = updated[updated.length - 1];
            updated[updated.length - 1] = { ...last, sources: event.sources, usedChunks: event.used_chunks };
            return updated;
          });
          setNeedsHumanNotice(event.needs_human);
          setSuggestions(event.suggestions || []);
        } else if (event.type === "error") {
          // Lỗi xảy ra ở backend SAU KHI đã kết nối thành công (Anthropic/Jina lỗi, hết hạn mức...)
          setError(event.message);
        }
      }
    } catch (err) {
      // fetch thất bại hoàn toàn / không tới được backend -> đúng nghĩa "mất kết nối"
      if (err instanceof Error && err.message === "NETWORK_ERROR") {
        setError("Không thể kết nối tới máy chủ tư vấn. Vui lòng kiểm tra mạng và thử lại.");
      } else {
        setError("Đã có lỗi không xác định xảy ra. Vui lòng thử lại.");
      }
    } finally {
      setIsLoading(false);
    }
  }

  async function handleSend() {
    const trimmed = input.trim();
    if (!trimmed) return;
    setInput("");
    await askQuestion(trimmed);
  }

  function handleRegenerate() {
    if (lastQuestion) askQuestion(lastQuestion, true);
  }

  /**
   * Sửa 1 câu hỏi đã gửi trước đó (giống ChatGPT/Claude): xoá tin nhắn đó và toàn bộ
   * các tin nhắn phía SAU nó (vì chúng thuộc "nhánh hội thoại cũ", không còn hợp lệ sau
   * khi câu hỏi đổi), rồi gửi lại như 1 câu hỏi mới.
   */
  function handleEditMessage(index: number, newContent: string) {
    if (isLoading) return;
    setMessages((prev) => prev.slice(0, index));
    askQuestion(newContent);
  }

  /**
   * Xoá toàn bộ cuộc trò chuyện: xoá lịch sử đã lưu ở backend (nếu có), reset giao diện
   * về trạng thái ban đầu. Với khách, đồng thời tạo session_id MỚI để bắt đầu phiên sạch
   * (người dùng đã đăng nhập giữ nguyên session cố định theo tài khoản).
   */
  async function handleDeleteConversation() {
    if (isLoading) return;
    if (!window.confirm("Bạn có chắc muốn xoá toàn bộ cuộc trò chuyện này? Không thể hoàn tác.")) return;

    try {
      await deleteChatHistory(sessionId);
    } catch {
      // Dù xoá ở server thất bại, vẫn cho phép xoá giao diện phía người dùng để trải nghiệm không bị kẹt
    }

    if (!user) resetGuestSession();

    setMessages([WELCOME_MESSAGE]);
    setSuggestions([]);
    setError(null);
    setNeedsHumanNotice(false);
    setLastQuestion(null);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  const lastMessage = messages[messages.length - 1];
  const canRegenerate = !isLoading && lastQuestion && lastMessage?.role === "assistant" && lastMessage.content;

  return (
    <div className="flex flex-col h-full">
      <div className="flex justify-end border-b border-neutral-100 px-4 py-1.5 sm:px-6">
        <button
          onClick={handleDeleteConversation}
          disabled={isLoading}
          className="text-xs text-neutral-400 hover:text-red-600 disabled:opacity-40 transition-colors"
        >
          🗑️ Xoá cuộc trò chuyện
        </button>
      </div>

      <div ref={scrollRef} className="chat-scroll flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        {messages.map((msg, i) => (
          <MessageBubble
            key={i}
            message={msg}
            disableFeedback={isLoading && i === messages.length - 1}
            disableEdit={isLoading}
            onEdit={msg.role === "user" ? (newContent) => handleEditMessage(i, newContent) : undefined}
          />
        ))}

        {isLoading && !messages[messages.length - 1]?.content && (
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

        {canRegenerate && (
          <button
            onClick={handleRegenerate}
            className="text-xs text-neutral-400 hover:text-maroon transition-colors mb-4 ml-1"
          >
            🔄 Thử lại câu trả lời này
          </button>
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

      {!isLoading && suggestions.length > 0 && (
        <div className="border-t border-neutral-100 bg-neutral-50/50 px-4 py-2.5 sm:px-6">
          <div className="flex flex-wrap gap-2">
            {suggestions.map((s, i) => (
              <button
                key={i}
                onClick={() => askQuestion(s)}
                className="text-xs rounded-full border border-maroon/25 bg-white px-3 py-1.5 text-maroon hover:bg-maroon/5 transition-colors"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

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
