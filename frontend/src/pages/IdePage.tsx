import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  Bug,
  CheckCircle2,
  Lock,
  Play,
  RefreshCw,
  Save,
  Share2,
  Square,
  Terminal as TerminalIcon,
  Trash2,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  WS_BASE_URL,
  debugApi,
  filesApi,
  getAccessToken,
  projectsApi,
  runsApi,
} from '../services/api';
import type {
  CodeChangeCheck,
  DebugSession,
  MemberRole,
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
import { ProjectExplorer } from '../components/ide/ProjectExplorer';
import { CollaborativeCodeEditor } from '../components/ide/CollaborativeCodeEditor';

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
    'Docker execution sandbox ready. Select a Node.js (.js) file and click Run.',
  ]);
  const [activeRun, setActiveRun] = useState<ProjectRun | null>(null);
  const [runStatus, setRunStatus] = useState<RunStatus | null>(null);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<MemberRole>('editor');
  const projectWsRef = useRef<WebSocket | null>(null);
  const runWsRef = useRef<WebSocket | null>(null);

  const displayName = user?.name || user?.username || 'Developer';

  const loadWorkspace = async () => {
    try {
      const [proj, fileList, revList, sessions] = await Promise.all([
        projectsApi.get(projectId),
        filesApi.list(projectId),
        filesApi.revisions(projectId),
        debugApi.listSessions(projectId),
      ]);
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
    } catch {
      navigate('/dashboard');
    }
  };

  useEffect(() => {
    if (projectId) loadWorkspace();
  }, [projectId]);

  // Project WebSocket for presence & revision notifications
  useEffect(() => {
    if (!projectId) return;
    let active = true;
    let ws: WebSocket | null = null;

    getAccessToken().then((token) => {
      if (!active) return;
      ws = new WebSocket(
        `${WS_BASE_URL}/ws/projects/${projectId}?token=${encodeURIComponent(token || '')}`
      );
      projectWsRef.current = ws;

      ws.onmessage = async (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'presence' && Array.isArray(msg.collaborators)) {
            setPresence(msg.collaborators);
          } else if (msg.type === 'revision_updated') {
            const [revList, proj] = await Promise.all([
              filesApi.revisions(projectId),
              projectsApi.get(projectId),
            ]);
            setRevisions(revList);
            setProject(proj);
            if (activeDebug) {
              const chk = await debugApi.revisionStatus(activeDebug.id);
              setRevCheck(chk);
            }
          }
        } catch {
          // ignore malformed frames
        }
      };
    });

    return () => {
      active = false;
      ws?.close();
      projectWsRef.current = null;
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

  const handleSelectFile = (file: ProjectFile) => {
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

  // Keyboard Ctrl+S save
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        handleSaveFile();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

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

    setRunning(true);
    setBottomTab('terminal');
    setRunStatus('queued');
    setTerminalLogs([`$ node ${activeFile.path}`, '[sandbox] Queuing Docker execution...']);

    try {
      const lang = inferRunLanguage(activeFile.path);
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

  const handleOpenDebug = async () => {
    if (activeFile && dirtyFileIds.has(activeFile.id)) {
      await handleSaveFile();
    }
    navigate(`/projects/${projectId}/debug`);
  };

  const handleCreateFile = async (path: string) => {
    const created = await filesApi.create(
      projectId,
      path,
      `# ${path}\n`
    );
    setFiles((prev) => [...prev, created]);
    setOpenTabIds((prev) => [...prev, created.id]);
    setActiveFileId(created.id);
  };

  const handleRenameFile = async (file: ProjectFile, newPath: string) => {
    const updated = await filesApi.rename(projectId, file.id, newPath);
    setFiles((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
    setToast(`Renamed to ${updated.path}`);
    setTimeout(() => setToast(null), 2400);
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

  const handleSendInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    await projectsApi.invite(projectId, inviteEmail.trim(), inviteRole);
    setInviteEmail('');
    setInviteOpen(false);
    setToast('Collaborator invitation sent.');
    setTimeout(() => setToast(null), 2600);
    await loadWorkspace();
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

          <SecondaryButton
            type="button"
            onClick={() => setInviteOpen(true)}
            className="!px-2.5 !py-1.5 !text-[12px]"
          >
            <UserPlus size={13} />
            <span className="hidden sm:inline">Invite</span>
          </SecondaryButton>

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
            disabled={saving || !activeFile}
            className="!px-2.5 !py-1.5 !text-[12px]"
          >
            <Save size={13} />
            <span>{saving ? 'Saving...' : 'Save'}</span>
          </SecondaryButton>

          <SecondaryButton
            type="button"
            onClick={handleRunCode}
            disabled={running || !activeFile || project?.user_role === 'viewer'}
            className="!px-3 !py-1.5 !text-[12px]"
          >
            <Play size={13} className="text-[#4A7C59]" />
            <span>{running ? 'Running...' : 'Run'}</span>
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
            onClick={handleOpenDebug}
            className="!px-3.5 !py-1.5 !text-[12px]"
          >
            <Bug size={13} />
            <span>Debug</span>
          </PrimaryButton>

          <Avatar name={displayName} size="sm" status="Online" />
        </div>
      </header>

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

      {/* Main 3-Pane IDE Body */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Left Explorer */}
        <div className="hidden md:block w-[236px] shrink-0 h-full">
          <ProjectExplorer
            projectName={project?.name || 'Workspace'}
            files={files}
            activeFileId={activeFile?.id || null}
            dirtyFileIds={dirtyFileIds}
            collaboratorFiles={collaboratorFilesMap}
            onSelectFile={handleSelectFile}
            onCreateFile={handleCreateFile}
            onRenameFile={handleRenameFile}
            onDeleteFile={handleDeleteFile}
            onRefresh={loadWorkspace}
            readOnly={project?.user_role === 'viewer'}
          />
        </div>

        {/* Center Dark Editor & Terminal */}
        <main className="flex-1 flex flex-col min-w-0 bg-[#111714]">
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

          {/* Monaco Collaborative Editor */}
          <div className="flex-1 min-h-0">
            {activeFile ? (
              <CollaborativeCodeEditor
                projectId={projectId}
                fileId={activeFile.id}
                initialContent={
                  draftContents[activeFile.id] ?? activeFile.content
                }
                language={activeFile.language}
                userName={displayName}
                themeMode="terra-dark"
                readOnly={project?.user_role === 'viewer'}
                enableYjs={true}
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
                  { id: 'terminal' as const, label: 'Terminal' },
                  { id: 'output' as const, label: 'Output' },
                  { id: 'problems' as const, label: 'Problems (0)' },
                  { id: 'debug' as const, label: 'Debug Console' },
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
                {runStatus && (
                  <span className="px-2 py-0.5 rounded bg-[#223029] text-[10.5px] font-mono-code text-[#A4C3AE] uppercase">
                    {runStatus}
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => setTerminalLogs([])}
                  title="Clear Console"
                  className="p-1 rounded text-[#8FA195] hover:text-white cursor-pointer"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
            <div className="flex-1 p-3 overflow-y-auto ide-dark-scroll font-mono-code text-[12px] text-[#D7E2DA] space-y-1">
              {bottomTab === 'problems' ? (
                <div className="text-[#8FA195]">No syntax or runtime problems detected.</div>
              ) : bottomTab === 'debug' ? (
                activeDebug?.output ? (
                  activeDebug.output.split('\n').map((l, i) => <div key={i}>{l}</div>)
                ) : (
                  <div className="text-[#8FA195]">
                    No active debug console logs. Click Debug above to launch the Debugging Workspace.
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

        {/* Right Collaborators & Live Activity Panel */}
        <aside className="hidden lg:flex w-[262px] shrink-0 bg-[#F5F1EA] border-l border-[#E6DED1] flex-col justify-between h-full">
          <div className="flex-1 overflow-y-auto p-3.5 space-y-5">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169] inline-flex items-center gap-1.5">
                  <Users size={13} /> COLLABORATORS ({combinedCollabs.length})
                </span>
                <button
                  type="button"
                  onClick={() => setInviteOpen(true)}
                  className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] cursor-pointer"
                  title="Invite collaborator"
                >
                  <UserPlus size={13} />
                </button>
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

      {/* Invite Collaborator Modal */}
      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite Collaborator"
        subtitle={`Grant workspace access to ${project?.name || 'this project'}.`}
        maxWidthClass="max-w-[440px]"
      >
        <form onSubmit={handleSendInvite} className="p-6 space-y-4">
          <div>
            <label className="block text-[12.5px] font-medium mb-1">
              Collaborator Email
            </label>
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="sarah@example.com"
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
            />
          </div>
          <div>
            <label className="block text-[12.5px] font-medium mb-1">Role</label>
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as MemberRole)}
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
            >
              <option value="editor">Editor</option>
              <option value="viewer">Viewer</option>
              <option value="owner">Owner</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton type="button" onClick={() => setInviteOpen(false)}>
              Cancel
            </SecondaryButton>
            <PrimaryButton type="submit">Send Invite</PrimaryButton>
          </div>
        </form>
      </Modal>
    </div>
  );
};
