"use client";

import { useState } from "react";
import Link from "next/link";
import AuthCard from "@/components/AuthCard";
import { forgotPassword } from "@/lib/auth";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [demoResetToken, setDemoResetToken] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const result = await forgotPassword(email);
      setSubmitted(true);
      // DEMO ONLY: hôm nay chưa nối dịch vụ gửi email thật, nên nếu backend trả kèm
      // reset_token trực tiếp (chỉ dùng cho demo), hiển thị luôn link đi tiếp ở đây.
      if (result.reset_token) setDemoResetToken(result.reset_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Có lỗi xảy ra, vui lòng thử lại.");
    } finally {
      setIsSubmitting(false);
    }
  }

  if (submitted) {
    return (
      <AuthCard title="Kiểm tra email của bạn" subtitle="Nếu email tồn tại trong hệ thống, hướng dẫn đặt lại mật khẩu đã được gửi.">
        {demoResetToken && (
          <div className="rounded-lg border border-gold/40 bg-gold/10 p-3 mb-3">
            <p className="text-xs text-neutral-600 mb-2">
              ⚠️ Chế độ demo — chưa nối dịch vụ gửi email thật, nên link đặt lại mật khẩu hiển thị trực tiếp tại đây:
            </p>
            <Link
              href={`/reset-password?token=${demoResetToken}`}
              className="text-sm text-maroon font-medium hover:underline break-all"
            >
              Đặt lại mật khẩu ngay →
            </Link>
          </div>
        )}
        <Link href="/signin" className="text-sm text-maroon hover:underline">
          ← Quay lại đăng nhập
        </Link>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Quên mật khẩu"
      subtitle="Nhập email đã đăng ký, chúng tôi sẽ gửi hướng dẫn đặt lại mật khẩu."
      footer={
        <Link href="/signin" className="text-maroon font-medium hover:underline">
          ← Quay lại đăng nhập
        </Link>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-3">
        <input
          type="email"
          placeholder="Email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-lg border border-neutral-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-maroon/40"
        />

        {error && <p className="text-xs text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full rounded-lg bg-maroon px-4 py-2.5 text-sm font-semibold text-white hover:bg-maroon-dark disabled:opacity-50 transition-colors"
        >
          {isSubmitting ? "Đang gửi..." : "Gửi hướng dẫn"}
        </button>
      </form>
    </AuthCard>
  );
}
