import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  ArrowDownToLine,
  ArrowUpFromLine,
  Bug,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CornerDownRight,
  GitBranch,
  Keyboard,
  Lock,
  Maximize2,
  Minimize2,
  Moon,
  MoreHorizontal,
  PanelLeft,
  PanelRight,
  Pause,
  Play,
  RefreshCw,
  Save,
  Settings,
  Share2,
  Sparkles,
  Square,
  Sun,
  Terminal as TerminalIcon,
  Trash2,
  UserPlus,
  Users,
  WifiOff,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLoading } from '../context/LoadingContext';
import {
  WS_BASE_URL,
  debugApi,
  filesApi,
  getAccessToken,
  projectsApi,
  runsApi,
} from '../services/api';
import { InviteCollaboratorModal } from '../components/common/InviteCollaboratorModal';
import { AiAgentPanel } from '../components/ide/AiAgentPanel';
import { GitSourceControlPanel } from '../components/ide/GitSourceControlPanel';
import type {
  CdpCallFrame,
  CdpDebugConsoleEntry,
  CdpDebugSessionState,
  CodeChangedNotification,
  CodeChangeCheck,
  DebugSession,
  DiagnosticItem,
  Project,
  ProjectFile,
  ProjectRun,
  RevisionEvent,
  RunStatus,
  ProjectBuildInfo,
  RuntimeProbeInfo,
} from '../types';
import { detectFileLanguage } from '../utils/languageDetect';
import {
  getLocalAgentToken,
  localAgentApi,
  type LocalRuntimeInfo,
} from '../services/localAgent';
import { ExecutionModeControls } from '../components/ide/ExecutionModeControls';
import { WebPreviewPanel } from '../components/ide/WebPreviewPanel';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';
import {
  Avatar,
  Modal,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
} from '../components/common/TerraUI';
import {
  ButtonLoader,
  EditorLoading,
  ErrorState,
} from '../components/common/LoadingStates';
import {
  CODESYNC_LOADING_MESSAGES,
  CodeSyncLoader,
} from '../components/common/CodeSyncLoader';
import { ProjectExplorer } from '../components/ide/ProjectExplorer';
import { CollaborativeCodeEditor } from '../components/ide/CollaborativeCodeEditor';
import { VariablesPanel } from '../components/ide/VariablesPanel';
import { CallStackPanel } from '../components/ide/CallStackPanel';
import { CodeChangeBanner } from '../components/ide/CodeChangeBanner';

interface PresenceUser {
  user_id: string;
  name: string;
  initials: string;
  active_file: string;
  color: string;
}

interface TerminalEntry {
  id: string;
  kind: 'cmd' | 'stdout' | 'stderr' | 'info' | 'error';
  text: string;
}

interface OutputRunRecord {
  id: string;
  command: string;
  status: 'running' | 'completed' | 'failed' | 'timed_out' | 'stopped' | 'blocked';
  exitCode: number | null;
  timestamp: string;
  durationMs?: number;
  stdout: string;
  stderr: string;
  note?: string;
}

function parseRuntimeDiagnostics(stderr: string, fallbackPath: string): DiagnosticItem[] {
  const items: DiagnosticItem[] = [];
  if (!stderr.trim()) return items;
  const lines = stderr.replace(/\r\n/g, '\n').split('\n');

  // Python traceback match: File ".../foo.py", line 12
  for (let i = 0; i < lines.length; i++) {
    const pyMatch = lines[i].match(/File "([^"]+)", line (\d+)/);
    if (pyMatch) {
      let msg = lines[lines.length - 1]?.trim() || 'Python error';
      for (let j = i + 1; j < lines.length; j++) {
        if (/^[A-Za-z_]*Error:|SyntaxError:|IndentationError:/.test(lines[j].trim())) {
          msg = lines[j].trim();
          break;
        }
      }
      const rawFile = pyMatch[1].replace(/\\/g, '/');
      const wsIdx = rawFile.indexOf('/workspace/');
      const rel = wsIdx >= 0 ? rawFile.slice(wsIdx + '/workspace/'.length) : fallbackPath;
      items.push({
        file_path: rel || fallbackPath,
        line: Math.max(1, parseInt(pyMatch[2], 10)),
        column: 1,
        severity: 'error',
        message: msg,
        source: 'python',
      });
    }
  }

  // Node.js match: .../file.js:12 or file.js:12:4
  if (items.length === 0) {
    for (let i = 0; i < lines.length; i++) {
      const nodeMatch = lines[i].match(/([^:\s/\\][^:\s]*\.(?:js|mjs|cjs|ts|tsx)):(\d+)(?::(\d+))?/);
      if (nodeMatch) {
        let msg = 'Runtime/Syntax error';
        for (let j = i + 1; j < lines.length; j++) {
          const trimmed = lines[j].trim();
          if (/SyntaxError:|ReferenceError:|TypeError:|Error:/.test(trimmed)) {
            msg = trimmed;
            break;
          }
        }
        const rawPath = nodeMatch[1].replace(/\\/g, '/');
        const rel = rawPath.includes('/') && rawPath.startsWith('/') ? fallbackPath : rawPath;
        items.push({
          file_path: rel || fallbackPath,
          line: Math.max(1, parseInt(nodeMatch[2], 10)),
          column: Math.max(1, parseInt(nodeMatch[3] || '1', 10)),
          severity: 'error',
          message: msg,
          source: 'node',
        });
        break;
      }
    }
  }

  return items;
}

