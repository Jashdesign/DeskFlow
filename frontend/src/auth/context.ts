import { createContext, useContext } from 'react';

import type { CurrentUser } from '@/api/types';

export interface AuthState {
  /** "restoring" while a reloaded tab exchanges its refresh token. */
  status: 'restoring' | 'signed-in' | 'signed-out';
  user: CurrentUser | null;
  /** True when the server ended the session, so sign-in pages can say so. */
  sessionExpired: boolean;
}

export interface AuthContextValue extends AuthState {
  signIn: (email: string, password: string) => Promise<CurrentUser>;
  signOut: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error('useAuth must be used inside <AuthProvider>.');
  return auth;
}
