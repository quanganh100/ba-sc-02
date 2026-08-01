import Link from "next/link";

export default function GuestBanner() {
  return (
    <div className="bg-gold/10 border-b border-gold/30 px-4 py-2 sm:px-8">
      <div className="mx-auto max-w-6xl flex items-center justify-between gap-3 text-xs sm:text-sm">
        <span className="text-neutral-600">
          Bạn đang dùng chế độ khách — lịch sử trò chuyện sẽ không được lưu lại.
        </span>
        <Link href="/signup" className="text-maroon font-medium hover:underline whitespace-nowrap">
          Đăng ký để lưu lại →
        </Link>
      </div>
    </div>
  );
}