export const IdePage: React.FC = () => {
  const { projectId = '' } = useParams<{ projectId: string }>();
  const { user } = useAuth();
  const { startNavigation, finishNavigation } = useLoading();
  const navigate = useNavigate();

  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<ProjectFile[]>([]);
  const [openTabIds, setOpenTabIds] = useState<string[]>([]);
  const [activeFileId, setActiveFileId] = useState<string | null>(null);
  const [draftContents, setDraftContents] = useState<Record<string, string>>({});
  const [dirtyFileIds, setDirtyFileIds] = useState<Set<string>>(new Set());
  const [revisions, setRevisions] = useState<RevisionEvent[]>([]);
  const [activeDebug, setActiveDebug] = useState<DebugSession | null>(null);
  const [revCheck, setRevCheck] = useState<CodeChangeCheck | null>(null);

  const [presence, setPresence] = useState<PresenceUser[]>([]);
  const [wsSyncStatus, setWsSyncStatus] = useState<'connected' | 'connecting' | 'disconnected'>('connecting');
  const [cursorPos, setCursorPos] = useState<{ line: number; column: number }>({
    line: 1,
    column: 1,
  });

  const [bottomTab, setBottomTab] = useState<'terminal' | 'output' | 'problems' | 'debug' | 'preview'>('terminal');
  const [executionMode, setExecutionMode] = useState<'cloud' | 'local'>('cloud');
  const [cloudRuntimes, setCloudRuntimes] = useState<RuntimeProbeInfo[]>([]);
  const [dockerAvailable, setDockerAvailable] = useState(false);
  const [buildInfo, setBuildInfo] = useState<ProjectBuildInfo | null>(null);
  const [selectedEntryFile, setSelectedEntryFile] = useState<string>('');
  const [localConnected, setLocalConnected] = useState(false);
  const [localRuntimes, setLocalRuntimes] = useState<LocalRuntimeInfo[]>([]);
  const [localWorkspace, setLocalWorkspace] = useState<string | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [previewHtmlPath, setPreviewHtmlPath] = useState<string | null>(null);
  const [previewToken, setPreviewToken] = useState<string | null>(null);
  const [previewNonce, setPreviewNonce] = useState(0);
  const [terminalEntries, setTerminalEntries] = useState<TerminalEntry[]>([
    {
      id: 'init-term',
      kind: 'info',
      text: 'CodeSync Workspace Terminal ready (/workspace). Type "help", "ls", "pwd", "python ...", or "node ...".',
    },
  ]);
  const [terminalCwd, setTerminalCwd] = useState('/workspace');
  const [terminalCmd, setTerminalCmd] = useState('');
  const [terminalHistory, setTerminalHistory] = useState<string[]>([]);
  const [, setHistoryIdx] = useState<number>(-1);
  const [terminalRunning, setTerminalRunning] = useState(false);
  const terminalWsRef = useRef<WebSocket | null>(null);
  const terminalEndRef = useRef<HTMLDivElement | null>(null);

  const [outputRuns, setOutputRuns] = useState<OutputRunRecord[]>([]);
  const [syntaxDiagnostics, setSyntaxDiagnostics] = useState<DiagnosticItem[]>([]);
  const [runtimeDiagnostics, setRuntimeDiagnostics] = useState<DiagnosticItem[]>([]);
  const [jumpToLine, setJumpToLine] = useState<{
    fileId: string;
    line: number;
    column?: number;
    nonce: number;
  } | null>(null);
  const [bottomPanelHeight, setBottomPanelHeight] = useState<number>(172);
  const [bottomCollapsed, setBottomCollapsed] = useState(false);
  const [bottomExpanded, setBottomExpanded] = useState(false);
  const [explorerCollapsed, setExplorerCollapsed] = useState(false);
  const [explorerWidth, setExplorerWidth] = useState<number>(228);
  const [rightPanelCollapsed, setRightPanelCollapsed] = useState(false);
  const [rightPanelWidth, setRightPanelWidth] = useState<number>(276);
  const [refreshingExplorer, setRefreshingExplorer] = useState(false);
  const [binaryPreviewUrl, setBinaryPreviewUrl] = useState<string | null>(null);
  const [debugEvalInput, setDebugEvalInput] = useState('');
  const [debugEvalBusy, setDebugEvalBusy] = useState(false);
  const dockerAvailableRef = useRef<boolean | null>(null);
  const [mobileExplorerOpen, setMobileExplorerOpen] = useState(false);
  const [mobileInspectorOpen, setMobileInspectorOpen] = useState(false);
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );
  const [projectWsStatus, setProjectWsStatus] = useState<
    'connected' | 'reconnecting' | 'disconnected'
  >('reconnecting');
  const [editorTheme, setEditorTheme] = useState<'terra-dark' | 'terra-light'>(() => {
    if (typeof window === 'undefined') return 'terra-dark';
    return window.localStorage.getItem('codesync.editorTheme') === 'terra-light'
      ? 'terra-light'
      : 'terra-dark';
  });
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [activeRun, setActiveRun] = useState<ProjectRun | null>(null);
  const [runStatus, setRunStatus] = useState<RunStatus | null>(null);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [startingDebug, setStartingDebug] = useState(false);
  const [switchingFile, setSwitchingFile] = useState<string | null>(null);
  const switchTimerRef = useRef<number | null>(null);
  const debugStartTimerRef = useRef<number | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [rightTab, setRightTab] = useState<'collaborators' | 'ai'>('collaborators');
  const [gitDrawerOpen, setGitDrawerOpen] = useState(false);
  const [gitChangedCount, setGitChangedCount] = useState(0);
  const [gitBranchName, setGitBranchName] = useState<string | null>(null);
  const [headerOverflowOpen, setHeaderOverflowOpen] = useState(false);
  const [breakpointsByFile, setBreakpointsByFile] = useState<Record<string, number[]>>({});
  const [cdpSession, setCdpSession] = useState<CdpDebugSessionState>({
    active: false,
    project_id: projectId,
    status: 'idle',
    breakpoints: [],
    call_stack: [],
    variables: [],
  });
  const [cdpConsoleLogs, setCdpConsoleLogs] = useState<CdpDebugConsoleEntry[]>([]);
  const [codeChangeAlert, setCodeChangeAlert] = useState<CodeChangedNotification | null>(null);
  const [restartingDebug, setRestartingDebug] = useState(false);
  const [refreshingView, setRefreshingView] = useState(false);
  const projectWsRef = useRef<WebSocket | null>(null);
  const runWsRef = useRef<WebSocket | null>(null);
  const filesRef = useRef<ProjectFile[]>([]);
  const dirtyFileIdsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    filesRef.current = files;
  }, [files]);

  useEffect(() => {
    dirtyFileIdsRef.current = dirtyFileIds;
  }, [dirtyFileIds]);

  const displayName = user?.name || user?.username || 'Developer';

  const loadWorkspace = async () => {
    setWorkspaceLoading(true);
    setWorkspaceError(null);
    try {
      const [proj, fileList, revList, sessions] = await Promise.all([
        projectsApi.get(projectId),
        filesApi.list(projectId),
        filesApi.revisions(projectId),
        debugApi.listSessions(projectId),
      ]);
      void projectsApi.recordOpen(projectId).catch(() => null);
      setProject(proj);
      setFiles(fileList);
      setRevisions(revList);
      const liveSess =
        sessions.find(
          (s) => s.status === 'running' || s.status === 'paused'
        ) || null;
      setActiveDebug(liveSess);
      if (liveSess) {
        try {
          const chk = await debugApi.revisionStatus(liveSess.id);
          setRevCheck(chk);
        } catch {
          setRevCheck(null);
        }
      }

      const nonFolders = fileList.filter((f) => f.file_type !== 'folder');
      if (nonFolders.length > 0 && !activeFileId) {
        const preferred =
          nonFolders.find((f) => f.path.endsWith('app.py')) ||
          nonFolders.find((f) => f.path.endsWith('main.py')) ||
          nonFolders.find((f) => f.path.endsWith('src/App.tsx')) ||
          nonFolders.find((f) => f.path.endsWith('index.ts')) ||
          nonFolders.find((f) => f.path.endsWith('index.js')) ||
          nonFolders[0];
        setActiveFileId(preferred.id);
        setOpenTabIds(nonFolders.slice(0, 4).map((f) => f.id));
      }
    } catch (err: any) {
      setWorkspaceError(
        err?.response?.data?.detail || 'Unable to load file. Please check your connection and try again.'
      );
    } finally {
      setWorkspaceLoading(false);
      finishNavigation();
    }
  };

  useEffect(() => {
    if (projectId) loadWorkspace();
  }, [projectId]);

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  // Project WebSocket for presence, debugging & revision notifications with auto-reconnect + heartbeat
  useEffect(() => {
    if (!projectId) return;
    let active = true;
    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    let attempt = 0;

    const connectProjectWs = async () => {
      if (!active) return;
      setProjectWsStatus(attempt === 0 ? 'reconnecting' : 'reconnecting');
      const token = await getAccessToken();
      if (!active) return;

      ws = new WebSocket(
        `${WS_BASE_URL}/ws/projects/${projectId}?token=${encodeURIComponent(token || '')}`
      );
      projectWsRef.current = ws;

      ws.onopen = () => {
        attempt = 0;
        setProjectWsStatus('connected');
        if (pingTimer) clearInterval(pingTimer);
        pingTimer = setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping', ts: Date.now() }));
          }
        }, 25000);
      };

      ws.onclose = () => {
        if (pingTimer) {
          clearInterval(pingTimer);
          pingTimer = null;
        }
        if (!active) return;
        setProjectWsStatus('reconnecting');
        const delayMs = Math.min(15000, 1000 * 2 ** Math.min(attempt, 4));
        attempt += 1;
        reconnectTimer = setTimeout(() => {
          void connectProjectWs();
        }, delayMs);
      };

      ws.onmessage = async (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'pong') {
            return;
          }
          if (msg.type === 'presence' && Array.isArray(msg.collaborators)) {
            setPresence(msg.collaborators);
          } else if (
            msg.type === 'revision_updated' ||
            msg.type === 'file_created' ||
            msg.type === 'folder_created' ||
            msg.type === 'file_renamed' ||
            msg.type === 'file_deleted' ||
            msg.type === 'folder_deleted'
          ) {
            const [revList, proj, fileList] = await Promise.all([
              filesApi.revisions(projectId),
              projectsApi.get(projectId),
              filesApi.list(projectId),
            ]);
            setRevisions(revList);
            setProject(proj);
            setFiles(fileList);
            if (msg.type === 'file_deleted' || msg.type === 'folder_deleted') {
              const validIds = new Set(fileList.map((f) => f.id));
              setOpenTabIds((prev) => prev.filter((id) => validIds.has(id)));
              if (activeFileId && !validIds.has(activeFileId)) {
                const fallback = fileList.find((f) => f.file_type !== 'folder') || null;
                setActiveFileId(fallback?.id || null);
              }
            }
            if (activeDebug) {
              const chk = await debugApi.revisionStatus(activeDebug.id);
              setRevCheck(chk);
            }
          } else if (
            msg.type === 'debug-session-status' ||
            msg.type === 'debug-started' ||
            msg.type === 'debug-session-restarted'
          ) {
            const changedFiles = Array.isArray(msg.changed_files) ? msg.changed_files : [];
            const isStale = Boolean(msg.is_stale);
            const dismissed = Boolean(msg.notification_dismissed);
            setCdpSession({
              active: Boolean(msg.active),
              session_id: msg.session_id,
              project_id: msg.project_id || projectId,
              entry_file: msg.entry_file,
              status: msg.status || 'idle',
              owner_user_id: msg.owner_user_id,
              owner_name: msg.owner_name,
              current_file: msg.current_file,
              current_line: msg.current_line,
              selected_frame_id: msg.selected_frame_id,
              error: msg.error,
              breakpoints: Array.isArray(msg.breakpoints) ? msg.breakpoints : [],
              call_stack: Array.isArray(msg.call_stack) ? msg.call_stack : [],
              variables: Array.isArray(msg.variables) ? msg.variables : [],
              is_stale: isStale,
              stale_since: msg.stale_since ?? null,
              notification_dismissed: dismissed,
              changed_files: changedFiles,
              tracked_file_count: typeof msg.tracked_file_count === 'number' ? msg.tracked_file_count : 0,
            });
            if (msg.type === 'debug-session-restarted') {
              setRestartingDebug(false);
              setCodeChangeAlert(null);
              setToast('Debug session restarted on latest code.');
              setTimeout(() => setToast(null), 2600);
            } else if (!isStale || dismissed) {
              setCodeChangeAlert(null);
            } else if (isStale && !dismissed && changedFiles.length > 0) {
              const latest = changedFiles[changedFiles.length - 1];
              setCodeChangeAlert((prev) =>
                prev || {
                  session_id: String(msg.session_id || ''),
                  project_id: projectId,
                  file_id: latest.file_id,
                  file_path: latest.file_path,
                  file_name: latest.file_path.split('/').pop() || latest.file_path,
                  modified_by: latest.modified_by || 'Collaborator',
                  modified_by_user_id: latest.modified_by_user_id,
                  timestamp: latest.modified_at || msg.stale_since || new Date().toISOString(),
                  changed_line_range: latest.changed_line_range ?? null,
                  original_hash: latest.original_hash,
                  current_hash: latest.current_hash,
                  is_stale: true,
                  message:
                    'Code changed since this debug session started. Execution state may belong to an older version.',
                }
              );
            }
            if (msg.type === 'debug-started' || msg.type === 'debug-session-restarted' || msg.active) {
              setStartingDebug(false);
              if (debugStartTimerRef.current) {
                window.clearTimeout(debugStartTimerRef.current);
                debugStartTimerRef.current = null;
              }
              setBottomTab('debug');
              setBottomCollapsed(false);
            }
            if (msg.current_file) {
              const match = filesRef.current.find((f) => f.path === msg.current_file);
              if (match) {
                setActiveFileId(match.id);
                setOpenTabIds((prev) => (prev.includes(match.id) ? prev : [...prev, match.id]));
              }
            }
          } else if (msg.type === 'code-changed') {
            setCodeChangeAlert(msg as CodeChangedNotification);
            setCdpSession((prev) => ({
              ...prev,
              is_stale: true,
              notification_dismissed: false,
            }));
          } else if (msg.type === 'debug-session-stale') {
            setCdpSession((prev) => ({
              ...prev,
              is_stale: true,
              stale_since: msg.stale_since ?? prev.stale_since,
              notification_dismissed: false,
              changed_files: Array.isArray(msg.changed_files) ? msg.changed_files : prev.changed_files,
            }));
          } else if (msg.type === 'debug-session-fresh') {
            setCodeChangeAlert(null);
            setCdpSession((prev) => ({
              ...prev,
              is_stale: false,
              stale_since: null,
              notification_dismissed: false,
              changed_files: [],
            }));
          } else if (msg.type === 'source-view-refreshed') {
            const refreshedFiles: Array<{
              file_id: string;
              file_path: string;
              content: string;
              content_hash: string;
              revision: number;
            }> = Array.isArray(msg.files) ? msg.files : [];
            const dirtySnapshot = dirtyFileIdsRef.current;
            if (refreshedFiles.length > 0) {
              const byId = new Map(refreshedFiles.map((rf) => [rf.file_id, rf]));
              setFiles((prev) =>
                prev.map((f) => {
                  const synced = byId.get(f.id);
                  if (!synced || dirtySnapshot.has(f.id)) return f;
                  return {
                    ...f,
                    content: synced.content,
                    content_hash: synced.content_hash,
                    revision: synced.revision,
                  };
                })
              );
              setDraftContents((prev) => {
                const next = { ...prev };
                for (const rf of refreshedFiles) {
                  if (!dirtySnapshot.has(rf.file_id)) {
                    next[rf.file_id] = rf.content;
                  }
                }
                return next;
              });
            }
            setRefreshingView(false);
            setToast(
              dirtySnapshot.size > 0
                ? 'Source view refreshed for synced files (unsaved edits preserved).'
                : 'Source view refreshed from latest synchronized code.'
            );
            setTimeout(() => setToast(null), 2800);
          } else if (msg.type === 'debug-paused') {
            setCdpSession((prev) => ({
              ...prev,
              active: true,
              status: 'paused',
              current_file: msg.current_file ?? prev.current_file,
              current_line: msg.current_line ?? prev.current_line,
            }));
            setBottomTab('debug');
            setBottomCollapsed(false);
            if (msg.current_file) {
              const match = filesRef.current.find((f) => f.path === msg.current_file);
              if (match) {
                setActiveFileId(match.id);
                setOpenTabIds((prev) => (prev.includes(match.id) ? prev : [...prev, match.id]));
              }
            }
          } else if (msg.type === 'debug-resumed') {
            setCdpSession((prev) => ({
              ...prev,
              active: true,
              status: 'running',
              current_line: null,
            }));
          } else if (msg.type === 'debug-stopped') {
            setCodeChangeAlert(null);
            setRestartingDebug(false);
            setCdpSession((prev) => ({
              ...prev,
              active: false,
              status: 'stopped',
              current_line: null,
              call_stack: [],
              variables: [],
              is_stale: false,
              stale_since: null,
              notification_dismissed: false,
              changed_files: [],
            }));
          } else if (msg.type === 'breakpoint-updated' && Array.isArray(msg.breakpoints)) {
            const grouped: Record<string, number[]> = {};
            for (const bp of msg.breakpoints) {
              if (bp.file_path && typeof bp.line === 'number') {
                grouped[bp.file_path] = [...(grouped[bp.file_path] || []), bp.line];
              }
            }
            setBreakpointsByFile((prev) => ({ ...prev, ...grouped }));
            setCdpSession((prev) => ({ ...prev, breakpoints: msg.breakpoints }));
          } else if (msg.type === 'call-stack-updated') {
            setCdpSession((prev) => ({
              ...prev,
              selected_frame_id: msg.selected_frame_id ?? prev.selected_frame_id,
              call_stack: Array.isArray(msg.call_stack) ? msg.call_stack : [],
            }));
          } else if (msg.type === 'variables-updated') {
            setCdpSession((prev) => ({
              ...prev,
              variables: Array.isArray(msg.variables) ? msg.variables : [],
            }));
          } else if (msg.type === 'debug-console-output') {
            const entry: CdpDebugConsoleEntry = {
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
              stream: msg.stream || 'stdout',
              text: String(msg.text || ''),
              timestamp: new Date().toLocaleTimeString(),
            };
            setCdpConsoleLogs((prev) => [...prev.slice(-300), entry]);
          } else if (msg.type === 'debug-error') {
            setStartingDebug(false);
            if (debugStartTimerRef.current) {
              window.clearTimeout(debugStartTimerRef.current);
              debugStartTimerRef.current = null;
            }
            setRestartingDebug(false);
            setRefreshingView(false);
            const errText = String(msg.message || 'Debugger error');
            const entry: CdpDebugConsoleEntry = {
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
              stream: 'error',
              text: errText,
              timestamp: new Date().toLocaleTimeString(),
            };
            setCdpConsoleLogs((prev) => [...prev.slice(-300), entry]);
            setToast(errText);
            setTimeout(() => setToast(null), 3200);
          }
        } catch {
          // ignore malformed frames
        }
      };
    };

    void connectProjectWs();

    return () => {
      active = false;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (pingTimer) clearInterval(pingTimer);
      ws?.close();
      projectWsRef.current = null;
      setProjectWsStatus('disconnected');
    };
  }, [projectId, activeDebug?.id]);

  const activeFile = useMemo(
    () =>
      files.find((f) => f.id === activeFileId && f.file_type !== 'folder') ||
      files.find((f) => f.file_type !== 'folder') ||
      null,
    [files, activeFileId]
  );

  // Load binary asset preview URL when selecting binary files
  useEffect(() => {
    let revokedUrl: string | null = null;
    let cancelled = false;
    if (!activeFile || activeFile.file_type !== 'binary') {
      setBinaryPreviewUrl(null);
      return;
    }
    filesApi
      .fetchRawBlob(projectId, activeFile.id)
      .then((blob) => {
        if (cancelled) return;
        revokedUrl = URL.createObjectURL(blob);
        setBinaryPreviewUrl(revokedUrl);
      })
      .catch(() => {
        if (!cancelled) setBinaryPreviewUrl(null);
      });
    return () => {
      cancelled = true;
      if (revokedUrl) URL.revokeObjectURL(revokedUrl);
    };
  }, [projectId, activeFile?.id, activeFile?.file_type]);

  // Run syntax diagnostics on active text file when loaded or updated
  const refreshDiagnosticsForFile = async (file: ProjectFile, overrideContent?: string) => {
    if (file.file_type && file.file_type !== 'text') return;
    try {
      const res = await filesApi.diagnostics(projectId, {
        file_id: file.id,
        content: overrideContent ?? draftContents[file.id] ?? file.content,
      });
      setSyntaxDiagnostics((prev) => [
        ...prev.filter((d) => d.file_path !== file.path),
        ...res.diagnostics,
      ]);
    } catch {
      // non-fatal
    }
  };

  useEffect(() => {
    if (activeFile && (!activeFile.file_type || activeFile.file_type === 'text')) {
      void refreshDiagnosticsForFile(activeFile);
    }
  }, [activeFile?.id]);

  // Auto-scroll workspace terminal when output arrives
  useEffect(() => {
    if (bottomTab === 'terminal') {
      terminalEndRef.current?.scrollIntoView({ behavior: 'auto' });
    }
  }, [terminalEntries, bottomTab]);

  // Connect interactive sandboxed terminal WebSocket for non-viewers
  useEffect(() => {
    if (!projectId || !project || project.user_role === 'viewer') return;
    let active = true;
    let ws: WebSocket | null = null;

    const connectTerm = async () => {
      const token = await getAccessToken();
      if (!active || !token) return;
      ws = new WebSocket(
        `${WS_BASE_URL}/ws/projects/${projectId}/terminal?token=${encodeURIComponent(token)}`
      );
      terminalWsRef.current = ws;

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === 'ready' && msg.cwd) {
            setTerminalCwd(msg.cwd);
          } else if (msg.type === 'cwd' && msg.cwd) {
            setTerminalCwd(msg.cwd);
          } else if (msg.type === 'clear') {
            setTerminalEntries([]);
          } else if (msg.type === 'stdout' && msg.data) {
            const lines = String(msg.data).replace(/\r\n/g, '\n').split('\n');
            if (lines[lines.length - 1] === '') lines.pop();
            setTerminalEntries((prev) => [
              ...prev.slice(-400),
              ...lines.map((text, idx) => ({
                id: `${Date.now()}-${idx}-${Math.random().toString(36).slice(2, 6)}`,
                kind: 'stdout' as const,
                text,
              })),
            ]);
          } else if (msg.type === 'stderr' && msg.data) {
            const lines = String(msg.data).replace(/\r\n/g, '\n').split('\n');
            if (lines[lines.length - 1] === '') lines.pop();
            setTerminalEntries((prev) => [
              ...prev.slice(-400),
              ...lines.map((text, idx) => ({
                id: `${Date.now()}-${idx}-${Math.random().toString(36).slice(2, 6)}`,
                kind: 'stderr' as const,
                text,
              })),
            ]);
          } else if (msg.type === 'exit') {
            setTerminalRunning(false);
            if (msg.cwd) setTerminalCwd(msg.cwd);
            const code = msg.exit_code;
            const statusText = msg.stopped
              ? '[stopped] Process terminated by user.'
              : msg.timed_out
              ? `[timeout] Timed out (${Math.round(msg.duration_ms || 0)}ms).`
              : `Process exited with code ${code} (${Math.round(msg.duration_ms || 0)}ms)`;
            setTerminalEntries((prev) => [
              ...prev.slice(-400),
              {
                id: `${Date.now()}-exit`,
                kind: code === 0 ? 'info' : 'error',
                text: statusText,
              },
            ]);
            // Refresh Explorer quietly in case command (mkdir/touch/npm) changed files
            void filesApi.list(projectId).then(setFiles).catch(() => null);
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (terminalWsRef.current === ws) terminalWsRef.current = null;
        setTerminalRunning(false);
      };
    };

    void connectTerm();
    return () => {
      active = false;
      ws?.close();
      if (terminalWsRef.current === ws) terminalWsRef.current = null;
    };
  }, [projectId, project?.user_role]);

  useEffect(() => {
    if (activeFile && projectWsRef.current?.readyState === WebSocket.OPEN) {
      projectWsRef.current.send(
        JSON.stringify({ type: 'active_file', file_path: activeFile.path })
      );
    }
  }, [activeFile?.id]);

  const openFiles = useMemo(
    () =>
      openTabIds
        .map((id) => files.find((f) => f.id === id))
        .filter((f): f is ProjectFile => Boolean(f)),
    [openTabIds, files]
  );

  useEffect(() => {
    return () => {
      if (switchTimerRef.current) window.clearTimeout(switchTimerRef.current);
      if (debugStartTimerRef.current) window.clearTimeout(debugStartTimerRef.current);
    };
  }, []);

  const handleSelectFile = (file: ProjectFile) => {
    if (file.id !== activeFileId) {
      const name = file.path.split('/').pop() || file.path;
      setSwitchingFile(name);
      if (switchTimerRef.current) window.clearTimeout(switchTimerRef.current);
      switchTimerRef.current = window.setTimeout(() => {
        setSwitchingFile(null);
        switchTimerRef.current = null;
      }, 180);
    }
    setActiveFileId(file.id);
    if (!openTabIds.includes(file.id)) {
      setOpenTabIds((prev) => [...prev, file.id]);
    }
  };

  const handleCloseTab = (e: React.MouseEvent, fileId: string) => {
    e.stopPropagation();
    const next = openTabIds.filter((id) => id !== fileId);
    setOpenTabIds(next);
    if (activeFileId === fileId) {
      setActiveFileId(next[next.length - 1] || null);
    }
  };

  const handleSaveFile = async () => {
    if (!activeFile || project?.user_role === 'viewer') return;
    const content = draftContents[activeFile.id] ?? activeFile.content;
    setSaving(true);
    try {
      const updated = await filesApi.update(
        projectId,
        activeFile.id,
        content,
        `Updated ${activeFile.path}`,
        activeFile.revision
      );
      setFiles((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
      setDirtyFileIds((prev) => {
        const next = new Set(prev);
        next.delete(updated.id);
        return next;
      });
      const [proj, revList] = await Promise.all([
        projectsApi.get(projectId),
        filesApi.revisions(projectId),
      ]);
      setProject(proj);
      setRevisions(revList);
      await refreshDiagnosticsForFile(updated, content);
      if (activeDebug) {
        const chk = await debugApi.revisionStatus(activeDebug.id);
        setRevCheck(chk);
      }
      setToast(`Saved ${updated.path} (Rev ${updated.revision})`);
      setTimeout(() => setToast(null), 2600);
    } catch (err: any) {
      if (err?.response?.status === 409) {
        setToast(
          'Conflict: a newer revision was saved by a collaborator. Refreshing latest files...'
        );
        await loadWorkspace();
      } else {
        setToast(err?.response?.data?.detail || 'Failed to save file.');
      }
      setTimeout(() => setToast(null), 3500);
    } finally {
      setSaving(false);
    }
  };

  const shortcutActionsRef = useRef<{
    save: () => void;
    run: () => void;
    debugOrContinue: () => void;
    pause: () => void;
    stepOver: () => void;
    stepInto: () => void;
    stepOut: () => void;
    stopDebug: () => void;
  }>({
    save: () => {},
    run: () => {},
    debugOrContinue: () => {},
    pause: () => {},
    stepOver: () => {},
    stepInto: () => {},
    stepOut: () => {},
    stopDebug: () => {},
  });
  useEffect(() => {
    shortcutActionsRef.current = {
      save: () => {
        void handleSaveFile();
      },
      run: () => {
        if (!running && activeFile && !isViewer) {
          void handleRunCode();
        }
      },
      debugOrContinue: () => {
        if (cdpSession.active) {
          if (isDebugOwner && cdpSession.status === 'paused') {
            sendDebugWs({ type: 'continue' });
          }
        } else if (!isViewer && activeFile) {
          void handleStartCdpDebug();
        }
      },
      pause: () => {
        if (cdpSession.active && isDebugOwner && cdpSession.status === 'running') {
          sendDebugWs({ type: 'pause' });
        }
      },
      stepOver: () => {
        if (cdpSession.active && isDebugOwner && cdpSession.status === 'paused') {
          sendDebugWs({ type: 'step-over' });
        }
      },
      stepInto: () => {
        if (cdpSession.active && isDebugOwner && cdpSession.status === 'paused') {
          sendDebugWs({ type: 'step-into' });
        }
      },
      stepOut: () => {
        if (cdpSession.active && isDebugOwner && cdpSession.status === 'paused') {
          sendDebugWs({ type: 'step-out' });
        }
      },
      stopDebug: () => {
        if (cdpSession.active && isDebugOwner) {
          sendDebugWs({ type: 'stop-debug' });
        }
      },
    };
  });

  // IDE Keyboard shortcuts (Save, Run, Debug, Pause, Step Over/Into/Out, Stop)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        shortcutActionsRef.current.save();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault();
        shortcutActionsRef.current.run();
        return;
      }
      if (e.key === 'F5') {
        e.preventDefault();
        if (e.shiftKey) {
          shortcutActionsRef.current.stopDebug();
        } else {
          shortcutActionsRef.current.debugOrContinue();
        }
        return;
      }
      if (e.key === 'F6') {
        e.preventDefault();
        shortcutActionsRef.current.pause();
        return;
      }
      if (e.key === 'F10') {
        e.preventDefault();
        shortcutActionsRef.current.stepOver();
        return;
      }
      if (e.key === 'F11') {
        e.preventDefault();
        if (e.shiftKey) {
          shortcutActionsRef.current.stepOut();
        } else {
          shortcutActionsRef.current.stepInto();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const refreshRuntimeAndBuildInfo = async () => {
    try {
      const [st, bi, tok] = await Promise.all([
        runsApi.runtimeStatus().catch(() => null),
        runsApi.buildInfo(projectId).catch(() => null),
        getAccessToken().catch(() => null),
      ]);
      if (st) {
        dockerAvailableRef.current = st.docker_available;
        setDockerAvailable(st.docker_available);
        setCloudRuntimes(st.runtimes || []);
      }
      if (bi) {
        setBuildInfo(bi);
        if (!selectedEntryFile && bi.entry_points.length > 0) {
          setSelectedEntryFile(bi.entry_points[0].path);
        }
      }
      if (tok) setPreviewToken(tok);
    } catch {
      // ignore
    }
    if (getLocalAgentToken()) {
      try {
        const localRes = await localAgentApi.runtimes();
        setLocalConnected(true);
        setLocalRuntimes(localRes.runtimes || []);
        setLocalWorkspace(localRes.workspace_root || null);
        setLocalError(null);
      } catch (err: any) {
        setLocalConnected(false);
        setLocalError(err?.message || 'Local Agent disconnected.');
      }
    }
  };

  useEffect(() => {
    void refreshRuntimeAndBuildInfo();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, files.length]);

  useEffect(() => {
    if (activeFile) {
      const d = detectFileLanguage(activeFile.path);
      if (d.executable || d.previewable) {
        setSelectedEntryFile(activeFile.path);
      }
    }
  }, [activeFile?.id, activeFile?.path]);

  const handlePairLocalAgent = async (code: string) => {
    const res = await localAgentApi.pair(code);
    setLocalConnected(true);
    setLocalRuntimes(res.runtimes || []);
    setLocalWorkspace(res.workspace_root || null);
    setLocalError(null);
    setToast('Paired with CodeSync Local Agent.');
    setTimeout(() => setToast(null), 2800);
  };

  useEffect(() => {
    return () => {
      runWsRef.current?.close();
      runWsRef.current = null;
    };
  }, []);

  const appendOutputRun = (record: OutputRunRecord) => {
    setOutputRuns((prev) => [record, ...prev.slice(0, 29)]);
  };

  const handleRunCode = async () => {
    const targetPath =
      (activeFile && (detectFileLanguage(activeFile.path).executable || detectFileLanguage(activeFile.path).previewable)
        ? activeFile.path
        : selectedEntryFile) || activeFile?.path;
    if (!targetPath) return;

    const targetFile = files.find((f) => f.path === targetPath) || activeFile;
    if (targetFile?.file_type === 'binary') {
      const msg = `Cannot execute binary asset "${targetPath}".`;
      appendOutputRun({
        id: `${Date.now()}`,
        command: targetPath,
        status: 'blocked',
        exitCode: null,
        timestamp: new Date().toLocaleTimeString(),
        stdout: '',
        stderr: msg,
      });
      setToast(msg);
      setTimeout(() => setToast(null), 3200);
      setBottomTab('output');
      setBottomCollapsed(false);
      return;
    }

    const detected = detectFileLanguage(targetPath);
    if (!detected.executable && !detected.previewable) {
      const msg = detected.reason || 'This file cannot be executed.';
      appendOutputRun({
        id: `${Date.now()}`,
        command: targetPath,
        status: 'blocked',
        exitCode: null,
        timestamp: new Date().toLocaleTimeString(),
        stdout: '',
        stderr: msg,
        note: 'Execution blocked by file language validation.',
      });
      setToast(msg);
      setTimeout(() => setToast(null), 3200);
      setBottomTab('output');
      setBottomCollapsed(false);
      return;
    }

    if (activeFile && dirtyFileIds.has(activeFile.id)) {
      await handleSaveFile();
    }
    runWsRef.current?.close();
    runWsRef.current = null;

    const htmlFiles = files.filter(
      (f) => f.file_type !== 'folder' && (f.path.toLowerCase().endsWith('.html') || f.path.toLowerCase().endsWith('.htm'))
    );
    const targetBody = targetFile?.content || '';
    const isBrowserDomScript =
      (targetPath.toLowerCase().endsWith('.js') || targetPath.toLowerCase().endsWith('.mjs')) &&
      htmlFiles.length > 0 &&
      (/\b(document|window|localStorage|sessionStorage)\b|DOMContentLoaded/.test(targetBody) &&
        !/\b(require\(|process\.|module\.exports|__dirname|__filename)\b/.test(targetBody));

    if (detected.previewable || isBrowserDomScript) {
      const chosenHtml =
        targetPath.toLowerCase().endsWith('.html') || targetPath.toLowerCase().endsWith('.htm')
          ? targetPath
          : htmlFiles.find((f) => f.path.toLowerCase() === 'index.html')?.path || htmlFiles[0]?.path || null;
      const tok = await getAccessToken().catch(() => null);
      if (tok) setPreviewToken(tok);
      setPreviewHtmlPath(chosenHtml);
      setPreviewNonce((n) => n + 1);
      setBottomTab('preview');
      setBottomCollapsed(false);
      if (isBrowserDomScript && chosenHtml) {
        setToast(`Browser DOM script detected — opened Web Preview (${chosenHtml}).`);
        setTimeout(() => setToast(null), 3200);
      } else if (!chosenHtml) {
        setToast('Open or create an index.html file to preview web/React assets.');
        setTimeout(() => setToast(null), 3500);
      }
      return;
    }

    if (targetFile) {
      await refreshDiagnosticsForFile(targetFile);
    }
    setRunning(true);
    setBottomCollapsed(false);
    setBottomTab('output');
    const startedAt = new Date().toLocaleTimeString();

    if (executionMode === 'local') {
      if (!localConnected) {
        const msg = 'Local Execution requires a paired CodeSync Local Agent. Click Runtimes -> Pair in the toolbar.';
        setRunStatus('failed');
        appendOutputRun({
          id: `${Date.now()}`,
          command: `[local] ${targetPath}`,
          status: 'failed',
          exitCode: 1,
          timestamp: startedAt,
          stdout: '',
          stderr: msg,
        });
        setToast(msg);
        setTimeout(() => setToast(null), 3600);
        setRunning(false);
        return;
      }

      const localCmdMap: Record<string, string> = {
        python: `python "${targetPath}"`,
        javascript: `node "${targetPath}"`,
        typescript: `tsx "${targetPath}"`,
        java: `java "${targetPath}"`,
        c: `gcc "${targetPath}"`,
        cpp: `g++ "${targetPath}"`,
        go: `go run "${targetPath}"`,
        csharp: 'dotnet run',
        php: `php "${targetPath}"`,
        bash: `bash "${targetPath}"`,
      };
      const localCmd = localCmdMap[detected.language] || `${detected.language} "${targetPath}"`;
      setRunStatus('running');
      setTerminalEntries((prev) => [
        ...prev,
        { id: `${Date.now()}-lc`, kind: 'cmd', text: `[local] $ ${localCmd}` },
      ]);
      try {
        const textFiles = files
          .filter((f) => (f.file_type || 'text') === 'text')
          .map((f) => ({ path: f.path, content: f.content || '' }));
        await localAgentApi.syncFiles(textFiles);
        const res = await localAgentApi.execute(localCmd, 20);
        const stVal = res.timed_out ? 'timed_out' : res.exit_code === 0 ? 'completed' : 'failed';
        setRunStatus(stVal);
        appendOutputRun({
          id: `${Date.now()}`,
          command: `[local] ${localCmd}`,
          status: stVal,
          exitCode: res.exit_code,
          timestamp: startedAt,
          durationMs: res.duration_ms,
          stdout: res.stdout || '',
          stderr: res.stderr || '',
        });
        if (res.stdout) {
          setTerminalEntries((prev) => [...prev, { id: `${Date.now()}-lo`, kind: 'stdout', text: res.stdout.trimEnd() }]);
        }
        if (res.stderr) {
          setTerminalEntries((prev) => [...prev, { id: `${Date.now()}-le`, kind: 'stderr', text: res.stderr.trimEnd() }]);
        }
        setRuntimeDiagnostics(parseRuntimeDiagnostics(res.stderr || '', targetPath));
      } catch (err: any) {
        const msg = err?.message || 'Local Agent execution failed.';
        setRunStatus('failed');
        appendOutputRun({
          id: `${Date.now()}`,
          command: `[local] ${localCmd}`,
          status: 'failed',
          exitCode: -1,
          timestamp: startedAt,
          stdout: '',
          stderr: msg,
        });
      } finally {
        setRunning(false);
      }
      return;
    }

    // Cloud Execution Mode -> isolated multi-language runner
    setRunStatus('running');
    try {
      const res = await runsApi.execute(projectId, targetPath, 15);
      const stVal: OutputRunRecord['status'] =
        res.status === 'timed_out'
          ? 'timed_out'
          : res.status === 'stopped'
          ? 'stopped'
          : res.status === 'blocked'
          ? 'blocked'
          : res.exit_code === 0
          ? 'completed'
          : 'failed';
      setRunStatus(stVal === 'blocked' ? 'failed' : stVal);
      setTerminalEntries((prev) => [
        ...prev,
        { id: `${Date.now()}-cc`, kind: 'cmd', text: `${terminalCwd} $ ${res.command}` },
      ]);
      appendOutputRun({
        id: res.run_id || `${Date.now()}`,
        command: res.compile_command ? `${res.compile_command} && ${res.command}` : res.command,
        status: stVal,
        exitCode: res.exit_code,
        timestamp: startedAt,
        durationMs: res.duration_ms,
        stdout: res.stdout || '',
        stderr: res.stderr || '',
        note: res.status === 'runtime_missing' ? 'Runtime not installed on Cloud host.' : undefined,
      });
      if (res.stdout) {
        setTerminalEntries((prev) => [...prev, { id: `${Date.now()}-co`, kind: 'stdout', text: res.stdout.trimEnd() }]);
      }
      if (res.stderr) {
        setTerminalEntries((prev) => [...prev, { id: `${Date.now()}-ce`, kind: 'stderr', text: res.stderr.trimEnd() }]);
      }
      setRuntimeDiagnostics(
        res.diagnostics?.length ? res.diagnostics : parseRuntimeDiagnostics(res.stderr || '', targetPath)
      );
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Cloud execution failed.';
      setRunStatus('failed');
      appendOutputRun({
        id: `${Date.now()}`,
        command: targetPath,
        status: 'failed',
        exitCode: -1,
        timestamp: startedAt,
        stdout: '',
        stderr: msg,
      });
      setRuntimeDiagnostics(parseRuntimeDiagnostics(msg, targetPath));
    } finally {
      setRunning(false);
    }
  };

  const handleRunTerminalCommand = async (e: React.FormEvent) => {
    e.preventDefault();
    const cmd = terminalCmd.trim();
    if (!cmd || isViewer || terminalRunning) return;
    setTerminalCmd('');
    setTerminalHistory((prev) => [...prev.slice(-49), cmd]);
    setHistoryIdx(-1);

    if (cmd.toLowerCase() === 'clear') {
      setTerminalEntries([]);
      return;
    }

    setTerminalEntries((prev) => [
      ...prev.slice(-400),
      { id: `${Date.now()}-cmd`, kind: 'cmd', text: `${executionMode === 'local' ? '[local]' : terminalCwd} $ ${cmd}` },
    ]);
    setTerminalRunning(true);

    if (executionMode === 'local') {
      try {
        if (!localConnected) {
          throw new Error('Local Agent is disconnected. Pair it via Runtimes -> Pair first.');
        }
        const res = await localAgentApi.execute(cmd, 30);
        if (res.stdout) {
          setTerminalEntries((prev) => [...prev.slice(-400), { id: `${Date.now()}-out`, kind: 'stdout', text: res.stdout.trimEnd() }]);
        }
        if (res.stderr) {
          setTerminalEntries((prev) => [...prev.slice(-400), { id: `${Date.now()}-err`, kind: 'stderr', text: res.stderr.trimEnd() }]);
        }
        setTerminalEntries((prev) => [
          ...prev.slice(-400),
          { id: `${Date.now()}-exit`, kind: res.exit_code === 0 ? 'info' : 'error', text: `[local] exited with code ${res.exit_code}` },
        ]);
      } catch (err: any) {
        setTerminalEntries((prev) => [
          ...prev.slice(-400),
          { id: `${Date.now()}-err`, kind: 'error', text: err?.message || 'Local command failed.' },
        ]);
      } finally {
        setTerminalRunning(false);
      }
      return;
    }

    const ws = terminalWsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'exec', command: cmd, timeout_seconds: 60 }));
      return;
    }

    try {
      const res = await runsApi.execCommand(projectId, cmd);
      setTerminalCwd(res.cwd);
      if (res.stdout) {
        setTerminalEntries((prev) => [
          ...prev.slice(-400),
          { id: `${Date.now()}-out`, kind: 'stdout', text: res.stdout.trimEnd() },
        ]);
      }
      if (res.stderr) {
        setTerminalEntries((prev) => [
          ...prev.slice(-400),
          { id: `${Date.now()}-err`, kind: 'stderr', text: res.stderr.trimEnd() },
        ]);
      }
      setTerminalEntries((prev) => [
        ...prev.slice(-400),
        {
          id: `${Date.now()}-ex`,
          kind: res.exit_code === 0 ? 'info' : 'error',
          text: `Process exited with code ${res.exit_code} (${Math.round(res.duration_ms)}ms)`,
        },
      ]);
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Terminal command failed.';
      setTerminalEntries((prev) => [
        ...prev.slice(-400),
        { id: `${Date.now()}-f`, kind: 'error', text: msg },
      ]);
    } finally {
      setTerminalRunning(false);
    }
  };

  const handleStopTerminalCommand = async () => {
    const ws = terminalWsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'stop' }));
    } else {
      await runsApi.stopTerminal(projectId).catch(() => null);
      setTerminalRunning(false);
    }
  };

  const handleStopRun = async () => {
    if (!activeRun) return;
    try {
      const stopped = await runsApi.stop(activeRun.run_id);
      setActiveRun(stopped);
      setRunStatus(stopped.status);
    } finally {
      setRunning(false);
    }
  };

  const isJsFile = Boolean(
    activeFile &&
      (activeFile.path.toLowerCase().endsWith('.js') ||
        activeFile.path.toLowerCase().endsWith('.mjs') ||
        activeFile.path.toLowerCase().endsWith('.cjs'))
  );
  const isViewer = project?.user_role === 'viewer';
  const canInviteCollaborator =
    project?.user_role === 'owner' ||
    project?.user_role === 'admin' ||
    (project?.owner_id != null && project.owner_id === user?.id);
  const isDebugOwner = Boolean(
    !cdpSession.active || (cdpSession.owner_user_id && cdpSession.owner_user_id === user?.id)
  );

  const sendDebugWs = (payload: Record<string, unknown>) => {
    const ws = projectWsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      setToast('WebSocket connection is not ready yet.');
      setTimeout(() => setToast(null), 2600);
      return;
    }
    ws.send(JSON.stringify(payload));
  };

  const handleStartCdpDebug = async () => {
    if (!activeFile || isViewer) return;
    if (!isJsFile) {
      if (activeFile.path.toLowerCase().endsWith('.py')) {
        if (dirtyFileIds.has(activeFile.id)) {
          await handleSaveFile();
        }
        startNavigation();
        navigate(`/projects/${projectId}/debug`);
      } else {
        setToast('CDP debugging supports JavaScript (.js, .mjs, .cjs) files; Python (.py) opens the Python Debugger.');
        setTimeout(() => setToast(null), 3200);
      }
      return;
    }
    const ws = projectWsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      setToast('Unable to start debugging.');
      setTimeout(() => setToast(null), 2800);
      return;
    }
    setStartingDebug(true);
    if (debugStartTimerRef.current) window.clearTimeout(debugStartTimerRef.current);
    debugStartTimerRef.current = window.setTimeout(() => {
      setStartingDebug(false);
      debugStartTimerRef.current = null;
    }, 8000);
    if (dirtyFileIds.has(activeFile.id)) {
      await handleSaveFile();
    }
    setCdpConsoleLogs([]);
    setBottomTab('debug');
    setBottomCollapsed(false);

    const bpList: Array<{ file_path: string; line: number }> = [];
    for (const [fp, lines] of Object.entries(breakpointsByFile)) {
      for (const line of lines) {
        bpList.push({ file_path: fp, line });
      }
    }
    sendDebugWs({
      type: 'start-debug',
      entry_file: activeFile.path,
      breakpoints: bpList,
    });
  };

  const handleRestartCdpDebug = async () => {
    if (!cdpSession.active || !isDebugOwner) return;
    if (activeFile && dirtyFileIds.has(activeFile.id)) {
      await handleSaveFile();
    }
    setRestartingDebug(true);
    const bpList: Array<{ file_path: string; line: number }> = [];
    for (const [fp, lines] of Object.entries(breakpointsByFile)) {
      for (const line of lines) {
        bpList.push({ file_path: fp, line });
      }
    }
    sendDebugWs({
      type: 'restart-debug',
      entry_file: cdpSession.entry_file || activeFile?.path,
      breakpoints: bpList,
    });
  };

  const handleRefreshSourceView = () => {
    setRefreshingView(true);
    sendDebugWs({
      type: 'refresh-source-view',
      file_id: activeFile?.id,
      file_path: activeFile?.path,
    });
  };

  const handleDismissCodeChange = () => {
    setCodeChangeAlert(null);
    setCdpSession((prev) => ({ ...prev, notification_dismissed: true }));
    sendDebugWs({
      type: 'dismiss-code-change-notification',
      session_id: cdpSession.session_id,
    });
  };

  const handleToggleBreakpoint = (line: number) => {
    if (!activeFile) return;
    if (cdpSession.active && !isDebugOwner) {
      setToast(`Only ${cdpSession.owner_name || 'the session owner'} can edit breakpoints right now.`);
      setTimeout(() => setToast(null), 2800);
      return;
    }
    const cur = breakpointsByFile[activeFile.path] || [];
    const exists = cur.includes(line);
    const next = exists ? cur.filter((l) => l !== line) : [...cur, line].sort((a, b) => a - b);
    setBreakpointsByFile((prev) => ({ ...prev, [activeFile.path]: next }));
    if (cdpSession.active && isDebugOwner) {
      sendDebugWs({
        type: exists ? 'remove-breakpoint' : 'set-breakpoint',
        file_path: activeFile.path,
        line,
      });
    }
  };

  const handleSelectStackFrame = (frame: CdpCallFrame, index: number) => {
    if (!cdpSession.active || !isDebugOwner) return;
    const match = files.find((f) => f.path === frame.file_path);
    if (match) {
      setActiveFileId(match.id);
      if (!openTabIds.includes(match.id)) {
        setOpenTabIds((prev) => [...prev, match.id]);
      }
    }
    sendDebugWs({
      type: 'select-stack-frame',
      frame_id: frame.frame_id,
      frame_index: index,
    });
  };

  const handleCreateFile = async (path: string) => {
    const lower = path.toLowerCase();
    const initialBody = lower.endsWith('.json')
      ? '{}\n'
      : lower.endsWith('.md') || lower.endsWith('.mdx')
      ? `# ${path}\n`
      : lower.endsWith('.css') || lower.endsWith('.scss')
      ? `/* ${path} */\n`
      : lower.endsWith('.html')
      ? `<!doctype html>\n<html>\n  <body></body>\n</html>\n`
      : lower.endsWith('.js') ||
        lower.endsWith('.ts') ||
        lower.endsWith('.tsx') ||
        lower.endsWith('.jsx') ||
        lower.endsWith('.mjs') ||
        lower.endsWith('.cjs') ||
        lower.endsWith('.go') ||
        lower.endsWith('.java') ||
        lower.endsWith('.cpp')
      ? `// ${path}\n`
      : `# ${path}\n`;
    const created = await filesApi.create(projectId, path, initialBody);
    setFiles((prev) => (prev.some((f) => f.id === created.id) ? prev : [...prev, created]));
    setOpenTabIds((prev) => (prev.includes(created.id) ? prev : [...prev, created.id]));
    setActiveFileId(created.id);
    setToast(`Created ${created.path}`);
    setTimeout(() => setToast(null), 2200);
  };

  const handleCreateFolder = async (path: string) => {
    const created = await filesApi.createFolder(projectId, path);
    setFiles((prev) => (prev.some((f) => f.id === created.id) ? prev : [...prev, created]));
    setToast(`Created folder ${created.path}`);
    setTimeout(() => setToast(null), 2200);
  };

  const handleRefreshExplorer = async () => {
    setRefreshingExplorer(true);
    try {
      const [fileList, proj] = await Promise.all([
        filesApi.list(projectId),
        projectsApi.get(projectId),
      ]);
      setFiles(fileList);
      setProject(proj);
      const validIds = new Set(fileList.map((f) => f.id));
      setOpenTabIds((prev) => prev.filter((id) => validIds.has(id)));
    } finally {
      setRefreshingExplorer(false);
    }
  };

  const handleRenameFile = async (file: ProjectFile, newPath: string) => {
    await filesApi.rename(projectId, file.id, newPath);
    const refreshed = await filesApi.list(projectId);
    setFiles(refreshed);
    setToast(`Renamed to ${newPath}`);
    setTimeout(() => setToast(null), 2400);
  };

  const handleUploadFiles = async (fileList: FileList) => {
    const uploaded: ProjectFile[] = [];
    for (const f of Array.from(fileList)) {
      const saved = await filesApi.upload(projectId, f);
      uploaded.push(saved);
    }
    if (uploaded.length > 0) {
      const refreshed = await filesApi.list(projectId);
      setFiles(refreshed);
      const last = uploaded[uploaded.length - 1];
      setActiveFileId(last.id);
      setOpenTabIds((prev) => {
        const merged = new Set(prev);
        for (const u of uploaded) merged.add(u.id);
        return Array.from(merged);
      });
      setToast(`Uploaded ${uploaded.length} file${uploaded.length > 1 ? 's' : ''}.`);
      setTimeout(() => setToast(null), 2600);
    }
  };

  const handleToggleEditorTheme = () => {
    setEditorTheme((prev) => {
      const next = prev === 'terra-dark' ? 'terra-light' : 'terra-dark';
      window.localStorage.setItem('codesync.editorTheme', next);
      return next;
    });
  };

  const handleDeleteFile = async (file: ProjectFile) => {
    await filesApi.remove(projectId, file.id);
    const refreshed = await filesApi.list(projectId);
    setFiles(refreshed);
    const validIds = new Set(refreshed.map((f) => f.id));
    setOpenTabIds((prev) => {
      const next = prev.filter((id) => validIds.has(id));
      if (activeFileId && !validIds.has(activeFileId)) {
        const nextActive = next[next.length - 1] || refreshed.find((f) => f.file_type !== 'folder')?.id || null;
        setActiveFileId(nextActive);
      }
      return next;
    });
    setToast(`Deleted ${file.path}`);
    setTimeout(() => setToast(null), 2400);
  };

  const handleShareLink = () => {
    navigator.clipboard?.writeText(window.location.href);
    setToast('Workspace IDE URL copied to clipboard.');
    setTimeout(() => setToast(null), 2400);
  };

  const collaboratorFilesMap = useMemo(() => {
    const map: Record<string, string[]> = {};
    for (const p of presence) {
      if (p.active_file) {
        map[p.active_file] = [...(map[p.active_file] || []), p.initials];
      }
    }
    return map;
  }, [presence]);

  const combinedCollabs = useMemo(() => {
    const map = new Map<
      string,
      { name: string; role: string; online: boolean; activeFile: string }
    >();
    for (const c of project?.collaborators || []) {
      map.set(c.name, {
        name: c.name,
        role: c.role,
        online: false,
        activeFile: activeFile?.path || 'src/app.py',
      });
    }
    for (const p of presence) {
      const existing = map.get(p.name);
      map.set(p.name, {
        name: p.name,
        role: existing?.role || 'editor',
        online: true,
        activeFile: p.active_file || 'src/app.py',
      });
    }
    return Array.from(map.values());
  }, [project?.collaborators, presence, activeFile?.path]);

  return (
    <div className="h-screen flex flex-col bg-[#FAF6F0] text-[#242821] overflow-hidden">
      {/* Top IDE Header */}
      <header className="relative h-[64px] px-3 sm:px-4 bg-[#FAF6F0] border-b border-[#E6DED1] flex items-center justify-between gap-3 shrink-0">
        {/* Left Section: Logo + Project/Workspace + Active File Breadcrumb */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => setMobileExplorerOpen((v) => !v)}
            className="md:hidden h-8 px-2.5 rounded-[8px] border border-[#E6DED1] bg-white text-[11.5px] font-medium text-[#242821] cursor-pointer shrink-0"
          >
            Files
          </button>

          <Link to="/dashboard" className="no-underline shrink-0">
            <CodeSyncLogo size={30} subtitle="CLOUD IDE" />
          </Link>

          <div className="hidden md:flex items-center gap-1.5 text-[12.5px] text-[#6F7169] min-w-0">
            <Link to="/dashboard" className="hover:text-[#242821] whitespace-nowrap">
              My Projects
            </Link>
            <span>/</span>
            <span className="font-semibold text-[#242821] truncate max-w-[140px]">
              {project?.name || 'Project'}
            </span>
            {project && (
              <span className="ml-0.5 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-[#EFEAE0] border border-[#E6DED1] text-[10px] capitalize shrink-0">
                {project.visibility === 'private' ? (
                  <Lock size={9} />
                ) : (
                  <Users size={9} />
                )}
                {project.visibility}
              </span>
            )}
            {activeFile && (
              <span className="hidden 2xl:inline-flex items-center gap-1.5 ml-1 pl-2 border-l border-[#E6DED1] font-mono-code text-[11.5px] text-[#4E5149] truncate max-w-[180px]">
                {activeFile.path}
              </span>
            )}
          </div>
        </div>

        {/* Center Section: Collaboration/File Group + Runtime & Cloud/Local Group */}
        <div className="hidden lg:flex items-center gap-2.5 shrink-0">
          <div className="inline-flex items-center gap-1 p-1 rounded-[10px] bg-[#EFEAE0]/80 border border-[#E6DED1]">
            {canInviteCollaborator && (
              <SecondaryButton
                type="button"
                onClick={() => setInviteOpen(true)}
                title="Invite Collaborator"
                className="!h-8 !px-2.5 !py-0 !text-[12px] !rounded-[8px]"
              >
                <UserPlus size={13} />
                <span className="hidden xl:inline">Invite Collaborator</span>
              </SecondaryButton>
            )}

            <SecondaryButton
              type="button"
              onClick={handleShareLink}
              title="Share Project Link"
              className="!h-8 !px-2.5 !py-0 !text-[12px] !rounded-[8px]"
            >
              <Share2 size={13} />
              <span className="hidden xl:inline">Share</span>
            </SecondaryButton>

            <SecondaryButton
              type="button"
              onClick={handleSaveFile}
              loading={saving}
              loadingText="Saving..."
              disabled={!activeFile}
              title="Save File (Ctrl+S)"
              className="!h-8 !px-2.5 !py-0 !text-[12px] !rounded-[8px]"
            >
              <Save size={13} />
              <span>Save</span>
            </SecondaryButton>
          </div>

          <div className="inline-flex items-center gap-1 p-1 rounded-[10px] bg-[#EFEAE0]/80 border border-[#E6DED1]">
            <ExecutionModeControls
              mode={executionMode}
              onModeChange={setExecutionMode}
              cloudRuntimes={cloudRuntimes}
              dockerAvailable={dockerAvailable}
              localConnected={localConnected}
              localRuntimes={localRuntimes}
              localWorkspace={localWorkspace}
              localError={localError}
              onPairLocalAgent={handlePairLocalAgent}
              onRefreshRuntimes={refreshRuntimeAndBuildInfo}
              buildInfo={buildInfo}
              selectedEntryFile={selectedEntryFile}
              onSelectEntryFile={setSelectedEntryFile}
            />
          </div>
        </div>

        {/* Right Section: Run, Start Debugging, Avatar, Theme, Settings & Responsive Overflow */}
        <div className="flex items-center gap-2 shrink-0">
          <div className="inline-flex items-center gap-1.5">
            <SecondaryButton
              type="button"
              onClick={handleRunCode}
              disabled={running || !activeFile || project?.user_role === 'viewer'}
              aria-busy={running || undefined}
              title="Run Active File"
              className="!h-8 !px-3 !py-0 !text-[12px] !rounded-[9px]"
            >
              <ButtonLoader
                loading={running}
                loadingText={runStatus === 'running' ? 'Running...' : 'Starting...'}
                icon={<Play size={13} className="text-[#4A7C59]" />}
                spinnerSize={13}
              >
                Run
              </ButtonLoader>
            </SecondaryButton>

            {running && activeRun && (
              <SecondaryButton
                type="button"
                onClick={handleStopRun}
                title="Stop Execution"
                className="!h-8 !px-2.5 !py-0 !text-[12px] !rounded-[9px] !text-[#C84C45] !border-[#F4C7C3]"
              >
                <Square size={11} />
                <span>Stop</span>
              </SecondaryButton>
            )}

            <PrimaryButton
              type="button"
              onClick={handleStartCdpDebug}
              loading={startingDebug}
              loadingText="Init..."
              disabled={cdpSession.active || isViewer || !activeFile}
              title={isJsFile ? 'Start Node.js CDP Debugging in Docker' : 'Start Debugging'}
              className="!h-8 !px-3 !py-0 !text-[12px] !rounded-[9px]"
            >
              <Bug size={13} />
              <span className="hidden sm:inline">
                {cdpSession.active ? 'Debugging' : 'Start Debugging'}
              </span>
            </PrimaryButton>
          </div>

          {cdpSession.active && (
            <div className="hidden md:inline-flex items-center gap-0.5 px-1 py-0.5 rounded-[9px] bg-white border border-[#E6DED1]">
              <button
                type="button"
                title="Continue"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'continue' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#4A7C59] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <Play size={12} />
              </button>
              <button
                type="button"
                title="Pause"
                disabled={!isDebugOwner || cdpSession.status !== 'running'}
                onClick={() => sendDebugWs({ type: 'pause' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#B58C49] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <Pause size={12} />
              </button>
              <button
                type="button"
                title="Step Over"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'step-over' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#242821] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <CornerDownRight size={12} />
              </button>
              <button
                type="button"
                title="Step Into"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'step-into' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#242821] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <ArrowDownToLine size={12} />
              </button>
              <button
                type="button"
                title="Step Out"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'step-out' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#242821] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <ArrowUpFromLine size={12} />
              </button>
              <button
                type="button"
                title="Stop Debugging"
                disabled={!isDebugOwner}
                onClick={() => sendDebugWs({ type: 'stop-debug' })}
                className="p-1 rounded hover:bg-[#FDECEB] text-[#C84C45] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <Square size={11} />
              </button>
            </div>
          )}

          <div className="hidden sm:flex items-center gap-1.5 pl-1 border-l border-[#E6DED1]">
            <button
              type="button"
              onClick={() => setExplorerCollapsed((v) => !v)}
              title={explorerCollapsed ? 'Show Explorer' : 'Collapse Explorer'}
              className={`hidden md:inline-flex h-8 w-8 items-center justify-center rounded-[8px] border cursor-pointer ${
                !explorerCollapsed
                  ? 'border-[#CFE2D4] bg-[#EEF5F0] text-[#3B6447]'
                  : 'border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149]'
              }`}
            >
              <PanelLeft size={14} />
            </button>

            <button
              type="button"
              onClick={() => setGitDrawerOpen((v) => !v)}
              title={`Source Control (${gitBranchName || project?.github_branch || 'main'})`}
              className={`relative inline-flex h-8 items-center gap-1.5 px-2.5 rounded-[8px] border text-[12px] font-medium cursor-pointer ${
                gitDrawerOpen
                  ? 'border-[#CFE2D4] bg-[#EEF5F0] text-[#3B6447]'
                  : 'border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149]'
              }`}
            >
              <GitBranch size={13} />
              <span className="hidden xl:inline font-mono-code max-w-[90px] truncate">
                {gitBranchName || project?.github_branch || 'Git'}
              </span>
              {gitChangedCount > 0 && (
                <span className="px-1.5 py-0.2 rounded-full bg-[#4A7C59] text-white text-[10px] font-mono-code leading-tight">
                  {gitChangedCount}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setRightPanelCollapsed((v) => !v)}
              title={rightPanelCollapsed ? 'Show Collaborators & AI Panel' : 'Collapse Right Panel'}
              className={`hidden lg:inline-flex h-8 w-8 items-center justify-center rounded-[8px] border cursor-pointer ${
                !rightPanelCollapsed
                  ? 'border-[#CFE2D4] bg-[#EEF5F0] text-[#3B6447]'
                  : 'border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149]'
              }`}
            >
              <PanelRight size={14} />
            </button>

            <button
              type="button"
              onClick={handleToggleEditorTheme}
              title={
                editorTheme === 'terra-dark'
                  ? 'Switch editor to Terra Light'
                  : 'Switch editor to Terra Dark'
              }
              className="h-8 w-8 inline-flex items-center justify-center rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149] cursor-pointer"
            >
              {editorTheme === 'terra-dark' ? <Sun size={14} /> : <Moon size={14} />}
            </button>

            <button
              type="button"
              onClick={() => setShortcutsOpen(true)}
              title="Keyboard Shortcuts"
              className="hidden xl:inline-flex h-8 w-8 items-center justify-center rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149] cursor-pointer"
            >
              <Keyboard size={14} />
            </button>

            <Link
              to="/settings"
              title="Workspace Settings"
              className="hidden xl:inline-flex h-8 w-8 items-center justify-center rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149]"
            >
              <Settings size={14} />
            </Link>

            <Avatar name={displayName} size="sm" status="Online" />
          </div>

          <button
            type="button"
            onClick={() => setMobileInspectorOpen((v) => !v)}
            title="Toggle Collaborators & AI Panel"
            className="lg:hidden h-8 w-8 inline-flex items-center justify-center rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149] cursor-pointer"
          >
            <PanelRight size={14} />
          </button>

          {/* Compact Overflow Menu for smaller viewports */}
          <div className="relative lg:hidden">
            <button
              type="button"
              onClick={() => setHeaderOverflowOpen((v) => !v)}
              title="Workspace Actions"
              aria-label="More workspace actions"
              className="h-8 w-8 inline-flex items-center justify-center rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149] cursor-pointer"
            >
              <MoreHorizontal size={15} />
            </button>

            {headerOverflowOpen && (
              <div className="absolute right-0 top-10 z-50 w-56 rounded-[12px] bg-white border border-[#E6DED1] shadow-lg p-2 space-y-1.5">
                <button
                  type="button"
                  disabled={!activeFile || saving}
                  onClick={() => {
                    setHeaderOverflowOpen(false);
                    void handleSaveFile();
                  }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-[8px] text-[12px] text-[#242821] hover:bg-[#F5F1EA] cursor-pointer"
                >
                  <Save size={13} /> Save File
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setHeaderOverflowOpen(false);
                    handleShareLink();
                  }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-[8px] text-[12px] text-[#242821] hover:bg-[#F5F1EA] cursor-pointer"
                >
                  <Share2 size={13} /> Share Project
                </button>
                {canInviteCollaborator && (
                  <button
                    type="button"
                    onClick={() => {
                      setHeaderOverflowOpen(false);
                      setInviteOpen(true);
                    }}
                    className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-[8px] text-[12px] text-[#242821] hover:bg-[#F5F1EA] cursor-pointer"
                  >
                    <UserPlus size={13} /> Invite Collaborator
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setHeaderOverflowOpen(false);
                    setShortcutsOpen(true);
                  }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-[8px] text-[12px] text-[#242821] hover:bg-[#F5F1EA] cursor-pointer"
                >
                  <Keyboard size={13} /> Keyboard Shortcuts
                </button>
                <Link
                  to="/settings"
                  onClick={() => setHeaderOverflowOpen(false)}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-[8px] text-[12px] text-[#242821] hover:bg-[#F5F1EA]"
                >
                  <Settings size={13} /> Settings
                </Link>
                <div className="pt-1 border-t border-[#EDE6DA]">
                  <ExecutionModeControls
                    mode={executionMode}
                    onModeChange={setExecutionMode}
                    cloudRuntimes={cloudRuntimes}
                    dockerAvailable={dockerAvailable}
                    localConnected={localConnected}
                    localRuntimes={localRuntimes}
                    localWorkspace={localWorkspace}
                    localError={localError}
                    onPairLocalAgent={handlePairLocalAgent}
                    onRefreshRuntimes={refreshRuntimeAndBuildInfo}
                    buildInfo={buildInfo}
                    selectedEntryFile={selectedEntryFile}
                    onSelectEntryFile={setSelectedEntryFile}
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </header>

      {(!isOnline || projectWsStatus === 'reconnecting' || wsSyncStatus === 'disconnected') && (
        <div
          role="status"
          className="px-4 py-1.5 bg-[#FCF4E1] border-b border-[#EAD7A7] text-[12px] text-[#8E6826] flex items-center justify-between gap-3 shrink-0"
        >
          <span className="inline-flex items-center gap-2">
            <WifiOff size={13} className="shrink-0" />
            <span>
              {!isOnline
                ? 'You are offline — edits are preserved in Yjs and will auto-merge when connection returns.'
                : 'Reconnecting to live collaboration channel — CRDT edits will merge automatically.'}
            </span>
          </span>
          <span className="font-mono-code text-[11px] uppercase tracking-wider">
            {!isOnline ? 'Offline' : 'Reconnecting'}
          </span>
        </div>
      )}

      {toast && (
        <div className="px-4 py-1.5 bg-[#E5F3E9] border-b border-[#CBEAD2] text-[12px] text-[#2F6340] flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 size={13} /> {toast}
          </span>
          <button
            type="button"
            onClick={() => setToast(null)}
            className="text-xs cursor-pointer"
          >
            ✕
          </button>
        </div>
      )}

      {/* Workspace Loading / Error Banner */}
      {workspaceError && (
        <ErrorState
          message={workspaceError}
          onRetry={loadWorkspace}
          className="mx-3 mt-2 shrink-0"
        />
      )}

      {/* Main 3-Pane IDE Body */}
      <div className="flex-1 flex min-h-0 overflow-hidden relative">
        {workspaceLoading && files.length === 0 && (
          <CodeSyncLoader
            fullscreen={false}
            dark={editorTheme === 'terra-dark'}
            message={CODESYNC_LOADING_MESSAGES.project}
            subtitle="Connecting your workspace and synchronizing shared documents..."
            className="absolute inset-0 z-30 min-h-0 h-full backdrop-blur-[1px]"
          />
        )}
        {/* Left Explorer */}
        <div
          style={
            !mobileExplorerOpen && !explorerCollapsed
              ? { width: `${explorerWidth}px` }
              : undefined
          }
          className={`${
            mobileExplorerOpen
              ? 'fixed inset-y-[52px] left-0 z-40 w-[248px] shadow-xl'
              : explorerCollapsed
              ? 'hidden'
              : 'hidden md:block'
          } shrink-0 h-full`}
        >
          <ProjectExplorer
            projectName={project?.name || 'Workspace'}
            files={files}
            activeFileId={activeFile?.id || null}
            dirtyFileIds={dirtyFileIds}
            collaboratorFiles={collaboratorFilesMap}
            loading={workspaceLoading}
            refreshing={refreshingExplorer}
            onSelectFile={(f) => {
              handleSelectFile(f);
              setMobileExplorerOpen(false);
            }}
            onCreateFile={handleCreateFile}
            onCreateFolder={handleCreateFolder}
            onUploadFiles={handleUploadFiles}
            onRenameFile={handleRenameFile}
            onDeleteFile={handleDeleteFile}
            onRefresh={() => void handleRefreshExplorer()}
            readOnly={project?.user_role === 'viewer'}
          />
        </div>

        {/* Left Explorer Resizer */}
        {!explorerCollapsed && (
          <div
            title="Drag to resize Explorer"
            onMouseDown={(e) => {
              e.preventDefault();
              const startX = e.clientX;
              const startW = explorerWidth;
              const onMove = (mv: MouseEvent) => {
                setExplorerWidth(Math.max(180, Math.min(340, startW + (mv.clientX - startX))));
              };
              const onUp = () => {
                window.removeEventListener('mousemove', onMove);
                window.removeEventListener('mouseup', onUp);
              };
              window.addEventListener('mousemove', onMove);
              window.addEventListener('mouseup', onUp);
            }}
            className="hidden md:block w-1 cursor-col-resize bg-transparent hover:bg-[#4A7C59]/60 transition-colors shrink-0"
          />
        )}

        {/* Center Editor & Terminal */}
        <main
          className={`flex-1 flex flex-col min-w-0 ${
            editorTheme === 'terra-dark' ? 'bg-[#111714]' : 'bg-white'
          }`}
        >
          {/* Active File Breadcrumb Strip */}
          {activeFile && (
            <div className="h-[28px] px-3 bg-[#141C18] border-b border-[#223029] flex items-center justify-between text-[11px] font-mono-code text-[#9AB0A2] shrink-0">
              <div className="flex items-center gap-1.5 min-w-0 truncate">
                <span className="text-[#6F8578]">{project?.name || 'workspace'}</span>
                <span className="text-[#4F6357]">/</span>
                <span className="text-[#E4EBE6] truncate">{activeFile.path}</span>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    wsSyncStatus === 'connected'
                      ? 'bg-[#4A7C59]'
                      : wsSyncStatus === 'connecting'
                      ? 'bg-[#B58C49]'
                      : 'bg-[#C84C45]'
                  }`}
                />
                <span className="text-[10.5px] text-[#8FA195]">
                  {dirtyFileIds.has(activeFile.id)
                    ? 'Unsaved edits'
                    : wsSyncStatus === 'connected'
                    ? 'All changes synced'
                    : wsSyncStatus}
                </span>
              </div>
            </div>
          )}
          {/* Editor File Tabs */}
          <div className="h-[38px] bg-[#18201C] border-b border-[#26332C] flex items-center justify-between px-2 overflow-x-auto shrink-0">
            <div className="flex items-center gap-1 min-w-0">
              {openFiles.map((file) => {
                const isActive = file.id === activeFile?.id;
                const isDirty = dirtyFileIds.has(file.id);
                return (
                  <div
                    key={file.id}
                    onClick={() => setActiveFileId(file.id)}
                    className={`group flex items-center gap-2 px-3 py-1.5 rounded-t-[8px] text-[12px] font-mono-code cursor-pointer border-b-2 transition-colors ${
                      isActive
                        ? 'bg-[#111714] text-[#E4EBE6] border-[#78A886]'
                        : 'text-[#8FA195] border-transparent hover:bg-[#1E2923] hover:text-[#D1DDD5]'
                    }`}
                  >
                    <span className="truncate max-w-[140px]">
                      {file.path.split('/').pop()}
                    </span>
                    {isDirty && (
                      <span className="w-1.5 h-1.5 rounded-full bg-[#D8B579]" />
                    )}
                    <button
                      type="button"
                      onClick={(e) => handleCloseTab(e, file.id)}
                      className="opacity-60 hover:opacity-100 cursor-pointer"
                    >
                      <X size={12} />
                    </button>
                  </div>
                );
              })}
            </div>

            <div className="flex items-center gap-2 shrink-0 pr-2">
              <span className="px-2 py-0.5 rounded bg-[#223029] border border-[#2E4137] font-mono-code text-[11px] text-[#A4C3AE]">
                Rev: {activeFile?.revision ?? project?.current_revision ?? 1}
              </span>
            </div>
          </div>

          {/* Revision Divergence Warning Sub-bar */}
          {activeDebug && revCheck?.is_stale && (
            <div className="px-3.5 py-2 bg-[#2B2416] border-b border-[#634C22] text-[#F4D594] text-[12px] flex items-center justify-between gap-3 flex-wrap shrink-0">
              <span className="inline-flex items-center gap-2">
                <AlertTriangle size={14} className="text-[#E2B259] shrink-0" />
                <span>
                  Debug session <strong>{activeDebug.session_code}</strong> is
                  running Rev {revCheck.session_revision}, while shared source is
                  at Rev {revCheck.current_revision}.
                </span>
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => navigate(`/projects/${projectId}/changes`)}
                  className="px-2.5 py-1 rounded bg-[#3C321E] hover:bg-[#4C3F27] text-[#FCE3AE] text-[11.5px] font-medium cursor-pointer"
                >
                  Inspect Changes
                </button>
              </div>
            </div>
          )}

          {/* Phase 7: Collaborative Code-Change Awareness Banner */}
          {cdpSession.active &&
            isDebugOwner &&
            !cdpSession.notification_dismissed &&
            (codeChangeAlert || cdpSession.is_stale) && (
              <CodeChangeBanner
                filePath={
                  codeChangeAlert?.file_path ||
                  cdpSession.changed_files?.[cdpSession.changed_files.length - 1]?.file_path ||
                  cdpSession.entry_file ||
                  activeFile?.path ||
                  'source file'
                }
                modifiedBy={
                  codeChangeAlert?.modified_by ||
                  cdpSession.changed_files?.[cdpSession.changed_files.length - 1]?.modified_by
                }
                changedLineRange={
                  codeChangeAlert?.changed_line_range ||
                  cdpSession.changed_files?.[cdpSession.changed_files.length - 1]
                    ?.changed_line_range
                }
                restarting={restartingDebug}
                refreshing={refreshingView}
                canRestart={isDebugOwner}
                onRestartDebugging={handleRestartCdpDebug}
                onRefreshView={handleRefreshSourceView}
                onDismiss={handleDismissCodeChange}
              />
            )}

          {/* Monaco Collaborative Editor / Binary Asset Preview */}
          <div className="flex-1 min-h-0 relative">
            {switchingFile && !workspaceLoading && (
              <EditorLoading
                message={`Opening ${switchingFile}...`}
                dark={editorTheme === 'terra-dark'}
              />
            )}
            {activeFile ? (
              activeFile.file_type === 'binary' ? (
                <div className="h-full flex flex-col items-center justify-center p-6 text-center bg-[#FAF6F0] text-[#242821] overflow-auto">
                  {activeFile.mime_type?.startsWith('image/') && binaryPreviewUrl ? (
                    <img
                      src={binaryPreviewUrl}
                      alt={activeFile.path}
                      className="max-h-[320px] max-w-full rounded-[12px] border border-[#E6DED1] bg-white p-2 shadow-sm object-contain"
                    />
                  ) : (
                    <div className="px-6 py-8 rounded-[14px] bg-white border border-[#E6DED1] shadow-xs max-w-[380px]">
                      <div className="text-[14px] font-semibold">Binary Asset</div>
                      <p className="mt-1 text-[12px] text-[#6F7169] font-mono-code break-all">
                        {activeFile.path}
                      </p>
                    </div>
                  )}
                  <div className="mt-3 text-[12px] text-[#6F7169] font-mono-code">
                    {activeFile.path} •{' '}
                    {activeFile.file_size
                      ? `${(activeFile.file_size / 1024).toFixed(1)} KB`
                      : 'Asset'}{' '}
                    • {activeFile.mime_type || 'binary'}
                  </div>
                </div>
              ) : (
                <CollaborativeCodeEditor
                  projectId={projectId}
                  fileId={activeFile.id}
                  initialContent={
                    draftContents[activeFile.id] ?? activeFile.content
                  }
                  language={detectFileLanguage(activeFile.path).monacoLanguage || activeFile.language}
                  userName={displayName}
                  themeMode={editorTheme}
                  readOnly={project?.user_role === 'viewer'}
                  enableYjs={true}
                  breakpoints={breakpointsByFile[activeFile.path] || []}
                  jumpToLine={jumpToLine}
                  markers={[...syntaxDiagnostics, ...runtimeDiagnostics].filter(
                    (d) => d.file_path === activeFile.path
                  )}
                  activeLine={
                    cdpSession.active &&
                    cdpSession.status === 'paused' &&
                    cdpSession.current_file === activeFile.path
                      ? cdpSession.current_line ?? null
                      : null
                  }
                  onToggleBreakpoint={handleToggleBreakpoint}
                  onContentChange={(nextVal) => {
                    setDraftContents((prev) => ({
                      ...prev,
                      [activeFile.id]: nextVal,
                    }));
                    if (nextVal !== activeFile.content) {
                      setDirtyFileIds((prev) => new Set(prev).add(activeFile.id));
                    }
                  }}
                  onCursorChange={(line, column) =>
                    setCursorPos({ line, column })
                  }
                  onSyncStatusChange={setWsSyncStatus}
                />
              )
            ) : (
              <div className="h-full flex items-center justify-center text-[#8FA195] text-[13px]">
                Select or create a file from the Explorer to start coding.
              </div>
            )}
          </div>

          {/* Editor Status Bar */}
          <div className="h-[26px] px-3 bg-[#18201C] border-t border-[#26332C] flex items-center justify-between text-[11px] font-mono-code text-[#8FA195] shrink-0">
            <div className="flex items-center gap-3">
              <span>• {project?.programming_language || 'Python'}</span>
              <span>UTF-8</span>
              <span>Spaces: 4</span>
              <span>
                Ln {cursorPos.line}, Col {cursorPos.column}
              </span>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-[#78A886]">Yjs CRDT: {wsSyncStatus}</span>
            </div>
          </div>

          {/* Resizable Bottom Terminal, Output, Problems & Debug Console Panel */}
          <section
            style={{
              height: bottomCollapsed
                ? '36px'
                : bottomExpanded
                ? '380px'
                : `${bottomPanelHeight}px`,
            }}
            className="bg-[#0E1411] border-t border-[#26332C] flex flex-col shrink-0 transition-[height] duration-150"
          >
            {/* Drag resize handle */}
            {!bottomCollapsed && !bottomExpanded && (
              <div
                title="Drag to resize panel"
                onMouseDown={(e) => {
                  e.preventDefault();
                  const startY = e.clientY;
                  const startH = bottomPanelHeight;
                  const onMove = (mv: MouseEvent) => {
                    const delta = startY - mv.clientY;
                    setBottomPanelHeight(Math.max(120, Math.min(440, startH + delta)));
                  };
                  const onUp = () => {
                    window.removeEventListener('mousemove', onMove);
                    window.removeEventListener('mouseup', onUp);
                  };
                  window.addEventListener('mousemove', onMove);
                  window.addEventListener('mouseup', onUp);
                }}
                className="h-1 w-full cursor-row-resize hover:bg-[#4A7C59]/60 transition-colors shrink-0"
              />
            )}

            <div className="h-[34px] px-3 bg-[#141C18] border-b border-[#223029] flex items-center justify-between shrink-0">
              <div className="flex items-center gap-1">
                {[
                  { id: 'terminal' as const, label: 'Terminal' },
                  { id: 'output' as const, label: `Output (${outputRuns.length})` },
                  {
                    id: 'problems' as const,
                    label: `Problems (${syntaxDiagnostics.length + runtimeDiagnostics.length + cdpConsoleLogs.filter((l) => l.stream === 'error' || l.stream === 'stderr').length})`,
                  },
                  { id: 'debug' as const, label: 'Debug Console' },
                  { id: 'preview' as const, label: 'Preview' },
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => {
                      setBottomTab(t.id);
                      setBottomCollapsed(false);
                    }}
                    className={`px-2.5 py-1 rounded text-[11.5px] font-medium inline-flex items-center gap-1.5 cursor-pointer ${
                      bottomTab === t.id && !bottomCollapsed
                        ? 'bg-[#223029] text-[#E4EBE6]'
                        : 'text-[#8FA195] hover:text-[#D1DDD5]'
                    }`}
                  >
                    {t.id === 'terminal' && <TerminalIcon size={12} />}
                    {t.label}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-1.5">
                {terminalRunning && (
                  <button
                    type="button"
                    onClick={() => void handleStopTerminalCommand()}
                    title="Stop Running Process"
                    className="px-2 py-0.5 rounded bg-[#462121] hover:bg-[#5E2C2C] text-[#F28B82] text-[10.5px] font-medium inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Square size={10} /> Stop
                  </button>
                )}
                {cdpSession.active && (
                  <span
                    className={`px-2 py-0.5 rounded text-[10.5px] font-mono-code uppercase ${
                      cdpSession.status === 'paused'
                        ? 'bg-[#3C321E] text-[#F4D594]'
                        : cdpSession.status === 'error'
                        ? 'bg-[#462121] text-[#F28B82]'
                        : cdpSession.status === 'running'
                        ? 'bg-[#1F3A2A] text-[#8CC9A2]'
                        : 'bg-[#223029] text-[#A4C3AE]'
                    }`}
                  >
                    DBG: {cdpSession.status}
                  </span>
                )}
                {runStatus && (
                  <span className="px-2 py-0.5 rounded bg-[#223029] text-[10.5px] font-mono-code text-[#A4C3AE] uppercase">
                    RUN: {runStatus}
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => {
                    if (bottomTab === 'debug') setCdpConsoleLogs([]);
                    else if (bottomTab === 'output') setOutputRuns([]);
                    else if (bottomTab === 'problems') {
                      setSyntaxDiagnostics([]);
                      setRuntimeDiagnostics([]);
                    } else setTerminalEntries([]);
                  }}
                  title={`Clear ${bottomTab}`}
                  aria-label="Clear active panel"
                  className="p-1 rounded text-[#8FA195] hover:text-white cursor-pointer"
                >
                  <Trash2 size={13} />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setBottomExpanded((v) => !v);
                    setBottomCollapsed(false);
                  }}
                  title={bottomExpanded ? 'Restore Panel Size' : 'Expand Panel'}
                  aria-label={bottomExpanded ? 'Restore Panel Size' : 'Expand Panel'}
                  className="p-1 rounded text-[#8FA195] hover:text-white cursor-pointer"
                >
                  {bottomExpanded ? <Minimize2 size={12} /> : <Maximize2 size={12} />}
                </button>
                <button
                  type="button"
                  onClick={() => setBottomCollapsed((v) => !v)}
                  title={bottomCollapsed ? 'Show Panel' : 'Collapse Panel'}
                  aria-label={bottomCollapsed ? 'Show Panel' : 'Collapse Panel'}
                  className="p-1 rounded text-[#8FA195] hover:text-white cursor-pointer"
                >
                  {bottomCollapsed ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                </button>
              </div>
            </div>

            {!bottomCollapsed && (
            <div className="flex-1 min-h-0 flex flex-col">
              <div className="flex-1 p-3 overflow-y-auto ide-dark-scroll font-mono-code text-[12px] text-[#D7E2DA] space-y-1">
              {bottomTab === 'problems' ? (
                (() => {
                  const combined = [
                    ...syntaxDiagnostics,
                    ...runtimeDiagnostics,
                  ];
                  const cdpErrs = cdpConsoleLogs.filter(
                    (l) => l.stream === 'error' || l.stream === 'stderr'
                  );
                  if (combined.length === 0 && cdpErrs.length === 0) {
                    return <div className="text-[#8FA195]">No problems detected.</div>;
                  }
                  return (
                    <div className="space-y-1.5">
                      {combined.map((diag, idx) => (
                        <button
                          key={`${diag.file_path}:${diag.line}:${idx}`}
                          type="button"
                          onClick={() => {
                            const target = files.find((f) => f.path === diag.file_path);
                            if (target) {
                              handleSelectFile(target);
                              setJumpToLine({
                                fileId: target.id,
                                line: diag.line,
                                column: diag.column,
                                nonce: Date.now(),
                              });
                            }
                          }}
                          className="w-full text-left flex items-start gap-2.5 px-2.5 py-1.5 rounded bg-[#18211C] hover:bg-[#223029] border border-[#26332C] transition-colors cursor-pointer"
                        >
                          <AlertCircle size={13} className="text-[#F28B82] shrink-0 mt-0.5" />
                          <div className="min-w-0 flex-1">
                            <div className="text-[#F28B82] break-words">{diag.message}</div>
                            <div className="text-[11px] text-[#8FA195]">
                              {diag.file_path} • Line {diag.line}, Col {diag.column} ({diag.source || 'diagnostic'})
                            </div>
                          </div>
                        </button>
                      ))}
                      {cdpErrs.map((l, i) => (
                        <div key={`cdp-err-${i}`} className="text-[#F28B82] px-2 py-1">
                          [{l.stream}] {l.text}
                        </div>
                      ))}
                    </div>
                  );
                })()
              ) : bottomTab === 'output' ? (
                outputRuns.length === 0 ? (
                  <div className="text-[#8FA195]">
                    No execution output yet. Select an executable Python or JavaScript file and click Run.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {outputRuns.map((rec) => (
                      <div
                        key={rec.id}
                        className="p-2.5 rounded bg-[#141C18] border border-[#223029] space-y-1"
                      >
                        <div className="flex items-center justify-between flex-wrap gap-2 text-[11px]">
                          <span className="text-[#8CC9A2] font-semibold">
                            [{rec.timestamp}] {rec.command}
                          </span>
                          <span
                            className={`px-1.5 py-0.5 rounded uppercase text-[10px] ${
                              rec.status === 'completed'
                                ? 'bg-[#1F3A2A] text-[#8CC9A2]'
                                : rec.status === 'blocked'
                                ? 'bg-[#3C321E] text-[#F4D594]'
                                : 'bg-[#462121] text-[#F28B82]'
                            }`}
                          >
                            {rec.status}
                            {rec.exitCode !== null ? ` • exit ${rec.exitCode}` : ''}
                            {rec.durationMs !== undefined ? ` • ${Math.round(rec.durationMs)}ms` : ''}
                          </span>
                        </div>
                        {rec.note && <div className="text-[#F4D594]">{rec.note}</div>}
                        {rec.stdout && (
                          <pre className="whitespace-pre-wrap text-[#E4EBE6]">{rec.stdout}</pre>
                        )}
                        {rec.stderr && (
                          <pre className="whitespace-pre-wrap text-[#F28B82]">{rec.stderr}</pre>
                        )}
                      </div>
                    ))}
                  </div>
                )
              ) : bottomTab === 'preview' ? (
                <WebPreviewPanel
                  projectId={projectId}
                  entryHtmlPath={previewHtmlPath}
                  availableHtmlFiles={files
                    .filter((f) => f.file_type !== 'folder' && (f.path.toLowerCase().endsWith('.html') || f.path.toLowerCase().endsWith('.htm')))
                    .map((f) => f.path)}
                  onSelectHtmlFile={(p) => setPreviewHtmlPath(p)}
                  accessToken={previewToken}
                  revisionNonce={previewNonce}
                />
              ) : bottomTab === 'debug' ? (
                <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-3">
                  <div className="space-y-1 min-w-0">
                    {startingDebug && (
                      <div className="p-2 rounded-[8px] bg-[#141C18] border border-[#223029] text-[#8CC9A2] text-[11.5px]">
                        {CODESYNC_LOADING_MESSAGES.debug}
                      </div>
                    )}
                    {cdpConsoleLogs.length > 0 ? (
                      cdpConsoleLogs.map((entry) => (
                        <div
                          key={entry.id}
                          className={
                            entry.stream === 'error' || entry.stream === 'stderr'
                              ? 'text-[#F28B82]'
                              : entry.stream === 'debugger'
                              ? 'text-[#8CC9A2]'
                              : 'text-[#D7E2DA]'
                          }
                        >
                          <span className="text-[#6F8578] mr-2">[{entry.timestamp}]</span>
                          {entry.stream !== 'stdout' && (
                            <span className="uppercase text-[10.5px] mr-1.5 opacity-80">
                              [{entry.stream}]
                            </span>
                          )}
                          {entry.text}
                        </div>
                      ))
                    ) : activeDebug?.output ? (
                      activeDebug.output.split('\n').map((l, i) => <div key={i}>{l}</div>)
                    ) : (
                      <div className="text-[#8FA195]">
                        No active debug console session. Set breakpoints and click Start Debugging to inspect variables and call stack.
                      </div>
                    )}
                  </div>

                  {(cdpSession.active || cdpSession.variables.length > 0 || cdpSession.call_stack.length > 0) && (
                    <div className="space-y-2 rounded-[10px] bg-[#F5F1EA] p-2 text-[#242821] font-sans">
                      <div className="flex items-center justify-between text-[11px] px-1">
                        <span className="font-mono-code font-semibold uppercase text-[#6F7169]">
                          Debug Session
                        </span>
                        <StatusBadge
                          tone={
                            cdpSession.active && cdpSession.is_stale
                              ? 'amber'
                              : cdpSession.status === 'paused'
                              ? 'amber'
                              : cdpSession.status === 'running' || cdpSession.status === 'starting'
                              ? 'green'
                              : cdpSession.status === 'error'
                              ? 'red'
                              : 'neutral'
                          }
                          dot
                        >
                          <span className="capitalize">
                            {cdpSession.active && cdpSession.is_stale ? 'Stale' : cdpSession.status}
                          </span>
                        </StatusBadge>
                      </div>
                      <VariablesPanel
                        variables={cdpSession.variables}
                        status={cdpSession.status}
                      />
                      <CallStackPanel
                        frames={cdpSession.call_stack}
                        selectedFrameId={cdpSession.selected_frame_id}
                        canControl={isDebugOwner}
                        status={cdpSession.status}
                        onSelectFrame={handleSelectStackFrame}
                      />
                    </div>
                  )}
                </div>
              ) : terminalEntries.length === 0 ? (
                <div className="text-[#8FA195]">
                  Terminal cleared ({terminalCwd}). Enter a command below to run in the isolated workspace.
                </div>
              ) : (
                terminalEntries.map((entry) => (
                  <div
                    key={entry.id}
                    className={`whitespace-pre-wrap break-words ${
                      entry.kind === 'stderr' || entry.kind === 'error'
                        ? 'text-[#F28B82]'
                        : entry.kind === 'cmd'
                        ? 'text-[#8CC9A2] font-semibold'
                        : entry.kind === 'info'
                        ? 'text-[#8FA195]'
                        : 'text-[#D7E2DA]'
                    }`}
                  >
                    {entry.text}
                  </div>
                ))
              )}
              <div ref={terminalEndRef} />
              </div>

              {/* Interactive Terminal Command Prompt */}
              {bottomTab === 'terminal' && (
                <form
                  onSubmit={handleRunTerminalCommand}
                  className="px-3 py-1.5 bg-[#141C18] border-t border-[#223029] flex items-center gap-2 shrink-0"
                >
                  <span className="font-mono-code text-[11.5px] text-[#78A886] shrink-0">
                    {terminalCwd} $
                  </span>
                  <input
                    type="text"
                    disabled={isViewer || terminalRunning}
                    value={terminalCmd}
                    onChange={(e) => setTerminalCmd(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'ArrowUp' && terminalHistory.length > 0) {
                        e.preventDefault();
                        setHistoryIdx((prev) => {
                          const next = prev < 0 ? terminalHistory.length - 1 : Math.max(0, prev - 1);
                          setTerminalCmd(terminalHistory[next] || '');
                          return next;
                        });
                      } else if (e.key === 'ArrowDown' && terminalHistory.length > 0) {
                        e.preventDefault();
                        setHistoryIdx((prev) => {
                          if (prev < 0 || prev >= terminalHistory.length - 1) {
                            setTerminalCmd('');
                            return -1;
                          }
                          const next = prev + 1;
                          setTerminalCmd(terminalHistory[next] || '');
                          return next;
                        });
                      }
                    }}
                    placeholder={
                      isViewer
                        ? 'Viewers have read-only terminal access'
                        : terminalRunning
                        ? 'Process running...'
                        : 'Type command (e.g. pwd, ls, python main.py, node app.js)...'
                    }
                    aria-label="Terminal command input"
                    className="flex-1 bg-transparent font-mono-code text-[12px] text-[#E4EBE6] placeholder:text-[#5B7063] focus:outline-none disabled:opacity-60"
                  />
                  {!isViewer && (
                    <button
                      type="submit"
                      disabled={terminalRunning || !terminalCmd.trim()}
                      className="px-2.5 py-0.5 rounded bg-[#223029] hover:bg-[#2E4238] text-[#A4C3AE] text-[11px] font-medium disabled:opacity-40 cursor-pointer"
                    >
                      Run
                    </button>
                  )}
                </form>
              )}

              {/* Debug Console Evaluation Prompt (when active Python debug session exists) */}
              {bottomTab === 'debug' && activeDebug && activeDebug.status === 'paused' && !isViewer && (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const expr = debugEvalInput.trim();
                    if (!expr || debugEvalBusy) return;
                    setDebugEvalBusy(true);
                    try {
                      const updated = await debugApi.evaluate(activeDebug.id, expr);
                      setActiveDebug(updated);
                      setDebugEvalInput('');
                    } finally {
                      setDebugEvalBusy(false);
                    }
                  }}
                  className="px-3 py-1.5 bg-[#141C18] border-t border-[#223029] flex items-center gap-2 shrink-0"
                >
                  <span className="font-mono-code text-[11.5px] text-[#8CC9A2]">&gt;</span>
                  <input
                    type="text"
                    value={debugEvalInput}
                    onChange={(e) => setDebugEvalInput(e.target.value)}
                    placeholder="Evaluate expression in paused Python frame..."
                    className="flex-1 bg-transparent font-mono-code text-[12px] text-[#E4EBE6] placeholder:text-[#5B7063] focus:outline-none"
                  />
                </form>
              )}
            </div>
            )}
          </section>
        </main>

        {/* Right Panel Resizer */}
        {!rightPanelCollapsed && (
          <div
            title="Drag to resize Right Panel"
            onMouseDown={(e) => {
              e.preventDefault();
              const startX = e.clientX;
              const startW = rightPanelWidth;
              const onMove = (mv: MouseEvent) => {
                setRightPanelWidth(Math.max(240, Math.min(380, startW + (startX - mv.clientX))));
              };
              const onUp = () => {
                window.removeEventListener('mousemove', onMove);
                window.removeEventListener('mouseup', onUp);
              };
              window.addEventListener('mousemove', onMove);
              window.addEventListener('mouseup', onUp);
            }}
            className="hidden lg:block w-1 cursor-col-resize bg-transparent hover:bg-[#4A7C59]/60 transition-colors shrink-0"
          />
        )}

        {/* Right Collaborators & AI Assistant Panel (2 Tabs Only) */}
        <aside
          style={
            !mobileInspectorOpen && !rightPanelCollapsed
              ? { width: `${rightPanelWidth}px` }
              : undefined
          }
          className={`${
            mobileInspectorOpen
              ? 'fixed inset-y-[64px] right-0 z-40 flex w-[300px] shadow-xl'
              : rightPanelCollapsed
              ? 'hidden'
              : 'hidden lg:static lg:flex'
          } shrink-0 bg-[#F5F1EA] border-l border-[#E6DED1] flex-col justify-between h-full`}
        >
          <div className="px-2.5 pt-2 pb-1.5 border-b border-[#E6DED1] grid grid-cols-2 gap-1.5 bg-[#EFEAE0] shrink-0">
            <button
              type="button"
              onClick={() => setRightTab('collaborators')}
              className={`py-1.5 rounded-[8px] text-[11.5px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors ${
                rightTab === 'collaborators'
                  ? 'bg-white border border-[#E6DED1] text-[#242821] shadow-2xs'
                  : 'text-[#5C5E56] hover:text-[#242821]'
              }`}
            >
              <Users size={12} /> Collaborators
            </button>
            <button
              type="button"
              onClick={() => setRightTab('ai')}
              className={`py-1.5 rounded-[8px] text-[11.5px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors ${
                rightTab === 'ai'
                  ? 'bg-white border border-[#E6DED1] text-[#242821] shadow-2xs'
                  : 'text-[#5C5E56] hover:text-[#242821]'
              }`}
            >
              <Sparkles size={12} className="text-[#4A7C59]" /> AI Assistant
            </button>
          </div>

          <div className="flex-1 min-h-0 overflow-hidden">
            {/* Keep AI Assistant mounted so conversation & WebSocket state persist across tab switches */}
            <div className={rightTab === 'ai' ? 'h-full flex flex-col' : 'hidden'}>
              <AiAgentPanel
                projectId={projectId}
                canEdit={!isViewer}
                activeFilePath={activeFile?.path || null}
                onFilesUpdated={async () => {
                  const [fileList, revList] = await Promise.all([
                    filesApi.list(projectId),
                    filesApi.revisions(projectId),
                  ]);
                  setFiles(fileList);
                  setRevisions(revList);
                }}
                onOpenFilePath={async (filePath) => {
                  let match = filesRef.current.find((f) => f.path === filePath);
                  if (!match) {
                    const fileList = await filesApi.list(projectId);
                    setFiles(fileList);
                    match = fileList.find((f) => f.path === filePath);
                  }
                  if (match) {
                    setActiveFileId(match.id);
                    setOpenTabIds((prev) =>
                      prev.includes(match!.id) ? prev : [...prev, match!.id]
                    );
                  }
                }}
                onOpenPreview={() => setBottomTab('preview')}
              />
            </div>

            <div className={rightTab === 'collaborators' ? 'h-full overflow-y-auto p-3.5 space-y-4' : 'hidden'}>
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169] inline-flex items-center gap-1.5">
                  <Users size={13} /> COLLABORATORS ({combinedCollabs.length})
                </span>
                {canInviteCollaborator && (
                  <button
                    type="button"
                    onClick={() => setInviteOpen(true)}
                    className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] cursor-pointer"
                    title="Invite Collaborator"
                  >
                    <UserPlus size={13} />
                  </button>
                )}
              </div>
              <div className="space-y-2">
                {combinedCollabs.map((c) => (
                  <div
                    key={c.name}
                    className="p-2.5 rounded-[12px] bg-white border border-[#E6DED1] flex items-center justify-between gap-2"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <Avatar
                        name={c.name}
                        size="sm"
                        status={c.online ? 'Online' : 'Offline'}
                      />
                      <div className="min-w-0">
                        <div className="text-[12.5px] font-semibold text-[#242821] truncate">
                          {c.name}
                        </div>
                        <div className="text-[11px] font-mono-code text-[#6F7169] truncate">
                          • {c.activeFile}
                        </div>
                      </div>
                    </div>
                    <StatusBadge tone={c.role === 'owner' ? 'green' : 'neutral'}>
                      <span className="capitalize">{c.role}</span>
                    </StatusBadge>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
                  LIVE ACTIVITY
                </span>
                <span className="w-2 h-2 rounded-full bg-[#4A7C59]" />
              </div>
              <div className="space-y-1.5 border-l-2 border-[#E6DED1] pl-2.5 ml-1">
                {revisions.slice(0, 6).map((rev) => (
                  <div
                    key={rev.id}
                    className="py-1.5 px-2 rounded-[8px] bg-white border border-[#EDE6DA] text-[11px]"
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="font-semibold text-[#242821] truncate">
                        {rev.updated_by_name || 'Developer'}
                      </span>
                      <span className="font-mono-code text-[10px] text-[#4A7C59] shrink-0">
                        r{rev.revision}
                      </span>
                    </div>
                    <div className="text-[#6F7169] truncate text-[10.5px]">
                      {rev.change_summary}
                    </div>
                  </div>
                ))}
              </div>
            </div>
            </div>
          </div>

          <div className="p-3 border-t border-[#E6DED1] bg-[#EFEAE0] text-[11px] font-mono-code text-[#4E5149] flex items-center justify-between">
            <span>Sync: {wsSyncStatus}</span>
            <button
              type="button"
              onClick={loadWorkspace}
              className="inline-flex items-center gap-1 text-[#4A7C59] hover:underline cursor-pointer"
            >
              <RefreshCw size={11} /> Sync
            </button>
          </div>
        </aside>
      </div>

      <InviteCollaboratorModal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        project={project}
        onSent={() => {
          setToast('Invitation sent. Copy the invite link or wait for acceptance.');
          setTimeout(() => setToast(null), 3200);
          loadWorkspace();
        }}
      />
      {/* Keyboard Shortcuts Modal */}
      <Modal
        open={shortcutsOpen}
        onClose={() => setShortcutsOpen(false)}
        title="IDE Keyboard Shortcuts"
        subtitle="Quick controls for editing, execution, and collaborative debugging"
      >
        <div className="p-5 space-y-2.5 text-[12.5px]">
          {[
            ['Ctrl / Cmd + S', 'Save active file'],
            ['Ctrl / Cmd + Enter', 'Run active file in sandbox'],
            ['F5', 'Start Debugging or Continue'],
            ['Shift + F5', 'Stop active debug session'],
            ['F6', 'Pause execution'],
            ['F10', 'Step Over'],
            ['F11', 'Step Into'],
            ['Shift + F11', 'Step Out'],
          ].map(([keys, desc]) => (
            <div
              key={keys}
              className="flex items-center justify-between py-1.5 border-b border-[#EFEAE0] last:border-0"
            >
              <span className="text-[#4E5149]">{desc}</span>
              <kbd className="px-2 py-0.5 rounded bg-[#FAF6F0] border border-[#E6DED1] font-mono-code text-[11px] text-[#242821]">
                {keys}
              </kbd>
            </div>
          ))}
        </div>
      </Modal>

      {/* Slide-over Source Control (Git & GitHub) Drawer */}
      {gitDrawerOpen && project && (
        <aside className="fixed inset-y-[64px] right-0 z-50 w-[340px] max-w-[92vw] bg-[#F5F1EA] border-l border-[#E6DED1] shadow-2xl flex flex-col">
          <div className="px-3.5 py-2.5 border-b border-[#E6DED1] bg-[#EFEAE0] flex items-center justify-between">
            <div className="flex items-center gap-2 text-[12.5px] font-semibold text-[#242821]">
              <GitBranch size={14} className="text-[#4A7C59]" />
              <span>Git &amp; GitHub Source Control</span>
            </div>
            <button
              type="button"
              onClick={() => setGitDrawerOpen(false)}
              className="p-1 rounded hover:bg-[#E2DDD3] text-[#6F7169] cursor-pointer"
              title="Close Source Control"
            >
              <X size={14} />
            </button>
          </div>
          <div className="flex-1 min-h-0 overflow-hidden">
            <GitSourceControlPanel
              project={project}
              isOwner={project.owner_id === user?.id || project.user_role === 'owner'}
              onProjectUpdated={async () => {
                const updated = await projectsApi.get(projectId);
                setProject(updated);
              }}
              onFilesChanged={async () => {
                const fileList = await filesApi.list(projectId);
                setFiles(fileList);
              }}
              onStatusSummary={(count, br) => {
                setGitChangedCount(count);
                setGitBranchName(br);
              }}
            />
          </div>
        </aside>
      )}
    </div>
  );
};
