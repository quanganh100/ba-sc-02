"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/components/AuthProvider";
import { updateProfile, changePassword } from "@/lib/auth";

export default function ProfilePage() {
  const router = useRouter();
  const { user, isLoading, setUser, logout } = useAuth();

  const [name, setName] = useState("");
  const [profileStatus, setProfileStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [profileError, setProfileError] = useState<string | null>(null);

  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordStatus, setPasswordStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [passwordError, setPasswordError] = useState<string | null>(null);

  // Bảo vệ route: chưa đăng nhập thì đá về trang signin
  useEffect(() => {
    if (!isLoading && !user) router.push("/signin");
    if (user) setName(user.name);
  }, [isLoading, user, router]);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setProfileStatus("saving");
    setProfileError(null);
    try {
      const updated = await updateProfile(name);
      setUser(updated);
      setProfileStatus("saved");
      setTimeout(() => setProfileStatus("idle"), 2000);
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : "Không lưu được thông tin.");
      setProfileStatus("error");
    }
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPasswordStatus("saving");
    setPasswordError(null);
    try {
      await changePassword(oldPassword, newPassword);
      setOldPassword("");
      setNewPassword("");
      setPasswordStatus("saved");
      setTimeout(() => setPasswordStatus("idle"), 2000);
    } catch (err) {
      setPasswordError(err instanceof Error ? err.message : "Không đổi được mật khẩu.");
      setPasswordStatus("error");
    }
  }

  if (isLoading || !user) {
    return <main className="min-h-screen flex items-center justify-center text-neutral-400 text-sm">Đang tải...</main>;
  }

  return (
    <main className="min-h-screen bg-cream">
      <header className="border-b border-neutral-200 bg-white px-4 py-4 sm:px-8">
        <div className="mx-auto flex max-w-2xl items-center justify-between">
          <Link href="/" className="flex items-center gap-2">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-maroon text-gold font-display font-semibold">A</div>
            <span className="font-display text-maroon text-sm">Tư vấn tuyển sinh ASU</span>
          </Link>
          <button onClick={logout} className="text-sm text-neutral-500 hover:text-maroon transition-colors">
            Đăng xuất
          </button>
        </div>
      </header>

      <div className="mx-auto max-w-2xl px-4 py-8 sm:px-8 space-y-6">
        <div>
          <h1 className="font-display text-2xl text-maroon">Thông tin tài khoản</h1>
          <p className="text-sm text-neutral-500 mt-1">
            Vai trò: <span className="font-medium text-neutral-700">{user.role === "admin" ? "Quản trị viên" : "Sinh viên"}</span>
          </p>
        </div>

        {/* Thông tin cá nhân */}
        <form onSubmit={handleSaveProfile} className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="font-display text-lg text-maroon">Thông tin cá nhân</h2>

          <div>
            <label className="text-xs text-neutral-500 mb-1 block">Họ và tên</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border border-neutral-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-maroon/40"
            />
          </div>

          <div>
            <label className="text-xs text-neutral-500 mb-1 block">Email</label>
            <input
              type="email"
              value={user.email}
              disabled
              className="w-full rounded-lg border border-neutral-200 bg-neutral-50 px-3 py-2 text-sm text-neutral-400"
            />
            <p className="text-xs text-neutral-400 mt-1">Email không thể thay đổi.</p>
          </div>

          {profileError && <p className="text-xs text-red-600">{profileError}</p>}
          {profileStatus === "saved" && <p className="text-xs text-green-600">Đã lưu thay đổi.</p>}

          <button
            type="submit"
            disabled={profileStatus === "saving"}
            className="rounded-lg bg-maroon px-4 py-2 text-sm font-semibold text-white hover:bg-maroon-dark disabled:opacity-50 transition-colors"
          >
            {profileStatus === "saving" ? "Đang lưu..." : "Lưu thay đổi"}
          </button>
        </form>

        {/* Đổi mật khẩu */}
        <form onSubmit={handleChangePassword} className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="font-display text-lg text-maroon">Đổi mật khẩu</h2>

          <input
            type="password"
            placeholder="Mật khẩu hiện tại"
            required
            value={oldPassword}
            onChange={(e) => setOldPassword(e.target.value)}
            className="w-full rounded-lg border border-neutral-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-maroon/40"
          />
          <input
            type="password"
            placeholder="Mật khẩu mới (tối thiểu 6 ký tự)"
            required
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="w-full rounded-lg border border-neutral-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-maroon/40"
          />

          {passwordError && <p className="text-xs text-red-600">{passwordError}</p>}
          {passwordStatus === "saved" && <p className="text-xs text-green-600">Đã đổi mật khẩu.</p>}

          <button
            type="submit"
            disabled={passwordStatus === "saving"}
            className="rounded-lg bg-maroon px-4 py-2 text-sm font-semibold text-white hover:bg-maroon-dark disabled:opacity-50 transition-colors"
          >
            {passwordStatus === "saving" ? "Đang đổi..." : "Đổi mật khẩu"}
          </button>
        </form>

        {user.role === "admin" && (
          <div className="rounded-2xl border border-gold/40 bg-gold/10 p-5">
            <p className="font-display text-lg text-maroon mb-1">Trang quản trị</p>
            <p className="text-sm text-neutral-600 mb-3">Nạp dữ liệu, xem lead, quản lý người dùng.</p>
            <Link href="/admin" className="text-sm text-maroon font-medium hover:underline">
              Vào trang quản trị →
            </Link>
          </div>
        )}
      </div>
    </main>
  );
}
