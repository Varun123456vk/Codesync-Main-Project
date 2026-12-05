/**
 * Authenticated client for the CodeSync Local Agent (`http://127.0.0.1:47821`).
 * Never makes unauthenticated execution requests: requires pairing code exchange
 * for a short-lived Bearer session token stored only in sessionStorage.
 */

const AGENT_BASE_URL = 'http://127.0.0.1:47821';
const AGENT_TOKEN_KEY = 'codesync_local_agent_token';

export interface LocalRuntimeInfo {
  id: string;
  display_name: string;
  installed: boolean;
  version?: string | null;
  status_label: string;
  executable_path?: string | null;
}

export interface LocalAgentPairResult {
  paired: boolean;
  token: string;
  expires_at: number;
  workspace_root: string;
  runtimes: LocalRuntimeInfo[];
}

export interface LocalExecuteResult {
  run_id: string;
  command: string;
  exit_code: number;
  stdout: string;
  stderr: string;
  timed_out: boolean;
  duration_ms: number;
  execution_mode: 'local';
}

export function getLocalAgentToken(): string | null {
  try {
    return sessionStorage.getItem(AGENT_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function clearLocalAgentToken(): void {
  try {
    sessionStorage.removeItem(AGENT_TOKEN_KEY);
  } catch {
    // ignore
  }
}

async function agentRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getLocalAgentToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  const resp = await fetch(`${AGENT_BASE_URL}${path}`, {
    ...init,
    headers,
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    if (resp.status === 401) {
      clearLocalAgentToken();
    }
    throw new Error(data.detail || `Local Agent request failed (${resp.status}).`);
  }
  return data as T;
}

export const localAgentApi = {
  health: async (): Promise<{ status: string; agent: string; auth_required: boolean }> => {
    const resp = await fetch(`${AGENT_BASE_URL}/health`);
    if (!resp.ok) throw new Error('Local Agent unreachable');
    return resp.json();
  },

  pair: async (pairingCode: string): Promise<LocalAgentPairResult> => {
    const resp = await fetch(`${AGENT_BASE_URL}/pair`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pairing_code: pairingCode.trim() }),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || 'Pairing failed. Check the one-time pairing code.');
    }
    try {
      sessionStorage.setItem(AGENT_TOKEN_KEY, data.token);
    } catch {
      // ignore
    }
    return data as LocalAgentPairResult;
  },

  runtimes: async (): Promise<{ workspace_root: string; platform: string; runtimes: LocalRuntimeInfo[] }> =>
    agentRequest('/runtimes'),

  syncFiles: async (files: { path: string; content: string }[]): Promise<{ synced_files: number; workspace_root: string }> =>
    agentRequest('/files/sync', {
      method: 'POST',
      body: JSON.stringify({ files }),
    }),

  execute: async (command: string, timeoutSeconds = 20, runId?: string): Promise<LocalExecuteResult> =>
    agentRequest('/execute', {
      method: 'POST',
      body: JSON.stringify({ command, timeout_seconds: timeoutSeconds, run_id: runId }),
    }),

  stop: async (runId: string): Promise<{ stopped: boolean }> =>
    agentRequest('/stop', {
      method: 'POST',
      body: JSON.stringify({ run_id: runId }),
    }),
};
