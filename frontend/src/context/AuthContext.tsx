import React, { createContext, useContext, useEffect, useState } from 'react';
import type { Session, User as SupabaseUser } from '@supabase/supabase-js';
import { authService } from '../services/authService';
import { authApi } from '../services/api';
import { isSupabaseConfigured } from '../lib/supabase';
import type { User as AppUser } from '../types';

interface AuthContextValue {
  user: AppUser | null;
  supabaseUser: SupabaseUser | null;
  session: Session | null;
  accessToken: string | null;
  loading: boolean;
  isAuthenticated: boolean;
  passwordRecoveryMode: boolean;
  clearPasswordRecovery: () => void;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (
    fullName: string,
    email: string,
    password: string
  ) => Promise<{ needsEmailConfirmation: boolean }>;
  signInWithGoogle: () => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function buildFallbackProfile(sbUser: SupabaseUser): AppUser {
  const fullName =
    (sbUser.user_metadata?.full_name as string | undefined) ||
    (sbUser.user_metadata?.name as string | undefined) ||
    sbUser.email?.split('@')[0] ||
    'Developer';
  return {
    id: sbUser.id,
    name: fullName,
    email: sbUser.email || '',
    username: sbUser.email?.split('@')[0] || 'developer',
    status: 'Online',
    created_at: sbUser.created_at,
  };
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [session, setSession] = useState<Session | null>(null);
  const [supabaseUser, setSupabaseUser] = useState<SupabaseUser | null>(null);
  const [user, setUser] = useState<AppUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [passwordRecoveryMode, setPasswordRecoveryMode] = useState(false);

  const syncBackendProfile = async (activeSession: Session | null) => {
    if (!activeSession?.user) {
      setUser(null);
      return;
    }
    try {
      const profile = await authApi.me();
      setUser(profile);
    } catch {
      setUser(buildFallbackProfile(activeSession.user));
    }
  };

  const refreshUser = async () => {
    if (!isSupabaseConfigured) {
      setSession(null);
      setSupabaseUser(null);
      setUser(null);
      setLoading(false);
      return;
    }
    const currentSession = await authService.getCurrentSession();
    setSession(currentSession);
    setSupabaseUser(currentSession?.user ?? null);
    await syncBackendProfile(currentSession);
    setLoading(false);
  };

  useEffect(() => {
    if (!isSupabaseConfigured) {
      setLoading(false);
      return;
    }

    refreshUser();

    const unsubscribe = authService.listenToAuthChanges(
      async (event, nextSession) => {
        setSession(nextSession);
        setSupabaseUser(nextSession?.user ?? null);

        if (event === 'PASSWORD_RECOVERY') {
          setPasswordRecoveryMode(true);
        } else if (event === 'SIGNED_OUT') {
          setPasswordRecoveryMode(false);
          setUser(null);
          setLoading(false);
          return;
        }

        if (
          event === 'INITIAL_SESSION' ||
          event === 'SIGNED_IN' ||
          event === 'TOKEN_REFRESHED' ||
          event === 'USER_UPDATED'
        ) {
          await syncBackendProfile(nextSession);
          setLoading(false);
        }
      }
    );

    return () => {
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
        loading,
        isAuthenticated: Boolean(session?.access_token && user),
        passwordRecoveryMode,
        clearPasswordRecovery: () => setPasswordRecoveryMode(false),
        signIn,
        signUp,
        signInWithGoogle,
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
