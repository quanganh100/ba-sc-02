"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ChatMessage, submitFeedback } from "@/lib/api";
import { useSessionId } from "@/lib/useSessionId";

function formatSourceLabel(url: string): string {
  try {
    const u = new URL(url);
    const host = u.hostname.replace(/^www\./, "");
    const segments = u.pathname.split("/").filter(Boolean);
    const last = segments[segments.length - 1] || "";
    const readable = last
      .replace(/[-_]/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase());
    return readable ? `${host} — ${readable}` : host;
  } catch {
    return url;
  }
}

export default function MessageBubble({
  message,
  disableFeedback = false,
  onEdit,
  disableEdit = false,
}: {
  message: ChatMessage;
  disableFeedback?: boolean;
  onEdit?: (newContent: string) => void;
  disableEdit?: boolean;
}) {
  const isUser = message.role === "user";
  const sessionId = useSessionId();
  const [feedbackGiven, setFeedbackGiven] = useState<1 | -1 | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [editValue, setEditValue] = useState(message.content);
  const [showChunkDetails, setShowChunkDetails] = useState(false);

  async function handleFeedback(rating: 1 | -1) {
    if (feedbackGiven || !message.question) return;
    setFeedbackGiven(rating);
    try {
      await submitFeedback(sessionId, message.question, message.content, rating);
    } catch {
      // Feedback là tính năng phụ — lỗi ở đây không cần làm phiền người dùng
    }
  }

  function startEditing() {
    setEditValue(message.content);
    setIsEditing(true);
  }

  function submitEdit() {
    const trimmed = editValue.trim();
    if (!trimmed || !onEdit) return;
    setIsEditing(false);
    onEdit(trimmed);
  }

  function handleEditKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitEdit();
    } else if (e.key === "Escape") {
      setIsEditing(false);
    }
  }

  if (isUser && isEditing) {
    return (
      <div className="flex justify-end mb-4">
        <div className="max-w-[80%] w-full rounded-chat rounded-br-md border-2 border-maroon/40 bg-white px-3 py-2">
          <textarea
            autoFocus
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onKeyDown={handleEditKeyDown}
            rows={Math.min(6, Math.max(2, editValue.split("\n").length))}
            className="w-full resize-none text-[15px] text-neutral-800 focus:outline-none"
          />
          <div className="flex justify-end gap-2 mt-1.5">
            <button
              onClick={() => setIsEditing(false)}
              className="text-xs text-neutral-400 hover:text-neutral-600 px-2 py-1 transition-colors"
            >
              Huỷ
            </button>
            <button
              onClick={submitEdit}
              disabled={!editValue.trim()}
              className="text-xs bg-maroon text-white rounded-md px-3 py-1 hover:bg-maroon-dark disabled:opacity-40 transition-colors"
            >
              Gửi lại
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-4 group`}>
      <div className={`flex flex-col ${isUser ? "items-end" : "items-start"} max-w-[80%]`}>
        <div
          className={`rounded-chat px-4 py-3 text-[15px] leading-relaxed ${
            isUser
              ? "bg-maroon text-white rounded-br-md"
              : "bg-white border border-neutral-200 text-neutral-800 rounded-bl-md shadow-sm"
          }`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="markdown-answer">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                  strong: ({ children }) => <strong className="font-semibold text-maroon-dark">{children}</strong>,
                  h1: ({ children }) => <h3 className="font-display text-base text-maroon mt-3 mb-1.5 first:mt-0">{children}</h3>,
                  h2: ({ children }) => <h3 className="font-display text-base text-maroon mt-3 mb-1.5 first:mt-0">{children}</h3>,
                  h3: ({ children }) => <h4 className="font-semibold text-sm text-maroon mt-2 mb-1 first:mt-0">{children}</h4>,
                  ul: ({ children }) => <ul className="list-disc pl-5 mb-2 space-y-0.5">{children}</ul>,
                  ol: ({ children }) => <ol className="list-decimal pl-5 mb-2 space-y-0.5">{children}</ol>,
                  li: ({ children }) => <li>{children}</li>,
                  a: ({ href, children }) => (
                    <a href={href} target="_blank" rel="noopener noreferrer" className="text-maroon underline underline-offset-2 hover:text-maroon-dark">
                      {children}
                    </a>
                  ),
                  table: ({ children }) => (
                    <div className="overflow-x-auto mb-2">
                      <table className="min-w-full text-xs border-collapse">{children}</table>
                    </div>
                  ),
                  th: ({ children }) => <th className="border border-neutral-200 bg-neutral-50 px-2 py-1.5 text-left font-semibold">{children}</th>,
                  td: ({ children }) => <td className="border border-neutral-200 px-2 py-1.5">{children}</td>,
                  code: ({ children }) => <code className="bg-neutral-100 rounded px-1 py-0.5 text-xs">{children}</code>,
                }}
              >
                {message.content}
              </ReactMarkdown>
            </div>
          )}

          {!isUser && message.sources && message.sources.length > 0 && (
            <div className="mt-3 border-t border-neutral-100 pt-2">
              <p className="text-xs font-medium text-neutral-400 mb-1">Nguồn tham khảo</p>
              <ul className="space-y-0.5">
                {message.sources.map((src) => (
                  <li key={src}>
                    <a
                      href={src}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={src}
                      className="text-xs text-maroon/80 hover:text-maroon underline underline-offset-2"
                    >
                      {formatSourceLabel(src)}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {!isUser && message.usedChunks && message.usedChunks.length > 0 && (
            <div className="mt-2 border-t border-neutral-100 pt-2">
              <button
                onClick={() => setShowChunkDetails((v) => !v)}
                className="text-xs text-neutral-400 hover:text-maroon transition-colors"
              >
                {showChunkDetails ? "▾" : "▸"} Xem chi tiết dữ liệu đã dùng (giám sát)
              </button>

              {showChunkDetails && (
                <div className="mt-2 space-y-2">
                  {message.usedChunks.map((chunk, idx) => (
                    <div key={chunk.id} className="rounded-lg border border-neutral-200 bg-neutral-50 p-2">
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[11px] font-mono text-neutral-400" title={chunk.id}>
                          Chunk #{idx + 1} · ID: {chunk.id.slice(0, 8)}...
                        </span>
                        <span className="text-[11px] text-neutral-400">độ liên quan: {chunk.score}</span>
                      </div>
                      <p className="text-[11px] text-neutral-400 mb-1 truncate" title={chunk.source_url}>
                        {formatSourceLabel(chunk.source_url)}
                      </p>
                      <p className="text-xs text-neutral-600 whitespace-pre-wrap max-h-32 overflow-y-auto">
                        {chunk.text}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {!isUser && !disableFeedback && message.question && message.content && (
            <div className="mt-2.5 flex items-center gap-1.5">
              <span className="text-xs text-neutral-400 mr-1">Câu trả lời có hữu ích không?</span>
              <button
                onClick={() => handleFeedback(1)}
                disabled={feedbackGiven !== null}
                className={`text-sm transition-colors ${
                  feedbackGiven === 1 ? "opacity-100" : feedbackGiven ? "opacity-30" : "opacity-60 hover:opacity-100"
                }`}
                aria-label="Câu trả lời hữu ích"
              >
                👍
              </button>
              <button
                onClick={() => handleFeedback(-1)}
                disabled={feedbackGiven !== null}
                className={`text-sm transition-colors ${
                  feedbackGiven === -1 ? "opacity-100" : feedbackGiven ? "opacity-30" : "opacity-60 hover:opacity-100"
                }`}
                aria-label="Câu trả lời chưa hữu ích"
              >
                👎
              </button>
              {feedbackGiven && <span className="text-xs text-neutral-400">Cảm ơn phản hồi của bạn!</span>}
            </div>
          )}
        </div>

        {isUser && onEdit && (
          <button
            onClick={startEditing}
            disabled={disableEdit}
            className="text-xs text-neutral-400 hover:text-maroon mt-1 mr-1 opacity-0 group-hover:opacity-100 disabled:opacity-0 transition-opacity"
          >
            ✏️ Sửa
          </button>
        )}

        {message.timestamp && (
          <span className="text-[11px] text-neutral-300 mt-1 px-1">{message.timestamp}</span>
        )}
      </div>
    </div>
  );
}
