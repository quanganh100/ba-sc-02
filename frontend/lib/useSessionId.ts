import { useAuth } from "@/components/AuthProvider";

const GUEST_SESSION_KEY = "da2_guest_session_id";

function getGuestSessionId(): string {
  if (typeof window === "undefined") return "server-side";
  // sessionStorage (không phải localStorage) — tự động bị xóa khi đóng tab/trình duyệt,
  // đúng yêu cầu: khách thoát ra thì không giữ lại lịch sử chat.
  let id = sessionStorage.getItem(GUEST_SESSION_KEY);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(GUEST_SESSION_KEY, id);
  }
  return id;
}

/** Tạo session_id MỚI cho khách — dùng khi bấm "Xoá cuộc trò chuyện" để bắt đầu phiên sạch. */
export function resetGuestSession(): string {
  if (typeof window === "undefined") return "server-side";
  const newId = crypto.randomUUID();
  sessionStorage.setItem(GUEST_SESSION_KEY, newId);
  return newId;
}

/**
 * Trả về session_id để gửi lên backend.
 * - Đã đăng nhập: dùng `user-{id}` — CỐ ĐỊNH theo tài khoản, không đổi giữa các lần
 *   truy cập, để (sau khi backend có endpoint lấy lại lịch sử) người dùng đăng nhập lại
 *   ở máy khác vẫn thấy đúng cuộc trò chuyện của mình.
 * - Khách: ID ngẫu nhiên lưu tạm trong sessionStorage, mất khi đóng tab.
 */
export function useSessionId(): string {
  const { user } = useAuth();
  if (user) return `user-${user.id}`;
  return getGuestSessionId();
}
