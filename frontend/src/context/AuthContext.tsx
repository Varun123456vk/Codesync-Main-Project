import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import type { Session, User as SupabaseUser } from '@supabase/supabase-js';
import { authService } from '../services/authService';
import { authApi, githubApi } from '../services/api';
import { isSupabaseConfigured } from '../lib/supabase';
import type { User as AppUser } from '../types';

interface AuthContextValue {
  user: AppUser | null;
  supabaseUser: SupabaseUser | null;
  session: Session | null;
  accessToken: string | null;
  /** Transient in-memory GitHub OAuth provider token; never persisted in localStorage. */
  githubProviderToken: string | null;
  clearGitHubProviderToken: () => void;
  loading: boolean;
  isAuthenticated: boolean;
  authError: string | null;
  passwordRecoveryMode: boolean;
  clearPasswordRecovery: () => void;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (
    fullName: string,
    email: string,
    password: string
  ) => Promise<{ needsEmailConfirmation: boolean }>;
  signInWithGoogle: () => Promise<void>;
  signInWithGitHub: (includePrivateRepos?: boolean) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<Session | null>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

function buildFallbackProfile(sbUser: SupabaseUser): AppUser {
  const fullName =
    (sbUser.user_metadata?.full_name as string | undefined) ||
    (sbUser.user_metadata?.user_name as string | undefined) ||
    (sbUser.user_metadata?.name as string | undefined) ||
    sbUser.email?.split('@')[0] ||
    'Developer';
  return {
    id: sbUser.id,
    supabase_user_id: sbUser.id,
    name: fullName,
    email: sbUser.email || '',
    username:
      (sbUser.user_metadata?.user_name as string | undefined) ||
      sbUser.email?.split('@')[0] ||
      'developer',
    status: 'Online',
    created_at: sbUser.created_at,
  };
}

function isGitHubSession(activeSession: Session | null): boolean {
  if (!activeSession?.user) return false;
  const provider = activeSession.user.app_metadata?.provider;
  if (provider === 'github') return true;
  const providers = activeSession.user.app_metadata?.providers as string[] | undefined;
  return Array.isArray(providers) && providers.includes('github');
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [session, setSession] = useState<Session | null>(null);
  const [supabaseUser, setSupabaseUser] = useState<SupabaseUser | null>(null);
  const [user, setUser] = useState<AppUser | null>(null);
  const [githubProviderToken, setGithubProviderToken] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [passwordRecoveryMode, setPasswordRecoveryMode] = useState(false);
  const syncedProviderTokensRef = useRef<Set<string>>(new Set());

  const captureAndSyncGitHub = async (activeSession: Session | null) => {
    const providerToken = activeSession?.provider_token;
    if (!providerToken || !isGitHubSession(activeSession)) return;
    setGithubProviderToken(providerToken);
    if (syncedProviderTokensRef.current.has(providerToken)) return;
    syncedProviderTokensRef.current.add(providerToken);
    try {
      await githubApi.sync(providerToken);
    } catch {
      // Errors are surfaced cleanly when Dashboard checks status/repositories
    }
  };

  const syncBackendProfile = async (activeSession: Session | null) => {
    if (!activeSession?.user) {
      setUser(null);
      setAuthError(null);
      return;
    }
    try {
      const profile = await authApi.me();
      setUser(profile);
      setAuthError(null);
    } catch (err: any) {
      const statusCode = err?.response?.status;
      if (statusCode === 409) {
        setAuthError(
          err?.response?.data?.detail ||
            'An account with this email already exists under another sign-in provider.'
        );
        setUser(null);
        await authService.signOut().catch(() => null);
        return;
      }
      setUser(buildFallbackProfile(activeSession.user));
    }
    await captureAndSyncGitHub(activeSession);
  };

  const refreshUser = async (): Promise<Session | null> => {
    if (!isSupabaseConfigured) {
      setSession(null);
      setSupabaseUser(null);
      setUser(null);
      setGithubProviderToken(null);
      setLoading(false);
      return null;
    }
    const currentSession = await authService.getCurrentSession();
    setSession(currentSession);
    setSupabaseUser(currentSession?.user ?? null);
    await syncBackendProfile(currentSession);
    setLoading(false);
    return currentSession;
  };

  useEffect(() => {
    if (!isSupabaseConfigured) {
      setLoading(false);
      return;
    }

    let initialHandled = false;
    const unsubscribe = authService.listenToAuthChanges(
      async (event, nextSession) => {
        setSession(nextSession);
        setSupabaseUser(nextSession?.user ?? null);

        if (event === 'PASSWORD_RECOVERY') {
          setPasswordRecoveryMode(true);
        } else if (event === 'SIGNED_OUT') {
          setPasswordRecoveryMode(false);
          setUser(null);
          setGithubProviderToken(null);
          setLoading(false);
          return;
        }

        if (
          event === 'INITIAL_SESSION' ||
          event === 'SIGNED_IN' ||
          event === 'TOKEN_REFRESHED' ||
          event === 'USER_UPDATED'
        ) {
          initialHandled = true;
          await syncBackendProfile(nextSession);
          setLoading(false);
        }
      }
    );

    const fallbackTimer = setTimeout(() => {
      if (!initialHandled) {
        refreshUser();
      }
    }, 300);

    return () => {
      clearTimeout(fallbackTimer);
      unsubscribe();
    };
  }, []);

  const signIn = async (email: string, password: string) => {
    const data = await authService.signIn(email, password);
    setSession(data.session);
    setSupabaseUser(data.user);
    await syncBackendProfile(data.session);
  };

  const signUp = async (fullName: string, email: string, password: string) => {
    const data = await authService.signUp(fullName, email, password);
    if (data.session) {
      setSession(data.session);
      setSupabaseUser(data.user);
      await syncBackendProfile(data.session);
      return { needsEmailConfirmation: false };
    }
    return { needsEmailConfirmation: true };
  };

  const signInWithGoogle = async () => {
    await authService.signInWithGoogle();
  };

  const signInWithGitHub = async (includePrivateRepos = false) => {
    await authService.signInWithGitHub(includePrivateRepos);
  };

  const logout = async () => {
    try {
      if (session?.access_token) {
        await authApi.logout();
      }
    } catch {
      // ignore if token already expired
    }
    try {
      await authService.signOut();
    } finally {
      setSession(null);
      setSupabaseUser(null);
      setUser(null);
      setGithubProviderToken(null);
      syncedProviderTokensRef.current.clear();
      localStorage.removeItem('codesync-supabase-auth');
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        supabaseUser,
        session,
        accessToken: session?.access_token ?? null,
        githubProviderToken,
        clearGitHubProviderToken: () => setGithubProviderToken(null),
        loading,
        isAuthenticated: Boolean(session?.access_token && user),
        authError,
        passwordRecoveryMode,
        clearPasswordRecovery: () => setPasswordRecoveryMode(false),
        signIn,
        signUp,
        signInWithGoogle,
        signInWithGitHub,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
