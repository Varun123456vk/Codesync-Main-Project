import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowDownToLine,
  ArrowUpFromLine,
  Bug,
  CheckCircle2,
  CornerDownRight,
  Keyboard,
  Lock,
  Moon,
  PanelRight,
  Pause,
  Play,
  RefreshCw,
  Save,
  Share2,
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
import type {
  CdpCallFrame,
  CdpDebugConsoleEntry,
  CdpDebugSessionState,
  CodeChangedNotification,
  CodeChangeCheck,
  DebugSession,
  Project,
  ProjectFile,
  ProjectRun,
  RevisionEvent,
  RunStatus,
} from '../types';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';
import {
  Avatar,
  AvatarGroup,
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
import { CodeSyncInlineLoader } from '../components/common/CodeSyncInlineLoader';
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

  const [bottomTab, setBottomTab] = useState<'terminal' | 'output' | 'problems' | 'debug'>('terminal');
  const [terminalLogs, setTerminalLogs] = useState<string[]>([
    'Execution runner ready. Python (.py) uses Isolated Python; Node.js (.js) uses Docker Sandbox.',
  ]);
  const [outputLogs, setOutputLogs] = useState<string[]>([
    'Workspace sync initialized.',
  ]);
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
  const [rightTab, setRightTab] = useState<'collaborators' | 'debugger'>('collaborators');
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

      if (fileList.length > 0 && !activeFileId) {
        const preferred =
          fileList.find((f) => f.path.endsWith('app.py')) ||
          fileList.find((f) => f.path.endsWith('main.py')) ||
          fileList[0];
        setActiveFileId(preferred.id);
        setOpenTabIds(fileList.slice(0, 4).map((f) => f.id));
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
          } else if (msg.type === 'revision_updated') {
            const [revList, proj, fileList] = await Promise.all([
              filesApi.revisions(projectId),
              projectsApi.get(projectId),
              filesApi.list(projectId),
            ]);
            setRevisions(revList);
            setProject(proj);
            setFiles(fileList);
            setOutputLogs((prev) => [
              ...prev,
              `[sync] ${msg.updated_by || 'Collaborator'} saved ${msg.file_path || 'file'} (Rev ${msg.revision})`,
            ]);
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
              setRightTab('debugger');
              setBottomTab('debug');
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
            setRightTab('debugger');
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
    () => files.find((f) => f.id === activeFileId) || files[0] || null,
    [files, activeFileId]
  );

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

  useEffect(() => {
    return () => {
      runWsRef.current?.close();
      runWsRef.current = null;
    };
  }, []);

  const inferRunLanguage = (path: string): string => {
    const lower = path.toLowerCase();
    if (lower.endsWith('.js') || lower.endsWith('.mjs') || lower.endsWith('.cjs')) {
      return 'nodejs';
    }
    if (lower.endsWith('.py')) return 'python';
    return activeFile?.language || 'nodejs';
  };

  const handleRunCode = async () => {
    if (!activeFile) return;
    if (dirtyFileIds.has(activeFile.id)) {
      await handleSaveFile();
    }
    runWsRef.current?.close();
    runWsRef.current = null;

    const lang = inferRunLanguage(activeFile.path);
    setRunning(true);
    setBottomTab('terminal');

    if (lang === 'python') {
      setRunStatus('running');
      setTerminalLogs([
        `$ python ${activeFile.path}`,
        '[isolated-python] Running file in stripped-env temporary workspace...',
      ]);
      try {
        const res = await debugApi.run(projectId, activeFile.id);
        const nextLines: string[] = [`$ python ${activeFile.path}`];
        if (res.stdout) {
          nextLines.push(
            ...res.stdout.replace(/\r\n/g, '\n').split('\n').filter(Boolean)
          );
        }
        if (res.stderr) {
          nextLines.push(
            ...res.stderr
              .replace(/\r\n/g, '\n')
              .split('\n')
              .filter(Boolean)
              .map((l) => `[stderr] ${l}`)
          );
        }
        nextLines.push(
          res.timed_out
            ? `[timeout] Process timed out after ${res.execution_ms}ms.`
            : `Process exited with code ${res.exit_code} (${res.execution_ms}ms)`
        );
        setTerminalLogs(nextLines);
        setRunStatus(res.timed_out ? 'timed_out' : res.exit_code === 0 ? 'completed' : 'failed');
      } catch (err: any) {
        const msg = err?.response?.data?.detail || 'Python execution failed.';
        setRunStatus('failed');
        setTerminalLogs([`$ python ${activeFile.path}`, `[error] ${msg}`]);
      } finally {
        setRunning(false);
      }
      return;
    }

    setRunStatus('queued');
    setTerminalLogs([`$ node ${activeFile.path}`, '[sandbox] Queuing Docker execution...']);

    try {
      const run = await runsApi.start(projectId, activeFile.path, lang, 10);
      setActiveRun(run);
      setRunStatus(run.status);

      const token = await getAccessToken();
      const ws = new WebSocket(
        `${WS_BASE_URL}/ws/runs/${run.run_id}?token=${encodeURIComponent(token || '')}`
      );
      runWsRef.current = ws;

      ws.onmessage = async (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'stdout' && msg.data) {
            const lines = String(msg.data).replace(/\r\n/g, '\n').split('\n').filter(Boolean);
            setTerminalLogs((prev) => [...prev, ...lines]);
          } else if (msg.type === 'stderr' && msg.data) {
            const lines = String(msg.data)
              .replace(/\r\n/g, '\n')
              .split('\n')
              .filter(Boolean)
              .map((l) => `[stderr] ${l}`);
            setTerminalLogs((prev) => [...prev, ...lines]);
          } else if (msg.type === 'status') {
            setRunStatus(msg.status);
            if (msg.status === 'failed' || msg.status === 'completed' || msg.status === 'stopped' || msg.status === 'timed_out') {
              setRunning(false);
              if (msg.error) {
                setTerminalLogs((prev) => [...prev, `[error] ${msg.error}`]);
              }
            }
          } else if (msg.type === 'completed') {
            setRunStatus(msg.exit_code === 0 ? 'completed' : 'failed');
            setRunning(false);
            setTerminalLogs((prev) => [
              ...prev,
              `Process exited with code ${msg.exit_code}`,
            ]);
          } else if (msg.type === 'timeout') {
            setRunStatus('timed_out');
            setRunning(false);
            setTerminalLogs((prev) => [
              ...prev,
              `[timeout] ${msg.data || 'Execution timed out.'}`,
            ]);
          } else if (msg.type === 'stopped') {
            setRunStatus('stopped');
            setRunning(false);
            setTerminalLogs((prev) => [
              ...prev,
              '[stopped] Execution terminated by user.',
            ]);
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onerror = async () => {
        try {
          const latest = await runsApi.get(run.run_id);
          setRunStatus(latest.status);
          if (latest.error_message) {
            setTerminalLogs((prev) => [...prev, `[error] ${latest.error_message}`]);
          }
        } catch {
          // ignore
        } finally {
          setRunning(false);
        }
      };
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Execution failed.';
      setRunStatus('failed');
      setRunning(false);
      setTerminalLogs([`$ node ${activeFile.path}`, `[error] ${msg}`]);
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
    setRightTab('debugger');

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
      : lower.endsWith('.js') ||
        lower.endsWith('.ts') ||
        lower.endsWith('.tsx') ||
        lower.endsWith('.jsx') ||
        lower.endsWith('.go') ||
        lower.endsWith('.java') ||
        lower.endsWith('.cpp')
      ? `// ${path}\n`
      : `# ${path}\n`;
    const created = await filesApi.create(projectId, path, initialBody);
    setFiles((prev) => [...prev, created]);
    setOpenTabIds((prev) => [...prev, created.id]);
    setActiveFileId(created.id);
    setOutputLogs((prev) => [...prev, `[file] Created ${created.path} (Rev ${created.revision})`]);
  };

  const handleRenameFile = async (file: ProjectFile, newPath: string) => {
    const updated = await filesApi.rename(projectId, file.id, newPath);
    setFiles((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
    setToast(`Renamed to ${updated.path}`);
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
    setFiles((prev) => prev.filter((f) => f.id !== file.id));
    setOpenTabIds((prev) => {
      const next = prev.filter((id) => id !== file.id);
      if (activeFileId === file.id) {
        setActiveFileId(next[next.length - 1] || null);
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
      <header className="h-[54px] px-3 sm:px-4 bg-[#FAF6F0] border-b border-[#E6DED1] flex items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => setMobileExplorerOpen((v) => !v)}
            className="md:hidden px-2 py-1 rounded-md border border-[#E6DED1] bg-white text-[11.5px] font-medium text-[#242821] cursor-pointer"
          >
            Files
          </button>

          <Link to="/dashboard" className="no-underline shrink-0">
            <CodeSyncLogo size={30} subtitle="CLOUD IDE" />
          </Link>

          <div className="hidden md:flex items-center gap-1.5 text-[12.5px] text-[#6F7169] min-w-0">
            <Link to="/dashboard" className="hover:text-[#242821]">
              My Projects
            </Link>
            <span>/</span>
            <span className="font-semibold text-[#242821] truncate max-w-[180px]">
              {project?.name || 'Project'}
            </span>
            {project && (
              <span className="ml-1 inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#EFEAE0] border border-[#E6DED1] text-[10.5px] capitalize">
                {project.visibility === 'private' ? (
                  <Lock size={10} />
                ) : (
                  <Users size={10} />
                )}
                {project.visibility}
              </span>
            )}
          </div>

          {activeFile && (
            <div className="hidden xl:flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#E6DED1] text-[11.5px]">
              <span className="font-mono-code font-medium text-[#242821]">
                {activeFile.path}
              </span>
              <span
                className={`w-2 h-2 rounded-full ${
                  wsSyncStatus === 'connected'
                    ? 'bg-[#4A7C59]'
                    : wsSyncStatus === 'connecting'
                    ? 'bg-[#B58C49]'
                    : 'bg-[#C84C45]'
                }`}
              />
              <span className="text-[#6F7169]">
                {dirtyFileIds.has(activeFile.id)
                  ? 'Unsaved edits'
                  : wsSyncStatus === 'connected'
                  ? 'All changes synced'
                  : wsSyncStatus}
              </span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <div className="hidden sm:block mr-1">
            <AvatarGroup
              items={combinedCollabs.map((c) => ({ name: c.name }))}
              max={3}
            />
          </div>

          {canInviteCollaborator && (
            <SecondaryButton
              type="button"
              onClick={() => setInviteOpen(true)}
              className="!px-2.5 !py-1.5 !text-[12px]"
            >
              <UserPlus size={13} />
              <span className="hidden sm:inline">Invite Collaborator</span>
            </SecondaryButton>
          )}

          <SecondaryButton
            type="button"
            onClick={handleShareLink}
            className="!px-2.5 !py-1.5 !text-[12px] hidden md:inline-flex"
          >
            <Share2 size={13} />
            <span>Share</span>
          </SecondaryButton>

          <SecondaryButton
            type="button"
            onClick={handleSaveFile}
            loading={saving}
            loadingText="Saving..."
            disabled={!activeFile}
            className="!px-2.5 !py-1.5 !text-[12px]"
          >
            <Save size={13} />
            <span>Save</span>
          </SecondaryButton>

          <SecondaryButton
            type="button"
            onClick={handleRunCode}
            disabled={running || !activeFile || project?.user_role === 'viewer'}
            aria-busy={running || undefined}
            className="!px-3 !py-1.5 !text-[12px]"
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
              className="!px-3 !py-1.5 !text-[12px] !text-[#C84C45] !border-[#F4C7C3]"
            >
              <Square size={12} />
              <span>Stop</span>
            </SecondaryButton>
          )}

          <PrimaryButton
            type="button"
            onClick={handleStartCdpDebug}
            loading={startingDebug}
            loadingText="Initializing..."
            disabled={cdpSession.active || isViewer || !activeFile}
            title={isJsFile ? 'Start Node.js CDP Debugging in Docker' : 'Open Python Debugger'}
            className="!px-3 !py-1.5 !text-[12px]"
          >
            <Bug size={13} />
            <span>{cdpSession.active ? 'Debugging' : 'Start Debugging'}</span>
          </PrimaryButton>

          {cdpSession.active && (
            <div className="inline-flex items-center gap-0.5 px-1.5 py-1 rounded-[10px] bg-white border border-[#E6DED1]">
              <button
                type="button"
                title="Continue"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'continue' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#4A7C59] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <Play size={13} />
              </button>
              <button
                type="button"
                title="Pause"
                disabled={!isDebugOwner || cdpSession.status !== 'running'}
                onClick={() => sendDebugWs({ type: 'pause' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#B58C49] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <Pause size={13} />
              </button>
              <button
                type="button"
                title="Step Over"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'step-over' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#242821] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <CornerDownRight size={13} />
              </button>
              <button
                type="button"
                title="Step Into"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'step-into' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#242821] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <ArrowDownToLine size={13} />
              </button>
              <button
                type="button"
                title="Step Out"
                disabled={!isDebugOwner || cdpSession.status !== 'paused'}
                onClick={() => sendDebugWs({ type: 'step-out' })}
                className="p-1 rounded hover:bg-[#F5F1EA] text-[#242821] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <ArrowUpFromLine size={13} />
              </button>
              <button
                type="button"
                title="Stop Debugging"
                disabled={!isDebugOwner}
                onClick={() => sendDebugWs({ type: 'stop-debug' })}
                className="p-1 rounded hover:bg-[#FDECEB] text-[#C84C45] disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <Square size={12} />
              </button>
            </div>
          )}

          <Avatar name={displayName} size="sm" status="Online" />

          <button
            type="button"
            onClick={handleToggleEditorTheme}
            title={
              editorTheme === 'terra-dark'
                ? 'Switch editor to Terra Light'
                : 'Switch editor to Terra Dark'
            }
            className="p-1.5 rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149] cursor-pointer"
          >
            {editorTheme === 'terra-dark' ? <Sun size={14} /> : <Moon size={14} />}
          </button>

          <button
            type="button"
            onClick={() => setShortcutsOpen(true)}
            title="Keyboard Shortcuts"
            className="hidden sm:inline-flex p-1.5 rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149] cursor-pointer"
          >
            <Keyboard size={14} />
          </button>

          <button
            type="button"
            onClick={() => setMobileInspectorOpen((v) => !v)}
            title="Toggle Collaborators & Debugger Panel"
            className="lg:hidden p-1.5 rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#EFEAE0] text-[#4E5149] cursor-pointer"
          >
            <PanelRight size={14} />
          </button>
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
          className={`${
            mobileExplorerOpen
              ? 'fixed inset-y-[54px] left-0 z-40 w-[248px] shadow-xl'
              : 'hidden'
          } md:static md:block md:w-[236px] shrink-0 h-full`}
        >
          <ProjectExplorer
            projectName={project?.name || 'Workspace'}
            files={files}
            activeFileId={activeFile?.id || null}
            dirtyFileIds={dirtyFileIds}
            collaboratorFiles={collaboratorFilesMap}
            loading={workspaceLoading}
            onSelectFile={(f) => {
              handleSelectFile(f);
              setMobileExplorerOpen(false);
            }}
            onCreateFile={handleCreateFile}
            onUploadFiles={handleUploadFiles}
            onRenameFile={handleRenameFile}
            onDeleteFile={handleDeleteFile}
            onRefresh={loadWorkspace}
            readOnly={project?.user_role === 'viewer'}
          />
        </div>

        {/* Center Editor & Terminal */}
        <main
          className={`flex-1 flex flex-col min-w-0 ${
            editorTheme === 'terra-dark' ? 'bg-[#111714]' : 'bg-white'
          }`}
        >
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

          {/* Monaco Collaborative Editor */}
          <div className="flex-1 min-h-0 relative">
            {switchingFile && !workspaceLoading && (
              <EditorLoading
                message={`Opening ${switchingFile}...`}
                dark={editorTheme === 'terra-dark'}
              />
            )}
            {activeFile ? (
              <CollaborativeCodeEditor
                projectId={projectId}
                fileId={activeFile.id}
                initialContent={
                  draftContents[activeFile.id] ?? activeFile.content
                }
                language={activeFile.language}
                userName={displayName}
                themeMode={editorTheme}
                readOnly={project?.user_role === 'viewer'}
                enableYjs={true}
                breakpoints={breakpointsByFile[activeFile.path] || []}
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

          {/* Bottom Terminal & Execution Panel */}
          <section className="h-[190px] bg-[#0E1411] border-t border-[#26332C] flex flex-col shrink-0">
            <div className="h-[34px] px-3 bg-[#141C18] border-b border-[#223029] flex items-center justify-between">
              <div className="flex items-center gap-1">
                {[
                  { id: 'terminal' as const, label: 'Console' },
                  { id: 'debug' as const, label: 'Debug Console' },
                  { id: 'output' as const, label: 'Output' },
                  {
                    id: 'problems' as const,
                    label: `Problems (${
                      terminalLogs.filter((l) => l.startsWith('[stderr]') || l.startsWith('[error]')).length +
                      cdpConsoleLogs.filter((l) => l.stream === 'error' || l.stream === 'stderr').length
                    })`,
                  },
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setBottomTab(t.id)}
                    className={`px-2.5 py-1 rounded text-[11.5px] font-medium inline-flex items-center gap-1.5 cursor-pointer ${
                      bottomTab === t.id
                        ? 'bg-[#223029] text-[#E4EBE6]'
                        : 'text-[#8FA195] hover:text-[#D1DDD5]'
                    }`}
                  >
                    {t.id === 'terminal' && <TerminalIcon size={12} />}
                    {t.label}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2">
                {cdpSession.status !== 'idle' && (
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
                    else setTerminalLogs([]);
                  }}
                  title="Clear Console"
                  className="p-1 rounded text-[#8FA195] hover:text-white cursor-pointer"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
            <div className="flex-1 p-3 overflow-y-auto ide-dark-scroll font-mono-code text-[12px] text-[#D7E2DA] space-y-1">
              {bottomTab === 'problems' ? (
                (() => {
                  const errLines = [
                    ...terminalLogs.filter(
                      (l) => l.startsWith('[stderr]') || l.startsWith('[error]') || l.startsWith('[timeout]')
                    ),
                    ...cdpConsoleLogs
                      .filter((l) => l.stream === 'error' || l.stream === 'stderr')
                      .map((l) => `[${l.stream}] ${l.text}`),
                  ];
                  return errLines.length === 0 ? (
                    <div className="text-[#8FA195]">No syntax or runtime problems detected.</div>
                  ) : (
                    errLines.map((l, i) => (
                      <div key={i} className="text-[#F28B82]">
                        {l}
                      </div>
                    ))
                  );
                })()
              ) : bottomTab === 'output' ? (
                outputLogs.length === 0 ? (
                  <div className="text-[#8FA195]">No workspace sync events yet.</div>
                ) : (
                  outputLogs.map((l, i) => (
                    <div key={i} className="text-[#A4C3AE]">
                      {l}
                    </div>
                  ))
                )
              ) : bottomTab === 'debug' ? (
                cdpConsoleLogs.length > 0 ? (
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
                    No active debug console output. Set breakpoints in the gutter and click Start Debugging.
                  </div>
                )
              ) : terminalLogs.length === 0 ? (
                <div className="text-[#8FA195]">
                  Click Run to execute {activeFile?.path || 'your Node.js file'} in the isolated Docker sandbox.
                </div>
              ) : (
                terminalLogs.map((line, idx) => (
                  <div
                    key={idx}
                    className={
                      line.startsWith('[stderr]') || line.startsWith('[error]')
                        ? 'text-[#F28B82]'
                        : line.startsWith('$ ')
                        ? 'text-[#8CC9A2]'
                        : ''
                    }
                  >
                    {line}
                  </div>
                ))
              )}
            </div>
          </section>
        </main>

        {/* Right Collaborators & Debugger Panel */}
        <aside
          className={`${
            mobileInspectorOpen
              ? 'fixed inset-y-[54px] right-0 z-40 flex w-[280px] shadow-xl'
              : 'hidden'
          } lg:static lg:flex w-[280px] shrink-0 bg-[#F5F1EA] border-l border-[#E6DED1] flex-col justify-between h-full`}
        >
          <div className="px-3 pt-2.5 pb-2 border-b border-[#E6DED1] grid grid-cols-2 gap-1.5 bg-[#EFEAE0]">
            <button
              type="button"
              onClick={() => setRightTab('collaborators')}
              className={`py-1.5 rounded-[8px] text-[11.5px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer ${
                rightTab === 'collaborators'
                  ? 'bg-white border border-[#E6DED1] text-[#242821] shadow-2xs'
                  : 'text-[#5C5E56] hover:text-[#242821]'
              }`}
            >
              <Users size={12} /> Collaborators
            </button>
            <button
              type="button"
              onClick={() => setRightTab('debugger')}
              className={`py-1.5 rounded-[8px] text-[11.5px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer ${
                rightTab === 'debugger'
                  ? 'bg-white border border-[#E6DED1] text-[#242821] shadow-2xs'
                  : 'text-[#5C5E56] hover:text-[#242821]'
              }`}
            >
              <Bug size={12} /> Debugger
              {cdpSession.active && (
                <span className="w-1.5 h-1.5 rounded-full bg-[#4A7C59]" />
              )}
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-3.5 space-y-4">
            {rightTab === 'debugger' ? (
              <>
                {startingDebug && (
                  <div className="p-2.5 rounded-[10px] bg-white border border-[#E6DED1]">
                    <CodeSyncInlineLoader message={CODESYNC_LOADING_MESSAGES.debug} />
                  </div>
                )}
                <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
                      DEBUG SESSION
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
                  {cdpSession.active ? (
                    <div className="text-[11.5px] text-[#4E5149] space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span>
                          Owner: <strong>{cdpSession.owner_name}</strong>
                        </span>
                        {cdpSession.is_stale && (
                          <span className="text-[10.5px] font-medium text-[#9E6C24] capitalize">
                            ({cdpSession.status})
                          </span>
                        )}
                      </div>
                      <div className="font-mono-code text-[11px] text-[#6F7169] truncate">
                        Entry: {cdpSession.entry_file}
                      </div>
                      {cdpSession.is_stale && (
                        <div className="mt-1 px-2.5 py-1.5 rounded-[8px] bg-[#FCF4E1] border border-[#EAD7A7] text-[11px] text-[#8E6826]">
                          Stale — source changed after debugging started.
                        </div>
                      )}
                      {!isDebugOwner && (
                        <div className="mt-1.5 px-2.5 py-1.5 rounded-[8px] bg-[#FCF4E1] border border-[#EAD7A7] text-[11px] text-[#8E6826]">
                          Read-only observer mode. Only {cdpSession.owner_name} can control this session.
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-[11.5px] text-[#6F7169]">
                      Open a JavaScript file, set gutter breakpoints, and click Start Debugging.
                    </div>
                  )}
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
              </>
            ) : (
              <>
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
              <div className="flex items-center justify-between mb-2.5">
                <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
                  LIVE ACTIVITY
                </span>
                <span className="w-2 h-2 rounded-full bg-[#4A7C59]" />
              </div>
              <div className="space-y-2">
                {revisions.slice(0, 6).map((rev) => (
                  <div
                    key={rev.id}
                    className="p-2.5 rounded-[10px] bg-white border border-[#EDE6DA] text-[12px]"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#242821]">
                        {rev.updated_by_name || 'Developer'}
                      </span>
                      <span className="font-mono-code text-[10.5px] text-[#4A7C59]">
                        Rev {rev.revision}
                      </span>
                    </div>
                    <div className="mt-0.5 text-[#6F7169] truncate">
                      {rev.change_summary}
                    </div>
                  </div>
                ))}
              </div>
            </div>
              </>
            )}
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
    </div>
  );
};
