import axios from 'axios';
import type {
  CodeChangeCheck,
  DebugSession,
  FileDiff,
  Invitation,
  MemberRole,
  Project,
  ProjectFile,
  ProjectMember,
  RevisionEvent,
  RunCodeResult,
  TeamMemberAggregate,
  User,
} from '../types';

export const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api';

export const WS_BASE_URL =
  import.meta.env.VITE_WS_URL || 'ws://127.0.0.1:8000';

const TOKEN_KEY = 'codesync_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string, persist = true): void {
  localStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(TOKEN_KEY);
  if (persist) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    sessionStorage.setItem(TOKEN_KEY, token);
  }
}

export function clearStoredToken(): void {
  localStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(TOKEN_KEY);
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const authApi = {
  login: async (username_or_email: string, password: string) => {
    const res = await api.post<{
      access_token: string;
      token_type: string;
      user_id: string;
      username: string;
      name: string;
      email: string;
    }>('/auth/login', { username_or_email, password });
    return res.data;
  },
  register: async (name: string, email: string, password: string) => {
    const res = await api.post<User>('/auth/register', { name, email, password });
    return res.data;
  },
  me: async () => {
    const res = await api.get<User>('/auth/me');
    return res.data;
  },
  logout: async () => {
    await api.post('/auth/logout');
  },
};

export const projectsApi = {
  list: async () => (await api.get<Project[]>('/projects')).data,
  get: async (projectId: string) =>
    (await api.get<Project>(`/projects/${projectId}`)).data,
  create: async (payload: {
    name: string;
    description?: string;
    icon: string;
    visibility: 'private' | 'shared';
    programming_language: string;
    template: string;
    invite_emails: string[];
  }) => (await api.post<Project>('/projects', payload)).data,
  update: async (projectId: string, payload: Partial<Project>) =>
    (await api.patch<Project>(`/projects/${projectId}`, payload)).data,
  remove: async (projectId: string) => {
    await api.delete(`/projects/${projectId}`);
  },
  listMembers: async (projectId: string) =>
    (await api.get<ProjectMember[]>(`/projects/${projectId}/members`)).data,
  invite: async (projectId: string, email: string, role: MemberRole) =>
    (
      await api.post<Invitation>(`/projects/${projectId}/invitations`, {
        email,
        role,
        project_id: projectId,
      })
    ).data,
  updateMemberRole: async (
    projectId: string,
    memberId: string,
    role: MemberRole
  ) =>
    (
      await api.patch<ProjectMember>(
        `/projects/${projectId}/members/${memberId}`,
        { role }
      )
    ).data,
  removeMember: async (projectId: string, memberId: string) => {
    await api.delete(`/projects/${projectId}/members/${memberId}`);
  },
};

export const filesApi = {
  list: async (projectId: string) =>
    (await api.get<ProjectFile[]>(`/projects/${projectId}/files`)).data,
  create: async (projectId: string, path: string, content = '') =>
    (
      await api.post<ProjectFile>(`/projects/${projectId}/files`, {
        path,
        content,
      })
    ).data,
  update: async (
    projectId: string,
    fileId: string,
    content: string,
    changeSummary?: string
  ) =>
    (
      await api.patch<ProjectFile>(`/projects/${projectId}/files/${fileId}`, {
        content,
        change_summary: changeSummary,
      })
    ).data,
  remove: async (projectId: string, fileId: string) => {
    await api.delete(`/projects/${projectId}/files/${fileId}`);
  },
  revisions: async (projectId: string) =>
    (await api.get<RevisionEvent[]>(`/projects/${projectId}/revisions`)).data,
  diff: async (
    projectId: string,
    fileId: string,
    fromRevision?: number,
    toRevision?: number
  ) =>
    (
      await api.get<FileDiff>(`/projects/${projectId}/files/${fileId}/diff`, {
        params: { from_revision: fromRevision, to_revision: toRevision },
      })
    ).data,
  changes: async (projectId: string, sinceRevision?: number) =>
    (
      await api.get<FileDiff[]>(`/projects/${projectId}/changes`, {
        params: { since_revision: sinceRevision },
      })
    ).data,
};

export const teamApi = {
  workspace: async () =>
    (
      await api.get<{
        members: TeamMemberAggregate[];
        shared_projects_count: number;
        total_projects_count: number;
      }>('/workspace/team')
    ).data,
  invitations: async () => (await api.get<Invitation[]>('/invitations')).data,
  createInvitation: async (
    email: string,
    role: MemberRole,
    project_id?: string | null
  ) =>
    (await api.post<Invitation>('/invitations', { email, role, project_id }))
      .data,
  resendInvitation: async (id: string) =>
    (await api.post<Invitation>(`/invitations/${id}/resend`)).data,
  cancelInvitation: async (id: string) =>
    (await api.post<Invitation>(`/invitations/${id}/cancel`)).data,
};

export const debugApi = {
  run: async (projectId: string, fileId: string) =>
    (
      await api.post<RunCodeResult>(`/projects/${projectId}/run`, {
        file_id: fileId,
      })
    ).data,
  listSessions: async (projectId: string) =>
    (await api.get<DebugSession[]>(`/projects/${projectId}/debug-sessions`))
      .data,
  start: async (projectId: string, fileId: string, breakpoints: number[] = []) =>
    (
      await api.post<DebugSession>(`/projects/${projectId}/debug-sessions`, {
        file_id: fileId,
        breakpoints,
      })
    ).data,
  get: async (sessionId: string) =>
    (await api.get<DebugSession>(`/debug-sessions/${sessionId}`)).data,
  continue: async (sessionId: string) =>
    (await api.post<DebugSession>(`/debug-sessions/${sessionId}/continue`))
      .data,
  pause: async (sessionId: string) =>
    (await api.post<DebugSession>(`/debug-sessions/${sessionId}/pause`)).data,
  stop: async (sessionId: string) =>
    (await api.post<DebugSession>(`/debug-sessions/${sessionId}/stop`)).data,
  restart: async (sessionId: string) =>
    (await api.post<DebugSession>(`/debug-sessions/${sessionId}/restart`))
      .data,
  stepOver: async (sessionId: string) =>
    (await api.post<DebugSession>(`/debug-sessions/${sessionId}/step-over`))
      .data,
  stepInto: async (sessionId: string) =>
    (await api.post<DebugSession>(`/debug-sessions/${sessionId}/step-into`))
      .data,
  stepOut: async (sessionId: string) =>
    (await api.post<DebugSession>(`/debug-sessions/${sessionId}/step-out`))
      .data,
  evaluate: async (sessionId: string, expression: string) =>
    (
      await api.post<DebugSession>(`/debug-sessions/${sessionId}/evaluate`, {
        expression,
      })
    ).data,
  updateBreakpoints: async (sessionId: string, breakpoints: number[]) =>
    (
      await api.post<DebugSession>(
        `/debug-sessions/${sessionId}/breakpoints`,
        { breakpoints }
      )
    ).data,
  revisionStatus: async (sessionId: string) =>
    (
      await api.get<CodeChangeCheck>(
        `/debug-sessions/${sessionId}/revision-status`
      )
    ).data,
};
