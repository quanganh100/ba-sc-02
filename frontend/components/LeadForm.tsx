"use client";

import { useState } from "react";
import { submitLead } from "@/lib/api";
import { useSessionId } from "@/lib/useSessionId";

export default function LeadForm() {
  const sessionId = useSessionId();
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [status, setStatus] = useState<"idle" | "submitting" | "success" | "error">("idle");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || !contact.trim()) {
      setStatus("error");
      return;
    }

    setStatus("submitting");
    try {
      await submitLead({ name, contact }, sessionId);
      setStatus("success");
      setName("");
      setContact("");
    } catch {
      setStatus("error");
    }
  }

  if (status === "success") {
    return (
      <div className="rounded-2xl border border-gold/40 bg-gold/10 p-5">
        <p className="font-display text-lg text-maroon mb-1">Đã ghi nhận thông tin!</p>
        <p className="text-sm text-neutral-600">
          Cảm ơn bạn. Đội ngũ tư vấn viên sẽ liên hệ lại trong thời gian sớm nhất.
        </p>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm">
      <p className="font-display text-lg text-maroon mb-1">Cần tư vấn viên hỗ trợ trực tiếp?</p>
      <p className="text-sm text-neutral-500 mb-4">
        Để lại thông tin, đội ngũ tư vấn ASU sẽ liên hệ lại với bạn.
      </p>

      <div className="space-y-3">
        <input
          type="text"
          placeholder="Họ và tên"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="w-full rounded-lg border border-neutral-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-maroon/40"
        />
        <input
          type="text"
          placeholder="Số điện thoại hoặc email"
          value={contact}
          onChange={(e) => setContact(e.target.value)}
          className="w-full rounded-lg border border-neutral-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-maroon/40"
        />
      </div>

      {status === "error" && (
        <p className="text-xs text-red-600 mt-2">
          Vui lòng nhập đầy đủ họ tên và số điện thoại/email.
        </p>
      )}

      <button
        type="submit"
        disabled={status === "submitting"}
        className="mt-4 w-full rounded-lg bg-gold px-4 py-2.5 text-sm font-semibold text-maroon-dark hover:bg-gold-dark disabled:opacity-50 transition-colors"
      >
        {status === "submitting" ? "Đang gửi..." : "Gửi thông tin"}
      </button>
    </form>
  );
}
