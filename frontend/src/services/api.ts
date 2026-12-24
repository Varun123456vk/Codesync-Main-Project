import { apiClient, getAccessToken, WS_BASE_URL } from './apiClient';
import type {
  ActivityEventItem,
  CodeChangeCheck,
  DebugSession,
  DiagnosticItem,
  EmailInboxListResponse,
  EmailIntegrationAccount,
  EmailIntegrationsListResponse,
  EmailMessageDetail,
  EmailOAuthStartResponse,
  EmailProfileResponse,
  EmailProviderName,
  EmailSendRequest,
  EmailSendResponse,
  FileDiff,
  GitCommitResponse,
  GitDiffResponse,
  GitHubBranch,
  GitHubConnectionStatus,
  GitHubImportProgressResponse,
  GitHubImportResponse,
  GitHubOAuthAuthorizeResponse,
  GitHubRepository,
  GitHubSyncResponse,
  GitPullResponse,
  GitPushResponse,
  GitStatusResponse,
  Invitation,
  InvitationPreview,
  MemberRole,
  Project,
  ProjectFile,
  ProjectMember,
  ProjectRun,
  RevisionEvent,
  RunCodeResult,
  SmtpStatusResponse,
  SmtpTestResponse,
  TeamMemberAggregate,
  TerminalExecResponse,
  User,
  UserPreferences,
  WorkspaceNotification,
} from '../types';

export { WS_BASE_URL, getAccessToken };

export const authApi = {
  me: async () => (await apiClient.get<User>('/auth/me')).data,
  updateProfile: async (payload: {
    full_name?: string;
    avatar_url?: string;
    preferences?: UserPreferences;
  }) => (await apiClient.patch<User>('/auth/me', payload)).data,
  ping: async () => (await apiClient.post<{ status: string; last_active: string }>('/auth/ping')).data,
  logout: async () => {
    await apiClient.post('/auth/logout');
  },
};

export const projectsApi = {
  list: async () => (await apiClient.get<Project[]>('/projects')).data,
  get: async (projectId: string) =>
    (await apiClient.get<Project>(`/projects/${projectId}`)).data,
  create: async (payload: {
    name: string;
    description?: string;
    icon: string;
    visibility: 'private' | 'shared';
    programming_language: string;
    template: string;
    invite_emails: string[];
  }) => (await apiClient.post<Project>('/projects', payload)).data,
  update: async (projectId: string, payload: Partial<Project>) =>
    (await apiClient.patch<Project>(`/projects/${projectId}`, payload)).data,
  remove: async (projectId: string) => {
    await apiClient.delete(`/projects/${projectId}`);
  },
  recordOpen: async (projectId: string) =>
    (
      await apiClient.post<{ project_id: string; last_accessed_at: string }>(
        `/projects/${projectId}/open`
      )
    ).data,
  listMembers: async (projectId: string) =>
    (await apiClient.get<ProjectMember[]>(`/projects/${projectId}/members`)).data,
  listInvitations: async (projectId: string) =>
    (await apiClient.get<Invitation[]>(`/projects/${projectId}/invitations`)).data,
  invite: async (projectId: string, email: string, role: MemberRole) =>
    (
      await apiClient.post<Invitation>(`/projects/${projectId}/invitations`, {
        email,
        role,
        project_id: projectId,
      })
    ).data,
  resendInvitation: async (projectId: string, invitationId: string) =>
    (
      await apiClient.post<Invitation>(
        `/projects/${projectId}/invitations/${invitationId}/resend`
      )
    ).data,
  revokeInvitation: async (projectId: string, invitationId: string) =>
    (
      await apiClient.delete<Invitation>(
        `/projects/${projectId}/invitations/${invitationId}`
      )
    ).data,
  transferOwnership: async (projectId: string, newOwnerUserId: string) =>
    (
      await apiClient.post<Project>(`/projects/${projectId}/transfer-ownership`, {
        new_owner_user_id: newOwnerUserId,
      })
    ).data,
  updateMemberRole: async (
    projectId: string,
    memberId: string,
    role: MemberRole
  ) =>
    (
      await apiClient.patch<ProjectMember>(
        `/projects/${projectId}/members/${memberId}`,
        { role }
      )
    ).data,
  removeMember: async (projectId: string, memberId: string) => {
    await apiClient.delete(`/projects/${projectId}/members/${memberId}`);
  },
};

