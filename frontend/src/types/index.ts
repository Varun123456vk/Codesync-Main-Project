export type MemberRole = 'owner' | 'admin' | 'editor' | 'viewer';

export interface UserPreferences {
  default_language?: string;
  editor_theme?: 'light' | 'dark';
  tab_size?: number;
  email_notifications?: boolean;
  realtime_notifications?: boolean;
  bio?: string;
  [key: string]: unknown;
}

export interface User {
  id: string;
  supabase_user_id?: string;
  full_name?: string;
  name: string;
  email: string;
  username: string;
  avatar_url?: string | null;
  preferences?: UserPreferences;
  status: string;
  last_active?: string | null;
  created_at: string;
}

export interface CollaboratorBrief {
  user_id: string;
  name: string;
  initials: string;
  role: string;
}

export interface Project {
  id: string;
  name: string;
  description?: string | null;
  icon: string;
  owner_id: string;
  owner_name?: string | null;
  owner_supabase_user_id?: string | null;
  visibility: 'private' | 'shared';
  programming_language: string;
  template: string;
  status: 'active' | 'archived';
  current_revision: number;
  source_type?: 'manual' | 'github';
  github_repository_id?: number | null;
  github_full_name?: string | null;
  github_branch?: string | null;
  imported_commit_sha?: string | null;
  user_role?: MemberRole;
  collaborators: CollaboratorBrief[];
  file_count: number;
  last_accessed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectFile {
  id: string;
  project_id: string;
  name?: string;
  path: string;
  parent_dir?: string;
  file_type?: 'text' | 'binary' | 'folder';
  language: string;
  content: string;
  content_hash: string;
  file_size?: number;
  storage_path?: string | null;
  mime_type?: string | null;
  revision: number;
  updated_by?: string | null;
  last_modified_by?: string | null;
  last_modified_by_name?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DiagnosticItem {
  file_path: string;
  line: number;
  column: number;
  severity: 'error' | 'warning' | string;
  message: string;
  source?: string;
}

export interface TerminalExecResponse {
  session_id: string;
  stdout: string;
  stderr: string;
  exit_code: number;
  cwd: string;
  timed_out: boolean;
  stopped: boolean;
  duration_ms: number;
}

export interface RevisionEvent {
  id: string;
  project_id: string;
  file_id: string;
  file_path?: string | null;
  revision: number;
  updated_by?: string | null;
  updated_by_name?: string | null;
  change_summary: string;
  created_at: string;
}

export interface DiffLine {
  type: 'context' | 'removed' | 'added';
  old_line?: number | null;
  new_line?: number | null;
  content: string;
}

export interface FileDiff {
  file_id: string;
  file_path: string;
  from_revision: number;
  to_revision: number;
  updated_by_name?: string | null;
  added_count: number;
  removed_count: number;
  lines: DiffLine[];
  previous_content: string;
  latest_content: string;
}

export type DebugStatus = 'running' | 'paused' | 'stopped' | 'completed' | 'error';

export interface DebugSession {
  id: string;
  session_code: string;
  project_id: string;
  file_id: string;
  file_path?: string | null;
  user_id: string;
  started_by_name?: string | null;
  source_hash: string;
  source_revision: number;
  status: DebugStatus;
  process_id?: number | null;
  current_line?: number | null;
  output: string;
  variables: {
    locals?: Record<string, unknown>;
    globals?: Record<string, unknown>;
  };
  call_stack: Array<{ function: string; file: string; line: number }>;
  breakpoints: number[];
  started_at: string;
  ended_at?: string | null;
}

export interface CodeChangeCheck {
  is_stale: boolean;
  current_hash: string;
  session_hash: string;
  current_revision: number;
  session_revision: number;
  latest_updated_by?: string | null;
  modified_file_path?: string | null;
  message: string;
}

export interface ProjectMember {
  id: string;
  user_id: string;
  name: string;
  username: string;
  email: string;
  role: MemberRole;
  invited_by?: string | null;
  invited_by_name?: string | null;
  status: string;
  last_active?: string | null;
  joined_at: string;
}

export interface Invitation {
  id: string;
  workspace_id?: string | null;
  project_id?: string | null;
  assigned_project_ids?: string[];
  project_name?: string | null;
  project_description?: string | null;
  owner_name?: string | null;
  owner_email?: string | null;
  email: string;
  invited_email: string;
  invited_supabase_user_id?: string | null;
  role: MemberRole;
  assigned_role: MemberRole;
  status: 'pending' | 'accepted' | 'declined' | 'rejected' | 'expired' | 'revoked' | 'cancelled' | string;
  invited_by: string;
  inviter_id?: string;
  invited_by_name?: string | null;
  accepted_at?: string | null;
  responded_at?: string | null;
  created_at: string;
  expires_at?: string | null;
  invite_url?: string | null;
  email_dispatched?: boolean;
  email_delivery_status?: 'sent' | 'delivered' | 'failed' | 'bounced' | 'not_configured' | string;
  email_provider?: string | null;
  email_delivery_error?: string | null;
  email_sent_at?: string | null;
}

export interface WorkspaceNotification {
  id: string;
  recipient_user_id: string;
  actor_user_id?: string | null;
  actor_name?: string | null;
  project_id?: string | null;
  project_name?: string | null;
  invitation_id?: string | null;
  invitation_status?: string | null;
  event_type: string;
  title: string;
  description: string;
  action_url?: string | null;
  meta: Record<string, unknown>;
  is_read: boolean;
  read_at?: string | null;
  created_at: string;
}

export interface ActivityEventItem {
  id: string;
  actor_user_id?: string | null;
  actor_name: string;
  project_id: string;
  project_name: string;
  event_type: string;
  target_user_id?: string | null;
  target_user_name?: string | null;
  description: string;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface InvitationPreview {
  id: string;
  workspace_id?: string | null;
  project_id?: string | null;
  assigned_project_ids?: string[];
  project_name: string;
  project_description?: string | null;
  owner_name: string;
  owner_email?: string | null;
  invited_email: string;
  invited_supabase_user_id?: string | null;
  assigned_role: MemberRole;
  status: string;
  created_at?: string | null;
  expires_at?: string | null;
  responded_at?: string | null;
  email_matches: boolean;
  can_accept: boolean;
  reason?: string | null;
}

export interface TeamMemberAggregate {
  user_id: string;
  name: string;
  username: string;
  email: string;
  role: MemberRole;
  status: string;
  last_active?: string | null;
  joined_at?: string | null;
  projects: Array<{ project_id: string; name: string; role: MemberRole }>;
}

export interface RunCodeResult {
  exit_code: number;
  stdout: string;
  stderr: string;
  execution_ms: number;
  timed_out: boolean;
}

export type RunStatus =
  | 'queued'
  | 'preparing'
  | 'running'
  | 'completed'
  | 'failed'
  | 'stopped'
  | 'timed_out';

export interface ProjectRun {
  run_id: string;
  project_id: string;
  started_by?: string | null;
  language: string;
  entry_file: string;
  status: RunStatus;
  exit_code?: number | null;
  error_message?: string | null;
  started_at: string;
  completed_at?: string | null;
  duration_ms?: number | null;
}

export interface GitHubConnectionStatus {
  connected: boolean;
  github_user_id?: number | null;
  github_login?: string | null;
  github_name?: string | null;
  github_avatar_url?: string | null;
  granted_scopes: string[];
  private_repo_access: boolean;
  last_synced_at?: string | null;
  repository_count: number;
}

export interface GitHubRepository {
  id: string;
  github_repository_id: number;
  github_owner: string;
  github_owner_avatar_url?: string | null;
  repository_name: string;
  full_name: string;
  description?: string | null;
  html_url: string;
  clone_url: string;
  default_branch: string;
  language?: string | null;
  visibility: string;
  is_private: boolean;
  is_fork: boolean;
  relationship_type: 'owner' | 'collaborator' | 'organization_member' | string;
  stargazers_count: number;
  forks_count: number;
  pushed_at?: string | null;
  updated_at?: string | null;
  last_synced_at: string;
  already_imported: boolean;
  imported_project_id?: string | null;
}

export interface GitHubSyncResponse {
  connection: GitHubConnectionStatus;
  repositories: GitHubRepository[];
  total_count: number;
  public_count: number;
  private_count: number;
}

export interface GitHubImportResponse {
  project: Project;
  imported_files_count: number;
  skipped_files_count: number;
}

export interface GitHubImportProgressResponse {
  job_id: string;
  repository_id: string;
  status: 'running' | 'completed' | 'failed';
  stage: string;
  step_index: number;
  total_steps: number;
  message: string;
  total_files: number;
  processed_files: number;
  imported_files_count: number;
  skipped_files_count: number;
  error?: string | null;
  result?: GitHubImportResponse | null;
}

export interface GitHubOAuthAuthorizeResponse {
  authorize_url: string;
  configured: boolean;
}

export interface GitHubBranch {
  name: string;
  is_default: boolean;
  protected: boolean;
  commit_sha?: string | null;
}

export interface GitStatusFile {
  path: string;
  status: 'modified' | 'added' | 'deleted' | 'renamed' | 'untracked' | 'conflicted';
  staged: boolean;
}

export interface GitCollaboratorWarning {
  user_id: string;
  name: string;
  active_file: string;
}

export interface GitStatusResponse {
  linked: boolean;
  repository_full_name?: string | null;
  branch?: string | null;
  ahead: number;
  behind: number;
  has_conflicts: boolean;
  files: GitStatusFile[];
  active_collaborators: GitCollaboratorWarning[];
  recent_contributors?: string[];
  warning?: string | null;
}

export interface GitDiffResponse {
  path: string;
  staged: boolean;
  diff: string;
}

export interface GitCommitResponse {
  commit_sha: string;
  message: string;
  author_name: string;
  author_email: string;
  committed_files_count: number;
}

export interface GitPushResponse {
  pushed: boolean;
  branch: string;
  remote: string;
  summary: string;
  rejected_reason?: string | null;
}

export interface GitPullResponse {
  pulled: boolean;
  branch: string;
  summary: string;
  updated_files_count: number;
  has_conflicts: boolean;
  conflict_files: string[];
}

export interface CdpVariableNode {
  name: string;
  value: string;
  type: string;
  subtype?: string | null;
  expandable: boolean;
  children: CdpVariableNode[];
}

export interface CdpCallFrame {
  frame_id: string;
  function_name: string;
  file_path: string;
  line: number;
  column: number;
}

export interface CdpBreakpoint {
  file_path: string;
  line: number;
  verified: boolean;
  breakpoint_id?: string | null;
}

export type CdpDebugStatus = 'idle' | 'starting' | 'running' | 'paused' | 'stopped' | 'error';

export interface ChangedLineRange {
  start_line: number;
  end_line: number;
}

export interface ChangedSourceFileInfo {
  file_id?: string | null;
  file_path: string;
  original_hash: string;
  current_hash: string;
  modified_by?: string | null;
  modified_by_user_id?: string | null;
  modified_at?: string | null;
  changed_line_range?: ChangedLineRange | null;
}

export interface CodeChangedNotification {
  session_id: string;
  project_id?: string;
  file_id?: string | null;
  file_path: string;
  file_name: string;
  modified_by: string;
  modified_by_user_id?: string | null;
  timestamp: string;
  changed_line_range?: ChangedLineRange | null;
  original_hash: string;
  current_hash: string;
  is_stale: boolean;
  message: string;
}

export interface CdpDebugSessionState {
  active: boolean;
  session_id?: string | null;
  project_id: string;
  entry_file?: string | null;
  status: CdpDebugStatus;
  owner_user_id?: string | null;
  owner_name?: string | null;
  current_file?: string | null;
  current_line?: number | null;
  selected_frame_id?: string | null;
  error?: string | null;
  breakpoints: CdpBreakpoint[];
  call_stack: CdpCallFrame[];
  variables: CdpVariableNode[];
  is_stale?: boolean;
  stale_since?: string | null;
  notification_dismissed?: boolean;
  changed_files?: ChangedSourceFileInfo[];
  tracked_file_count?: number;
}

export interface CdpDebugConsoleEntry {
  id: string;
  stream: 'stdout' | 'stderr' | 'debugger' | 'error';
  text: string;
  timestamp: string;
}

export type EmailProviderName = 'gmail' | 'outlook';

export type EmailConnectionState =
  | 'not_connected'
  | 'connecting'
  | 'connected'
  | 'expired'
  | 'auth_failed'
  | 'disconnected'
  | 'disconnecting';

export interface EmailProviderAvailability {
  provider: EmailProviderName;
  configured: boolean;
  missing_env_vars: string[];
}

export interface EmailIntegrationAccount {
  id: string;
  user_id: string;
  provider: EmailProviderName;
  email_address: string;
  display_name?: string | null;
  provider_user_id?: string | null;
  scopes: string[];
  connection_status: EmailConnectionState | string;
  last_error?: string | null;
  last_synced_at?: string | null;
  connected_at?: string | null;
  disconnected_at?: string | null;
  token_expires_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface EmailIntegrationsListResponse {
  accounts: EmailIntegrationAccount[];
  providers: EmailProviderAvailability[];
  encryption_configured: boolean;
}

export interface EmailOAuthStartResponse {
  provider: EmailProviderName;
  authorization_url: string;
  expires_at: string;
}

export interface EmailProfileResponse {
  integration_id: string;
  provider: EmailProviderName;
  email_address: string;
  display_name?: string | null;
  provider_user_id?: string | null;
  connection_status: string;
  last_synced_at?: string | null;
}

export interface EmailAttachmentInput {
  filename: string;
  content_type: string;
  content_base64: string;
}

export interface EmailSendRequest {
  to: string[];
  cc?: string[];
  bcc?: string[];
  subject: string;
  text_body?: string;
  html_body?: string;
  attachments?: EmailAttachmentInput[];
}

export interface EmailSendResponse {
  success: boolean;
  provider: EmailProviderName;
  integration_id: string;
  message_id?: string | null;
  from_email: string;
  to: string[];
  sent_at: string;
  detail: string;
}

export interface EmailAttachmentMetadata {
  filename: string;
  content_type?: string | null;
  size_bytes?: number | null;
}

export interface EmailMessageSummary {
  id: string;
  thread_id?: string | null;
  subject: string;
  sender_name?: string | null;
  sender_email: string;
  to: string[];
  snippet: string;
  received_at?: string | null;
  is_read: boolean;
  has_attachments: boolean;
}

export interface EmailInboxListResponse {
  integration_id: string;
  provider: EmailProviderName;
  email_address: string;
  messages: EmailMessageSummary[];
  next_page_token?: string | null;
  result_size_estimate?: number | null;
  synced_at: string;
}

export interface EmailMessageDetail extends EmailMessageSummary {
  integration_id: string;
  provider: EmailProviderName;
  cc: string[];
  text_body?: string | null;
  html_body?: string | null;
  attachments: EmailAttachmentMetadata[];
}

export interface SmtpStatusResponse {
  configured: boolean;
  last_test_status: 'untested' | 'ok' | 'failed' | 'not_configured' | string;
  last_test_at?: string | null;
  last_error?: string | null;
}

export interface SmtpTestResponse {
  ok: boolean;
  message: string;
  status: SmtpStatusResponse;
}

export interface RuntimeProbeInfo {
  id: string;
  display_name: string;
  monaco_language: string;
  execution_kind: 'interpreted' | 'compiled' | 'preview' | 'database' | 'shell' | string;
  installed: boolean;
  version?: string | null;
  status_label: string;
  install_hint: string;
  extensions: string[];
}

export interface RuntimeStatusResponse {
  docker_available: boolean;
  message: string;
  supported_languages: string[];
  installed_languages?: string[];
  runtimes?: RuntimeProbeInfo[];
}

export interface ProjectBuildInfo {
  config_files: string[];
  entry_points: {
    path: string;
    language: string;
    monaco_language: string;
    executable: boolean;
    previewable: boolean;
    installed: boolean;
  }[];
  profiles: { id: string; label: string; command: string }[];
}

export interface MultiLangExecuteResult {
  run_id: string;
  language: string;
  entry_file: string;
  command: string;
  compile_command?: string | null;
  status: 'completed' | 'failed' | 'compile_error' | 'timed_out' | 'stopped' | 'runtime_missing' | 'blocked' | string;
  exit_code: number | null;
  stdout: string;
  stderr: string;
  duration_ms: number;
  phase: 'run' | 'compile' | 'validate' | string;
  execution_mode: 'cloud' | 'local' | string;
  diagnostics: DiagnosticItem[];
}

export type AiControlMode = 'autonomous' | 'interactive';
export type AiTargetMode = 'cloud' | 'local';

export interface AiStatusResponse {
  configured: boolean;
  model: string;
  timeout_seconds: number;
  control_modes: AiControlMode[];
  target_modes: AiTargetMode[];
}

export interface AiProposal {
  proposal_id: string;
  action: 'create_file' | 'update_file' | 'delete_file' | 'rename_file' | 'run_command' | string;
  path: string;
  new_path?: string | null;
  command?: string | null;
  summary: string;
  status: 'pending' | 'approved' | 'rejected' | string;
  diff_preview?: string | null;
  content_preview?: string | null;
}

export interface AiFileChangeRecord {
  change_id: string;
  path: string;
  action: string;
  diff_preview: string;
  reverted: boolean;
  timestamp: string;
}

export interface AiTerminalLog {
  command: string;
  exit_code: number;
  stdout: string;
  stderr: string;
  duration_ms?: number;
}

export interface AiContextResponse {
  project_id: string;
  stage: string;
  tech_stack?: string[];
  requirements: string;
  plan_markdown: string;
  implemented_files: string[];
  file_changes?: AiFileChangeRecord[];
  terminal_logs?: AiTerminalLog[];
  conversation: Array<{ role: 'user' | 'assistant' | string; content: string }>;
  pending_proposals: AiProposal[];
}

export interface AiUsageResponse {
  requests: number;
  prompt_tokens: number;
  candidates_tokens: number;
  total_tokens: number;
  model: string;
}

export interface AiAgentEvent {
  type: string;
  status?: string;
  task_id?: string;
  project_id?: string;
  timestamp?: string;
  text?: string;
  tool?: string;
  args?: Record<string, unknown>;
  result?: Record<string, unknown>;
  path?: string;
  action?: string;
  code?: string;
  message?: string;
  plan_markdown?: string;
  summary?: string;
  changed_files?: string[];
  pending_proposals?: AiProposal[];
  usage?: {
    prompt_tokens: number;
    candidates_tokens: number;
    total_tokens: number;
  };
}

export interface AiTaskResponse {
  task_id: string;
  project_id?: string;
  status: 'queued' | 'running' | 'awaiting_approval' | 'completed' | 'failed' | 'cancelled' | string;
  stage?: string;
  summary?: string;
  plan_markdown?: string;
  changed_files?: string[];
  implemented_files?: string[];
  pending_proposals?: AiProposal[];
  usage?: {
    prompt_tokens: number;
    candidates_tokens: number;
    total_tokens: number;
  };
  events?: AiAgentEvent[];
  result?: Record<string, unknown> | null;
  error?: string | null;
}
