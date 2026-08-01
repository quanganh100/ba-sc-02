"use client";

import Link from "next/link";

export default function WelcomeGate({ onContinueAsGuest }: { onContinueAsGuest: () => void }) {
  return (
    <main className="min-h-screen flex items-center justify-center bg-cream px-4">
      <div className="w-full max-w-sm text-center">
        <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-maroon text-gold font-display font-semibold text-2xl mx-auto mb-5">
          A
        </div>
        <h1 className="font-display text-2xl text-maroon mb-2">Tư vấn tuyển sinh ASU</h1>
        <p className="text-sm text-neutral-500 mb-8">
          Đăng nhập để lưu lại lịch sử trò chuyện và được tư vấn cá nhân hoá, hoặc dùng thử ngay không cần tài khoản.
        </p>

        <div className="space-y-3">
          <Link
            href="/signin"
            className="block w-full rounded-lg bg-maroon px-4 py-2.5 text-sm font-semibold text-white hover:bg-maroon-dark transition-colors"
          >
            Đăng nhập
          </Link>
          <Link
            href="/signup"
            className="block w-full rounded-lg border border-maroon/30 px-4 py-2.5 text-sm font-semibold text-maroon hover:bg-maroon/5 transition-colors"
          >
            Đăng ký tài khoản
          </Link>

          <div className="flex items-center gap-3 py-1">
            <div className="h-px flex-1 bg-neutral-200" />
            <span className="text-xs text-neutral-400">hoặc</span>
            <div className="h-px flex-1 bg-neutral-200" />
          </div>

          <button
            onClick={onContinueAsGuest}
            className="w-full rounded-lg px-4 py-2.5 text-sm font-medium text-neutral-500 hover:text-maroon hover:bg-neutral-50 transition-colors"
          >
            Dùng thử không cần tài khoản →
          </button>
          <p className="text-xs text-neutral-400">
            Ở chế độ khách, lịch sử trò chuyện sẽ không được lưu lại sau khi bạn thoát.
          </p>
        </div>
      </div>
    </main>
  );
}