export const filesApi = {
  list: async (projectId: string) =>
    (await apiClient.get<ProjectFile[]>(`/projects/${projectId}/files`)).data,
  create: async (projectId: string, path: string, content = '') =>
    (
      await apiClient.post<ProjectFile>(`/projects/${projectId}/files`, {
        path,
        content,
      })
    ).data,
  createFolder: async (projectId: string, path: string) =>
    (
      await apiClient.post<ProjectFile>(`/projects/${projectId}/folders`, {
        path,
      })
    ).data,
  fetchRawBlob: async (projectId: string, fileId: string) =>
    (
      await apiClient.get<Blob>(`/projects/${projectId}/files/${fileId}/raw`, {
        responseType: 'blob',
      })
    ).data,
  diagnostics: async (
    projectId: string,
    payload: { file_id?: string; file_path?: string; content?: string }
  ) =>
    (
      await apiClient.post<{ diagnostics: DiagnosticItem[] }>(
        `/projects/${projectId}/diagnostics`,
        payload
      )
    ).data,
  update: async (
    projectId: string,
    fileId: string,
    content: string,
    changeSummary?: string,
    lastKnownRevision?: number
  ) =>
    (
      await apiClient.patch<ProjectFile>(
        `/projects/${projectId}/files/${fileId}`,
        {
          content,
          change_summary: changeSummary,
          last_known_revision: lastKnownRevision,
        }
      )
    ).data,
  rename: async (projectId: string, fileId: string, newPath: string) =>
    (
      await apiClient.patch<ProjectFile>(
        `/projects/${projectId}/files/${fileId}`,
        {
          new_path: newPath,
        }
      )
    ).data,
  remove: async (projectId: string, fileId: string) => {
    await apiClient.delete(`/projects/${projectId}/files/${fileId}`);
  },
  upload: async (projectId: string, file: File, folder?: string) => {
    const form = new FormData();
    form.append('file', file);
    if (folder && folder.trim()) {
      form.append('folder', folder.trim());
    }
    return (
      await apiClient.post<ProjectFile>(`/projects/${projectId}/files/upload`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    ).data;
  },
  revisions: async (projectId: string) =>
    (await apiClient.get<RevisionEvent[]>(`/projects/${projectId}/revisions`))
      .data,
  diff: async (
    projectId: string,
    fileId: string,
    fromRevision?: number,
    toRevision?: number
  ) =>
    (
      await apiClient.get<FileDiff>(
        `/projects/${projectId}/files/${fileId}/diff`,
        {
          params: { from_revision: fromRevision, to_revision: toRevision },
        }
      )
    ).data,
  changes: async (projectId: string, sinceRevision?: number) =>
    (
      await apiClient.get<FileDiff[]>(`/projects/${projectId}/changes`, {
        params: { since_revision: sinceRevision },
      })
    ).data,
};

export const teamApi = {
  workspace: async () =>
    (
      await apiClient.get<{
        members: TeamMemberAggregate[];
        shared_projects_count: number;
        total_projects_count: number;
      }>('/workspace/team')
    ).data,
  invitations: async () => (await apiClient.get<Invitation[]>('/invitations')).data,
  myInvitations: async () => (await apiClient.get<Invitation[]>('/invitations/me')).data,
  previewInvitation: async (params: { token?: string; invitation_id?: string }) =>
    (
      await apiClient.get<InvitationPreview>('/invitations/preview', {
        params,
      })
    ).data,
  createInvitation: async (
    email: string,
    role: MemberRole,
    project_id?: string | null,
    assigned_project_ids?: string[]
  ) =>
    (
      await apiClient.post<Invitation>('/invitations', {
        email,
        role,
        project_id: project_id || undefined,
        assigned_project_ids: assigned_project_ids || [],
      })
    ).data,
  acceptInvitation: async (invitationId: string, token?: string | null) =>
    (
      await apiClient.post<Invitation>(`/invitations/${invitationId}/accept`, {
        token: token || undefined,
      })
    ).data,
  declineInvitation: async (invitationId: string) =>
    (await apiClient.post<Invitation>(`/invitations/${invitationId}/decline`)).data,
  rejectInvitation: async (invitationId: string) =>
    (await apiClient.post<Invitation>(`/invitations/${invitationId}/reject`)).data,
  resendInvitation: async (id: string) =>
    (await apiClient.post<Invitation>(`/invitations/${id}/resend`)).data,
  cancelInvitation: async (id: string) =>
    (await apiClient.post<Invitation>(`/invitations/${id}/cancel`)).data,
  activity: async (params?: { project_id?: string; limit?: number }) =>
    (await apiClient.get<ActivityEventItem[]>('/workspace/activity', { params })).data,
};

export const notificationsApi = {
  list: async (limit = 40) =>
    (await apiClient.get<WorkspaceNotification[]>('/notifications', { params: { limit } })).data,
  markRead: async (notificationId: string) =>
    (await apiClient.post<WorkspaceNotification>(`/notifications/${notificationId}/read`)).data,
  markAllRead: async () =>
    (await apiClient.post<{ status: string }>('/notifications/read-all')).data,
};

export const debugApi = {
  run: async (projectId: string, fileId: string) =>
    (
      await apiClient.post<RunCodeResult>(`/projects/${projectId}/run`, {
        file_id: fileId,
      })
    ).data,
  listSessions: async (projectId: string) =>
    (await apiClient.get<DebugSession[]>(`/projects/${projectId}/debug-sessions`))
      .data,
  start: async (projectId: string, fileId: string, breakpoints: number[] = []) =>
    (
      await apiClient.post<DebugSession>(
        `/projects/${projectId}/debug-sessions`,
        {
          file_id: fileId,
          breakpoints,
        }
      )
    ).data,
  get: async (sessionId: string) =>
    (await apiClient.get<DebugSession>(`/debug-sessions/${sessionId}`)).data,
  continue: async (sessionId: string) =>
    (await apiClient.post<DebugSession>(`/debug-sessions/${sessionId}/continue`))
      .data,
  pause: async (sessionId: string) =>
    (await apiClient.post<DebugSession>(`/debug-sessions/${sessionId}/pause`))
      .data,
  stop: async (sessionId: string) =>
    (await apiClient.post<DebugSession>(`/debug-sessions/${sessionId}/stop`))
      .data,
  restart: async (sessionId: string) =>
    (await apiClient.post<DebugSession>(`/debug-sessions/${sessionId}/restart`))
      .data,
  stepOver: async (sessionId: string) =>
    (await apiClient.post<DebugSession>(`/debug-sessions/${sessionId}/step-over`))
      .data,
  stepInto: async (sessionId: string) =>
    (await apiClient.post<DebugSession>(`/debug-sessions/${sessionId}/step-into`))
      .data,
  stepOut: async (sessionId: string) =>
    (await apiClient.post<DebugSession>(`/debug-sessions/${sessionId}/step-out`))
      .data,
  evaluate: async (sessionId: string, expression: string) =>
    (
      await apiClient.post<DebugSession>(
        `/debug-sessions/${sessionId}/evaluate`,
        { expression }
      )
    ).data,
  updateBreakpoints: async (sessionId: string, breakpoints: number[]) =>
    (
      await apiClient.post<DebugSession>(
        `/debug-sessions/${sessionId}/breakpoints`,
        { breakpoints }
      )
    ).data,
  revisionStatus: async (sessionId: string) =>
    (
      await apiClient.get<CodeChangeCheck>(
        `/debug-sessions/${sessionId}/revision-status`
      )
    ).data,
};

export const runsApi = {
  runtimeStatus: async () =>
    (
      await apiClient.get<import('../types').RuntimeStatusResponse>('/runs/runtime-status')
    ).data,
  buildInfo: async (projectId: string) =>
    (
      await apiClient.get<import('../types').ProjectBuildInfo>(`/projects/${projectId}/build-info`)
    ).data,
  execute: async (
    projectId: string,
    entryFile: string,
    timeoutSeconds = 10,
    runId?: string
  ) =>
    (
      await apiClient.post<import('../types').MultiLangExecuteResult>(
        `/projects/${projectId}/execute`,
        {
          entry_file: entryFile,
          timeout_seconds: timeoutSeconds,
          run_id: runId,
        }
      )
    ).data,
  stopExecution: async (projectId: string, runId: string) =>
    (
      await apiClient.post<{ stopped: boolean; run_id: string }>(
        `/projects/${projectId}/execute/${encodeURIComponent(runId)}/stop`
      )
    ).data,
  start: async (
    projectId: string,
    entryFile: string,
    language = 'nodejs',
    timeoutSeconds = 10
  ) =>
    (
      await apiClient.post<ProjectRun>(`/projects/${projectId}/runs`, {
        entry_file: entryFile,
        language,
        timeout_seconds: timeoutSeconds,
      })
    ).data,
  get: async (runId: string) =>
    (await apiClient.get<ProjectRun>(`/runs/${runId}`)).data,
  stop: async (runId: string) =>
    (await apiClient.post<ProjectRun>(`/runs/${runId}/stop`)).data,
  list: async (projectId: string) =>
    (await apiClient.get<ProjectRun[]>(`/projects/${projectId}/runs`)).data,
  execCommand: async (
    projectId: string,
    command: string,
    sessionId?: string,
    timeoutSeconds = 45
  ) =>
    (
      await apiClient.post<TerminalExecResponse>(
        `/projects/${projectId}/terminal/exec`,
        {
          command,
          session_id: sessionId,
          timeout_seconds: timeoutSeconds,
        }
      )
    ).data,
  stopTerminal: async (projectId: string, sessionId?: string) =>
    (
      await apiClient.post<{ session_id: string; stopped: boolean }>(
        `/projects/${projectId}/terminal/stop`,
        null,
        { params: sessionId ? { session_id: sessionId } : undefined }
      )
    ).data,
};

export const githubApi = {
  status: async () =>
    (await apiClient.get<GitHubConnectionStatus>('/integrations/github/status'))
      .data,
  sync: async (providerToken: string) =>
    (
      await apiClient.post<GitHubSyncResponse>('/integrations/github/sync', {
        provider_token: providerToken,
      })
    ).data,
  refresh: async (providerToken: string) =>
    (
      await apiClient.post<GitHubSyncResponse>('/integrations/github/refresh', {
        provider_token: providerToken,
      })
    ).data,
  repositories: async (params?: {
    visibility?: string;
    language?: string;
    relationship?: string;
    q?: string;
    sort?: 'updated' | 'name';
  }) =>
    (
      await apiClient.get<GitHubRepository[]>(
        '/integrations/github/repositories',
        { params }
      )
    ).data,
  importRepository: async (
    repositoryId: string,
    providerToken?: string | null,
    projectName?: string
  ) =>
    (
      await apiClient.post<GitHubImportResponse>(
        `/integrations/github/repositories/${repositoryId}/import`,
        {
          provider_token: providerToken || undefined,
          project_name: projectName || undefined,
        },
        providerToken
          ? { headers: { 'X-GitHub-Token': providerToken } }
          : undefined
      )
    ).data,
  startImportJob: async (
    repositoryId: string,
    providerToken?: string | null,
    projectName?: string
  ) =>
    (
      await apiClient.post<GitHubImportProgressResponse>(
        `/integrations/github/repositories/${repositoryId}/import/start`,
        {
          provider_token: providerToken || undefined,
          project_name: projectName || undefined,
        },
        providerToken
          ? { headers: { 'X-GitHub-Token': providerToken } }
          : undefined
      )
    ).data,
  getImportProgress: async (jobId: string) =>
    (
      await apiClient.get<GitHubImportProgressResponse>(
        `/integrations/github/imports/${jobId}`
      )
    ).data,
  disconnect: async () =>
    (
      await apiClient.delete<GitHubConnectionStatus>(
        '/integrations/github/connection'
      )
    ).data,
  oauthAuthorize: async (includePrivate = false, redirectTo?: string) =>
    (
      await apiClient.get<GitHubOAuthAuthorizeResponse>(
        '/integrations/github/oauth/authorize',
        { params: { include_private: includePrivate, redirect_to: redirectTo } }
      )
    ).data,
  branches: async (owner: string, repo: string) =>
    (
      await apiClient.get<GitHubBranch[]>(
        `/integrations/github/repositories/${owner}/${repo}/branches`
      )
    ).data,
  linkProject: async (
    projectId: string,
    payload: { repository_id: string; branch?: string; import_files?: boolean }
  ) =>
    (
      await apiClient.post<Project>(
        `/integrations/github/projects/${projectId}/link`,
        payload
      )
    ).data,
  unlinkProject: async (projectId: string) =>
    (
      await apiClient.post<Project>(
        `/integrations/github/projects/${projectId}/unlink`
      )
    ).data,
  gitStatus: async (projectId: string) =>
    (
      await apiClient.get<GitStatusResponse>(
        `/integrations/github/projects/${projectId}/git/status`
      )
    ).data,
  gitDiff: async (projectId: string, path: string, staged = false) =>
    (
      await apiClient.get<GitDiffResponse>(
        `/integrations/github/projects/${projectId}/git/diff`,
        { params: { path, staged } }
      )
    ).data,
  gitStage: async (projectId: string, paths: string[]) =>
    (
      await apiClient.post<GitStatusResponse>(
        `/integrations/github/projects/${projectId}/git/stage`,
        { paths }
      )
    ).data,
  gitUnstage: async (projectId: string, paths: string[]) =>
    (
      await apiClient.post<GitStatusResponse>(
        `/integrations/github/projects/${projectId}/git/unstage`,
        { paths }
      )
    ).data,
  gitCommit: async (projectId: string, message: string) =>
    (
      await apiClient.post<GitCommitResponse>(
        `/integrations/github/projects/${projectId}/git/commit`,
        { message }
      )
    ).data,
  gitPush: async (projectId: string) =>
    (
      await apiClient.post<GitPushResponse>(
        `/integrations/github/projects/${projectId}/git/push`
      )
    ).data,
  gitPull: async (projectId: string) =>
    (
      await apiClient.post<GitPullResponse>(
        `/integrations/github/projects/${projectId}/git/pull`
      )
    ).data,
  gitFetch: async (projectId: string) =>
    (
      await apiClient.post<GitStatusResponse>(
        `/integrations/github/projects/${projectId}/git/fetch`
      )
    ).data,
  gitBranches: async (projectId: string) =>
    (
      await apiClient.get<GitHubBranch[]>(
        `/integrations/github/projects/${projectId}/git/branches`
      )
    ).data,
  gitCreateBranch: async (projectId: string, name: string, checkout = true) =>
    (
      await apiClient.post<GitHubBranch[]>(
        `/integrations/github/projects/${projectId}/git/branches`,
        { name, checkout }
      )
    ).data,
  gitCheckout: async (projectId: string, branch: string) =>
    (
      await apiClient.post<GitStatusResponse>(
        `/integrations/github/projects/${projectId}/git/checkout`,
        { branch }
      )
    ).data,
};

export const emailIntegrationsApi = {
  list: async () =>
    (await apiClient.get<EmailIntegrationsListResponse>('/integrations/email'))
      .data,
  startConnect: async (provider: EmailProviderName, redirectAfter?: string) =>
    (
      await apiClient.get<EmailOAuthStartResponse>(
        `/integrations/email/${provider}/connect`,
        {
          params: redirectAfter ? { redirect_after: redirectAfter } : undefined,
        }
      )
    ).data,
  disconnect: async (integrationId: string) =>
    (
      await apiClient.post<EmailIntegrationAccount>(
        `/integrations/email/${integrationId}/disconnect`
      )
    ).data,
  profile: async (integrationId: string) =>
    (
      await apiClient.get<EmailProfileResponse>(
        `/integrations/email/${integrationId}/profile`
      )
    ).data,
  refresh: async (integrationId: string) =>
    (
      await apiClient.post<EmailIntegrationAccount>(
        `/integrations/email/${integrationId}/refresh`
      )
    ).data,
  send: async (integrationId: string, payload: EmailSendRequest) =>
    (
      await apiClient.post<EmailSendResponse>(
        `/integrations/email/${integrationId}/send`,
        payload
      )
    ).data,
  listMessages: async (
    integrationId: string,
    params?: { limit?: number; page_token?: string; q?: string }
  ) =>
    (
      await apiClient.get<EmailInboxListResponse>(
        `/integrations/email/${integrationId}/messages`,
        { params }
      )
    ).data,
  getMessage: async (integrationId: string, messageId: string) =>
    (
      await apiClient.get<EmailMessageDetail>(
        `/integrations/email/${integrationId}/messages/${encodeURIComponent(
          messageId
        )}`
      )
    ).data,
};

export const adminEmailApi = {
  status: async () =>
    (await apiClient.get<SmtpStatusResponse>('/admin/email/status')).data,
  test: async (recipientEmail?: string) =>
    (
      await apiClient.post<SmtpTestResponse>('/admin/email/test', {
        recipient_email: recipientEmail || undefined,
      })
    ).data,
};

export const aiApi = {
  status: async () =>
    (await apiClient.get<import('../types').AiStatusResponse>('/ai/status')).data,
  context: async (projectId: string) =>
    (await apiClient.get<import('../types').AiContextResponse>(`/ai/context/${projectId}`)).data,
  chat: async (payload: {
    project_id: string;
    prompt: string;
    attached_files?: string[];
  }) =>
    (await apiClient.post<{ mode: string; answer: string; usage: Record<string, number>; referenced_files: string[] }>(
      '/ai/chat',
      payload,
      { timeout: 180000 }
    )).data,
  plan: async (projectId: string, prompt: string) =>
    (await apiClient.post<{ stage: string; plan_markdown: string; usage: Record<string, number> }>(
      '/ai/plan',
      {
        project_id: projectId,
        prompt,
      },
      { timeout: 180000 }
    )).data,
  generate: async (payload: {
    project_id: string;
    prompt: string;
    control_mode?: import('../types').AiControlMode;
    target_mode?: import('../types').AiTargetMode;
    include_plan?: boolean;
    async_run?: boolean;
    attached_files?: string[];
  }) =>
    (await apiClient.post<import('../types').AiTaskResponse>('/ai/generate', payload, { timeout: 180000 })).data,
  continueTask: async (payload: {
    project_id: string;
    prompt: string;
    control_mode?: import('../types').AiControlMode;
    target_mode?: import('../types').AiTargetMode;
    async_run?: boolean;
    attached_files?: string[];
  }) =>
    (await apiClient.post<import('../types').AiTaskResponse>('/ai/continue', payload, { timeout: 180000 })).data,
  stop: async (taskId: string) =>
    (await apiClient.post<{ task_id: string; status: string }>('/ai/stop', { task_id: taskId })).data,
  pause: async (taskId: string) =>
    (await apiClient.post<{ task_id: string; status: string }>('/ai/pause', { task_id: taskId })).data,
  resume: async (taskId: string) =>
    (await apiClient.post<{ task_id: string; status: string }>('/ai/resume', { task_id: taskId })).data,
  revert: async (projectId: string, changeId: string) =>
    (await apiClient.post<{ ok: boolean; change_id: string; path: string }>('/ai/revert', {
      project_id: projectId,
      change_id: changeId,
    })).data,
  approveProposal: async (projectId: string, proposalId: string, decision: 'approve' | 'reject') =>
    (await apiClient.post<Record<string, unknown>>('/ai/approve', {
      project_id: projectId,
      proposal_id: proposalId,
      decision,
    })).data,
  getTask: async (taskId: string) =>
    (await apiClient.get<import('../types').AiTaskResponse>(`/ai/tasks/${taskId}`)).data,
  usage: async () =>
    (await apiClient.get<import('../types').AiUsageResponse>('/ai/usage')).data,
};
