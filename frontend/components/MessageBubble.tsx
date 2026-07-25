import { ChatMessage } from "@/lib/api";

export default function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-4`}>
      <div
        className={`max-w-[80%] rounded-chat px-4 py-3 text-[15px] leading-relaxed ${
          isUser
            ? "bg-maroon text-white rounded-br-md"
            : "bg-white border border-neutral-200 text-neutral-800 rounded-bl-md shadow-sm"
        }`}
      >
        <p className="whitespace-pre-wrap">{message.content}</p>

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
                    className="text-xs text-maroon/80 hover:text-maroon underline underline-offset-2 break-all"
                  >
                    {src}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
