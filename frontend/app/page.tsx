"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import ChatWindow from "@/components/ChatWindow";
import LeadForm from "@/components/LeadForm";
import WelcomeGate from "@/components/WelcomeGate";
import GuestBanner from "@/components/GuestBanner";
import { useAuth } from "@/components/AuthProvider";

const GUEST_MODE_KEY = "da2_guest_mode";

export default function Home() {
  const { user, isLoading } = useAuth();
  const [isGuest, setIsGuest] = useState(false);
  const [guestFlagLoaded, setGuestFlagLoaded] = useState(false);

  useEffect(() => {
    // sessionStorage: cờ này tự mất khi đóng tab/trình duyệt — đúng yêu cầu
    // "khách thoát ra thì không lưu lại gì", kể cả việc phải chọn lại "dùng thử" từ đầu.
    setIsGuest(sessionStorage.getItem(GUEST_MODE_KEY) === "true");
    setGuestFlagLoaded(true);
  }, []);

  function handleContinueAsGuest() {
    sessionStorage.setItem(GUEST_MODE_KEY, "true");
    setIsGuest(true);
  }

  // Đang xác định trạng thái đăng nhập / đã từng chọn khách hay chưa -> tránh nháy màn hình
  if (isLoading || !guestFlagLoaded) {
    return <main className="min-h-screen flex items-center justify-center text-neutral-400 text-sm">Đang tải...</main>;
  }

  // Chưa đăng nhập VÀ chưa chọn chế độ khách -> bắt buộc qua cổng chào trước
  if (!user && !isGuest) {
    return <WelcomeGate onContinueAsGuest={handleContinueAsGuest} />;
  }

  return (
    <main className="min-h-screen flex flex-col">
      {!user && isGuest && <GuestBanner />}

      <header className="border-b border-neutral-200 bg-white px-4 py-4 sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-maroon text-gold font-display font-semibold">
              A
            </div>
            <div>
              <h1 className="font-display text-lg text-maroon leading-tight">Tư vấn tuyển sinh ASU</h1>
              <p className="text-xs text-neutral-500">Arizona State University · Dành cho học sinh, phụ huynh Việt Nam</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {user ? (
              <Link href="/profile" className="text-sm font-medium text-maroon hover:underline">
                {user.name}
              </Link>
            ) : (
              <>
                <Link href="/signin" className="text-sm text-neutral-600 hover:text-maroon transition-colors">
                  Đăng nhập
                </Link>
                <Link
                  href="/signup"
                  className="rounded-lg bg-maroon px-3 py-1.5 text-sm font-medium text-white hover:bg-maroon-dark transition-colors"
                >
                  Đăng ký
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-6 sm:px-8 lg:flex-row">
        <section className="flex-1 rounded-2xl border border-neutral-200 bg-white shadow-sm overflow-hidden lg:min-h-[70vh]">
          <ChatWindow />
        </section>

        <aside className="lg:w-80 lg:shrink-0">
          <LeadForm />
        </aside>
      </div>
    </main>
  );
}
