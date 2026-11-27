import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { AuthMe } from '@/api/auth';

const mocks = vi.hoisted(() => ({
  getMe: vi.fn(),
  refreshSession: vi.fn(),
  logoutSession: vi.fn(),
}));

vi.mock('@/api/auth', () => ({
  getMe: mocks.getMe,
  refreshSession: mocks.refreshSession,
  logoutSession: mocks.logoutSession,
}));

import { useAuthStore } from '@/stores/auth';

function me(overrides: Partial<AuthMe> = {}): AuthMe {
  return {
    authenticated: true,
    is_admin: false,
    is_system_admin: false,
    is_anonymous: false,
    user: {
      id: 1,
      email: 'alice@example.com',
      display_name: 'Alice',
      role: 'user',
    },
    ...overrides,
  };
}

describe('auth store 角色派生', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    mocks.getMe.mockReset();
  });

  it('系统管理员同时具备管理员能力', async () => {
    mocks.getMe.mockResolvedValue(
      me({
        is_admin: true,
        is_system_admin: true,
        user: {
          id: 1,
          email: 'boss@example.com',
          display_name: 'Boss',
          role: 'system_admin',
        },
      }),
    );
    const auth = useAuthStore();
    await auth.hydrate();

    expect(auth.isAdmin).toBe(true);
    expect(auth.isSystemAdmin).toBe(true);
  });

  it('普通管理员不是系统管理员', async () => {
    mocks.getMe.mockResolvedValue(
      me({
        is_admin: true,
        user: { id: 2, email: 'admin@example.com', display_name: null, role: 'admin' },
      }),
    );
    const auth = useAuthStore();
    await auth.hydrate();

    expect(auth.isAdmin).toBe(true);
    expect(auth.isSystemAdmin).toBe(false);
  });

  it('普通用户两者都不是', async () => {
    mocks.getMe.mockResolvedValue(me());
    const auth = useAuthStore();
    await auth.hydrate();

    expect(auth.isAdmin).toBe(false);
    expect(auth.isSystemAdmin).toBe(false);
  });
});
