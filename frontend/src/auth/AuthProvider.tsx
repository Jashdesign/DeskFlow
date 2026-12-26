import { useQueryClient } from '@tanstack/react-query';
import { type ReactNode, useCallback, useEffect, useMemo, useState } from 'react';

import { getCurrentUser, login, revokeRefreshToken } from '@/api/auth';
import { refreshAccessToken } from '@/api/client';
import { clearTokens, getAccessToken, getRefreshToken, onSessionExpired, startSession } from '@/api/tokens';
import type { CurrentUser } from '@/api/types';
import { clearWorkspace } from '@/staff/workspace';

import { AuthContext, type AuthState } from './context';

const SIGNED_OUT: AuthState = { status: 'signed-out', user: null, sessionExpired: false };

async function restoreSession(): Promise<CurrentUser | null> {
  if (!getAccessToken() && !(await refreshAccessToken())) return null;
  try {
    return await getCurrentUser();
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<AuthState>(() =>
    getAccessToken() || getRefreshToken() ? { status: 'restoring', user: null, sessionExpired: false } : SIGNED_OUT,
  );

  useEffect(() => {
    if (state.status !== 'restoring') return;
    let active = true;
    void restoreSession().then((user) => {
      if (!active) return;
      setState((current) =>
        user
          ? { status: 'signed-in', user, sessionExpired: false }
          : { ...SIGNED_OUT, sessionExpired: current.sessionExpired },
      );
    });
    return () => {
      active = false;
    };
  }, [state.status]);

  useEffect(
    () =>
      onSessionExpired(() => {
        queryClient.clear();
        setState({ ...SIGNED_OUT, sessionExpired: true });
      }),
    [queryClient],
  );

  // The cache needs no clearing here: signing out and an expired session
  // already empty it, so no other account's data can be left in it. Keeping
  // public data (such as the portal's organization) keeps the page mounted.
  const signIn = useCallback(async (email: string, password: string) => {
    startSession(await login(email, password));
    try {
      const user = await getCurrentUser();
      setState({ status: 'signed-in', user, sessionExpired: false });
      return user;
    } catch (error) {
      clearTokens();
      throw error;
    }
  }, []);

  const signOut = useCallback(async () => {
    try {
      await revokeRefreshToken();
    } catch {
      // The local session ends regardless; an unrevoked token still expires within a day.
    }
    clearTokens();
    clearWorkspace();
    queryClient.clear();
    setState(SIGNED_OUT);
  }, [queryClient]);

  const value = useMemo(() => ({ ...state, signIn, signOut }), [state, signIn, signOut]);
  return <AuthContext value={value}>{children}</AuthContext>;
}
