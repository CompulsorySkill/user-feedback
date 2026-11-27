import { api } from './client';

export type EffectiveRole = 'user' | 'admin' | 'system_admin';

export interface AuthUser {
  id: number;
  email: string;
  display_name: string | null;
  role: EffectiveRole;
}

export interface AuthMe {
  authenticated: boolean;
  /** 管理员能力：admin 与 system_admin 都为真。 */
  is_admin: boolean;
  /** 系统管理员只由 ADMIN_EMAILS 指定，界面不可授予或撤销。 */
  is_system_admin: boolean;
  is_anonymous: boolean;
  user: AuthUser | null;
}

export interface AuthCapabilities {
  sso: boolean;
  dev_login: boolean;
  admin_login: boolean;
}

export function getMe(): Promise<AuthMe> {
  return api.get<AuthMe>('/v1/auth/me');
}

export function getAuthCapabilities(): Promise<AuthCapabilities> {
  return api.get<AuthCapabilities>('/v1/auth/capabilities');
}

export function devLogin(email: string, name?: string): Promise<AuthMe> {
  return api.post<AuthMe>('/v1/auth/dev-login', { email, name: name || null });
}

/** 管理员邮箱 + 密码登录；开发与生产均可用（需配置 ADMIN_EMAILS / ADMIN_PASSWORD）。 */
export function adminLogin(email: string, password: string, name?: string): Promise<AuthMe> {
  return api.post<AuthMe>('/v1/auth/admin-login', { email, password, name: name || null });
}

export function refreshSession(): Promise<AuthMe> {
  return api.post<AuthMe>('/v1/auth/refresh');
}

export function logoutSession(): Promise<{ ok: boolean }> {
  return api.post<{ ok: boolean }>('/v1/auth/logout');
}

export interface SSOLoginResponse {
  redirect_to: string;
}

/** POST 提交 SSO token，避免 token 进入 URL / 浏览器历史。 */
export function ssoLogin(token: string, returnTo?: string | null): Promise<SSOLoginResponse> {
  return api.post<SSOLoginResponse>('/sso/jwt', {
    token,
    return_to: returnTo ?? null,
  });
}
