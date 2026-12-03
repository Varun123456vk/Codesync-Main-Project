import axios, { type AxiosRequestConfig } from 'axios';
import { isSupabaseConfigured, supabase } from '../lib/supabase';

export const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api';

export const WS_BASE_URL =
  import.meta.env.VITE_WS_URL || 'ws://127.0.0.1:8000';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 15000,
});

export async function getAccessToken(): Promise<string | null> {
  if (!isSupabaseConfigured) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

apiClient.interceptors.request.use(async (config) => {
  const token = await getAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

interface RetryableConfig extends AxiosRequestConfig {
  _retried?: boolean;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error?.config as RetryableConfig | undefined;
    if (
      error?.response?.status === 401 &&
      original &&
      !original._retried &&
      isSupabaseConfigured
    ) {
      original._retried = true;
      try {
        const { data, error: refreshErr } =
          await supabase.auth.refreshSession();
        const refreshedToken = data?.session?.access_token;
        if (!refreshErr && refreshedToken) {
          original.headers = {
            ...(original.headers || {}),
            Authorization: `Bearer ${refreshedToken}`,
          };
          return apiClient.request(original);
        }
      } catch {
        // fall through and reject with original 401
      }
    }
    return Promise.reject(error);
  }
);
