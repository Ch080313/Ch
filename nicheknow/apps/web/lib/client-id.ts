/**
 * 访客标识：首次访问生成 UUID 存 localStorage，之后所有个人向请求都带
 * `X-Client-Id` 头。服务端拿它派生不可反推的 user_id，不采集设备指纹。
 */
const KEY = "nk:client";

export function getClientId(): string {
  if (typeof window === "undefined") return "";
  try {
    const saved = window.localStorage.getItem(KEY);
    if (saved && /^[A-Za-z0-9_-]{8,64}$/.test(saved)) return saved;
    const fresh =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `nk-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    window.localStorage.setItem(KEY, fresh);
    return fresh;
  } catch {
    return "";
  }
}
