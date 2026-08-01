const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "da2_auth_token";

export type UserRole = "student" | "admin";

export type User = {
  id: string;
  name: string;
  email: string;
  role: UserRole;
};

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

function authHeaders(): HeadersInit {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handleAuthResponse(res: Response) {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Lỗi ${res.status}`);
  }
  return res.json();
}

/** POST /auth/signup — { name, email, password } -> { user, token } */
export async function signup(name: string, email: string, password: string): Promise<User> {
  const res = await fetch(`${API_URL}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, email, password }),
  });
  const data = await handleAuthResponse(res);
  setToken(data.token);
  return data.user;
}

/** POST /auth/signin — { email, password } -> { user, token } */
export async function signin(email: string, password: string): Promise<User> {
  const res = await fetch(`${API_URL}/auth/signin`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await handleAuthResponse(res);
  setToken(data.token);
  return data.user;
}

export function signout() {
  clearToken();
}

/** GET /auth/me — dùng token hiện có để lấy lại thông tin user (khôi phục phiên đăng nhập) */
export async function fetchCurrentUser(): Promise<User | null> {
  const token = getToken();
  if (!token) return null;

  const res = await fetch(`${API_URL}/auth/me`, { headers: authHeaders() });
  if (!res.ok) {
    clearToken(); // token hết hạn/không hợp lệ
    return null;
  }
  return res.json();
}

/** PATCH /auth/profile — cập nhật tên (email/role không cho tự đổi qua form này) */
export async function updateProfile(name: string): Promise<User> {
  const res = await fetch(`${API_URL}/auth/profile`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ name }),
  });
  return handleAuthResponse(res);
}

/** POST /auth/change-password — đổi mật khẩu khi đã đăng nhập (cần mật khẩu cũ) */
export async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
  const res = await fetch(`${API_URL}/auth/change-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
  });
  await handleAuthResponse(res);
}

/**
 * POST /auth/forgot-password — { email } -> { success }
 * GHI CHÚ: hôm nay chưa gửi email thật — backend (sẽ làm sau) có thể tạm trả về
 * success luôn mà không gửi gì, hoặc trả kèm reset_token trực tiếp trong response
 * (CHỈ tạm thời cho demo — không làm vậy khi lên production thật).
 */
export async function forgotPassword(email: string): Promise<{ success: boolean; reset_token?: string }> {
  const res = await fetch(`${API_URL}/auth/forgot-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  return handleAuthResponse(res);
}

/** POST /auth/reset-password — { reset_token, new_password } -> { success } */
export async function resetPassword(resetToken: string, newPassword: string): Promise<void> {
  const res = await fetch(`${API_URL}/auth/reset-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reset_token: resetToken, new_password: newPassword }),
  });
  await handleAuthResponse(res);
}
