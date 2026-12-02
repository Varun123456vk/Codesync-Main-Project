import React, { createContext, useContext, useEffect, useState } from 'react';
import {
  authApi,
  clearStoredToken,
  getStoredToken,
  setStoredToken,
} from '../services/api';
import type { User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (
    usernameOrEmail: string,
    password: string,
    persist?: boolean
  ) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const refreshUser = async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await authApi.me();
      setUser(me);
    } catch {
      clearStoredToken();
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  const login = async (
    usernameOrEmail: string,
    password: string,
    persist = true
  ) => {
    const data = await authApi.login(usernameOrEmail, password);
    setStoredToken(data.access_token, persist);
    const me = await authApi.me();
    setUser(me);
  };

  const register = async (name: string, email: string, password: string) => {
    await authApi.register(name, email, password);
    const data = await authApi.login(email, password);
    setStoredToken(data.access_token, true);
    const me = await authApi.me();
    setUser(me);
  };

  const logout = async () => {
    try {
      await authApi.logout();
    } catch {
      // ignore if token already expired
    } finally {
      clearStoredToken();
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{ user, loading, login, register, logout, refreshUser }}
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
