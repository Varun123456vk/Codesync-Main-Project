import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowDownToLine,
  ArrowRight,
  ArrowUpFromLine,
  Bug,
  Code2,
  CornerDownRight,
  Layers,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Square,
  Terminal as TerminalIcon,
  Users,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLoading } from '../context/LoadingContext';
import {
  WS_BASE_URL,
  debugApi,
  filesApi,
  getAccessToken,
  projectsApi,
} from '../services/api';
import type {
  CodeChangeCheck,
  DebugSession,
  Project,
  ProjectFile,
} from '../types';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';
import {
  ErrorState,
  InlineLoader,
  PageLoading,
} from '../components/common/LoadingStates';
import {
  Avatar,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
} from '../components/common/TerraUI';
import { ProjectExplorer } from '../components/ide/ProjectExplorer';
import { CollaborativeCodeEditor } from '../components/ide/CollaborativeCodeEditor';

export const DebugWorkspacePage: React.FC = () => {
  const { projectId = '' } = useParams<{ projectId: string }>();
  const { user } = useAuth();
  const { startNavigation, finishNavigation } = useLoading();
  const navigate = useNavigate();

  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<ProjectFile[]>([]);
  const [activeFileId, setActiveFileId] = useState<string | null>(null);
  const [session, setSession] = useState<DebugSession | null>(null);
  const [revCheck, setRevCheck] = useState<CodeChangeCheck | null>(null);
  const [bannerDismissed, setBannerDismissed] = useState(false);

  const [breakpoints, setBreakpoints] = useState<number[]>([9]);
  const [inspectorTab, setInspectorTab] = useState<'variables' | 'watch' | 'stack' | 'breakpoints'>('variables');
  const [consoleTab, setConsoleTab] = useState<'console' | 'terminal' | 'output' | 'problems'>('console');
  const [watchExprs, setWatchExprs] = useState<string[]>([]);
  const [newWatch, setNewWatch] = useState('');
  const [evalInput, setEvalInput] = useState('');
  const [busyAction, setBusyAction] = useState(false);
  const [pageLoading, setPageLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const displayName = user?.name || user?.username || 'Developer';

  const loadDebugWorkspace = async () => {
    setPageLoading(true);
    try {
      const [proj, fileList, sessions] = await Promise.all([
        projectsApi.get(projectId),
        filesApi.list(projectId),
        debugApi.listSessions(projectId),
      ]);
      void projectsApi.recordOpen(projectId).catch(() => null);
      setProject(proj);
      setFiles(fileList);

      const latest =
        sessions.find(
          (s) => s.status === 'paused' || s.status === 'running'
        ) ||
        sessions[0] ||
        null;
      setSession(latest);

      if (latest) {
        if (latest.breakpoints?.length) {
          setBreakpoints(latest.breakpoints);
        }
        setActiveFileId(latest.file_id);
        const chk = await debugApi.revisionStatus(latest.id);
        setRevCheck(chk);
      } else {
        const pyFile =
          fileList.find((f) => f.path.endsWith('app.py')) ||
          fileList.find((f) => f.path.endsWith('main.py')) ||
          fileList.find((f) => f.path.endsWith('.py')) ||
          fileList[0];
        if (pyFile) setActiveFileId(pyFile.id);
      }
    } catch {
      navigate('/dashboard');
    } finally {
      setPageLoading(false);
      finishNavigation();
    }
  };

  useEffect(() => {
    if (projectId) loadDebugWorkspace();
  }, [projectId]);

  // Listen to real-time revision divergence events over project WebSocket
  useEffect(() => {
    if (!projectId) return;
    let active = true;
    let ws: WebSocket | null = null;
    getAccessToken().then((token) => {
      if (!active) return;
      ws = new WebSocket(
        `${WS_BASE_URL}/ws/projects/${projectId}?token=${encodeURIComponent(token || '')}`
      );
      ws.onmessage = async (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === 'revision_updated' && session) {
            setBannerDismissed(false);
            const [chk, latestFiles] = await Promise.all([
              debugApi.revisionStatus(session.id),
              filesApi.list(projectId),
            ]);
            setRevCheck(chk);
            setFiles(latestFiles);
          }
        } catch {
          // ignore
        }
      };
    });
    return () => {
      active = false;
      ws?.close();
    };
  }, [projectId, session?.id]);

  const activeFile = useMemo(
    () => files.find((f) => f.id === activeFileId) || files[0] || null,
    [files, activeFileId]
  );

  const handleToggleBreakpoint = async (line: number) => {
    const next = breakpoints.includes(line)
      ? breakpoints.filter((b) => b !== line)
      : [...breakpoints, line].sort((a, b) => a - b);
    setBreakpoints(next);
    if (session && (session.status === 'paused' || session.status === 'running')) {
      try {
        const updated = await debugApi.updateBreakpoints(session.id, next);
        setSession(updated);
      } catch {
        // ignore if process already exited
      }
    }
  };

  const handleStartDebug = async () => {
    if (!activeFile) return;
    setBusyAction(true);
    setErrorMsg(null);
    setBannerDismissed(false);
    try {
      const started = await debugApi.start(projectId, activeFile.id, breakpoints);
      setSession(started);
      const chk = await debugApi.revisionStatus(started.id);
      setRevCheck(chk);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to start debugging.');
    } finally {
      setBusyAction(false);
    }
  };

  const runSessionAction = async (
    fn: (id: string) => Promise<DebugSession>
  ) => {
    if (!session) return;
    setBusyAction(true);
    setErrorMsg(null);
    try {
      const updated = await fn(session.id);
      setSession(updated);
      const [chk, latestFiles] = await Promise.all([
        debugApi.revisionStatus(updated.id),
        filesApi.list(projectId),
      ]);
      setRevCheck(chk);
      setFiles(latestFiles);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Debug command failed.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleEvaluate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !evalInput.trim()) return;
    const expr = evalInput.trim();
    setEvalInput('');
    await runSessionAction((id) => debugApi.evaluate(id, expr));
  };

  const handleAddWatch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWatch.trim()) return;
    setWatchExprs((prev) => [...prev, newWatch.trim()]);
    setNewWatch('');
  };

  const localsEntries = Object.entries(session?.variables?.locals || {});
  const globalsEntries = Object.entries(session?.variables?.globals || {});
  const isSessionActive =
    session?.status === 'paused' || session?.status === 'running';

  return (
    <div className="h-screen flex flex-col bg-[#FAF6F0] text-[#242821] overflow-hidden">
      {/* Top Debug Header */}
      <header className="h-[52px] px-4 bg-[#FAF6F0] border-b border-[#E6DED1] flex items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <Link to="/dashboard" className="no-underline shrink-0">
            <CodeSyncLogo size={30} subtitle="DEBUGGER" />
          </Link>
          <div className="hidden sm:flex items-center gap-1.5 text-[12.5px] text-[#6F7169]">
            <Link to="/dashboard" className="hover:text-[#242821]">
              Projects
            </Link>
            <span>/</span>
            <span className="font-semibold text-[#242821] truncate max-w-[170px]">
              {project?.name || 'Workspace'}
            </span>
            <span>/</span>
            <span className="text-[#4A7C59] font-medium">Debugging Workspace</span>
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <StatusBadge
            tone={
              session?.status === 'paused'
                ? 'amber'
                : session?.status === 'running'
                ? 'green'
                : session?.status === 'error'
                ? 'red'
                : 'neutral'
            }
            dot
          >
            <span className="capitalize">{session?.status || 'Ready'}</span>
          </StatusBadge>

          <PrimaryButton
            type="button"
            onClick={() => {
              startNavigation();
              navigate(`/projects/${projectId}/ide`);
            }}
            className="!px-3.5 !py-1.5 !text-[12px]"
          >
            <Code2 size={13} />
            <span>Open Editor</span>
          </PrimaryButton>

          <Avatar name={displayName} size="sm" status="Online" />
        </div>
      </header>

      {/* Debug Controls Toolbar */}
      <div className="px-4 py-2.5 bg-[#F5F1EA] border-b border-[#E6DED1] flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="px-3 py-1 rounded-full bg-white border border-[#E6DED1] text-[12px] font-medium text-[#242821] inline-flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#4A7C59]" />
            Python Debug Configuration
          </span>

          <div className="flex items-center gap-1 bg-white border border-[#E6DED1] rounded-[10px] p-1">
            <button
              type="button"
              onClick={handleStartDebug}
              disabled={busyAction || !activeFile}
              aria-busy={busyAction || undefined}
              title="Start Debugging"
              className="px-2.5 py-1 rounded-md text-[12px] font-medium bg-[#4A7C59] text-white hover:bg-[#3D684A] disabled:opacity-50 inline-flex items-center gap-1 terra-pressable cursor-pointer"
            >
              <Bug size={13} /> {busyAction ? 'Initializing...' : 'Start'}
            </button>
            <button
              type="button"
              onClick={() => runSessionAction(debugApi.continue)}
              disabled={busyAction || !isSessionActive}
              title="Continue"
              className="p-1.5 rounded-md hover:bg-[#F5F1EA] disabled:opacity-40 cursor-pointer"
            >
              <Play size={14} className="text-[#4A7C59]" />
            </button>
            <button
              type="button"
              onClick={() => runSessionAction(debugApi.pause)}
              disabled={busyAction || session?.status !== 'running'}
              title="Pause"
              className="p-1.5 rounded-md hover:bg-[#F5F1EA] disabled:opacity-40 cursor-pointer"
            >
              <Pause size={14} className="text-[#B58C49]" />
            </button>
            <button
              type="button"
              onClick={() => runSessionAction(debugApi.stepOver)}
              disabled={busyAction || session?.status !== 'paused'}
              title="Step Over"
              className="p-1.5 rounded-md hover:bg-[#F5F1EA] disabled:opacity-40 cursor-pointer"
            >
              <CornerDownRight size={14} />
            </button>
            <button
              type="button"
              onClick={() => runSessionAction(debugApi.stepInto)}
              disabled={busyAction || session?.status !== 'paused'}
              title="Step Into"
              className="p-1.5 rounded-md hover:bg-[#F5F1EA] disabled:opacity-40 cursor-pointer"
            >
              <ArrowDownToLine size={14} />
            </button>
            <button
              type="button"
              onClick={() => runSessionAction(debugApi.stepOut)}
              disabled={busyAction || session?.status !== 'paused'}
              title="Step Out"
              className="p-1.5 rounded-md hover:bg-[#F5F1EA] disabled:opacity-40 cursor-pointer"
            >
              <ArrowUpFromLine size={14} />
            </button>
            <button
              type="button"
              onClick={() => runSessionAction(debugApi.restart)}
              disabled={busyAction || !session}
              title="Restart Session"
              className="p-1.5 rounded-md hover:bg-[#F5F1EA] disabled:opacity-40 cursor-pointer"
            >
              <RotateCcw size={14} />
            </button>
            <button
              type="button"
              onClick={() => runSessionAction(debugApi.stop)}
              disabled={busyAction || !isSessionActive}
              title="Stop Session"
              className="p-1.5 rounded-md hover:bg-[#FDECEB] text-[#C84C45] disabled:opacity-40 cursor-pointer"
            >
              <Square size={14} />
            </button>
          </div>
        </div>

        {/* Session Info Pills */}
        {session && (
          <div className="flex items-center gap-2.5 text-[11.5px] font-mono-code text-[#4E5149] flex-wrap">
            <span>
              Session ID: <strong>{session.session_code}</strong>
            </span>
            <span>•</span>
            <span>{session.started_by_name || displayName}</span>
            <span>•</span>
            <StatusBadge tone="amber">
              Rev {session.source_revision}
            </StatusBadge>
            {session.process_id && (
              <>
                <span>•</span>
                <span>PID {session.process_id}</span>
              </>
            )}
          </div>
        )}
      </div>

      {errorMsg && (
        <ErrorState
          message={errorMsg}
          onRetry={handleStartDebug}
          className="mx-4 mt-3 shrink-0"
        />
      )}

      {/* Source Code Changed Notification Banner (when debug revision diverges) */}
      {revCheck?.is_stale && !bannerDismissed && (
        <div className="mx-4 mt-3 p-4 rounded-[14px] bg-[#FCF6E6] border border-[#EAD7A7] flex flex-col lg:flex-row lg:items-center justify-between gap-4 shrink-0">
          <div className="flex items-start gap-3">
            <div className="w-9 h-9 rounded-[10px] bg-[#F3DFB1] text-[#8E6826] flex items-center justify-center shrink-0">
              <AlertTriangle size={18} />
            </div>
            <div>
              <div className="text-[14px] font-semibold text-[#242821]">
                Source code has changed since this debug session started.
              </div>
              <p className="mt-0.5 text-[12.5px] text-[#5C5E56]">
                The current shared source is{' '}
                <strong>Revision {revCheck.current_revision}</strong>
                {revCheck.latest_updated_by
                  ? ` (updated by ${revCheck.latest_updated_by})`
                  : ''}
                , while this debug session started with{' '}
                <strong>Revision {revCheck.session_revision}</strong>.
              </p>
              <div className="mt-2 flex items-center gap-2 flex-wrap">
                <StatusBadge tone="green">
                  Current Shared Source: Revision {revCheck.current_revision} (Latest)
                </StatusBadge>
                <StatusBadge tone="neutral">
                  Active Debug Session: Revision {revCheck.session_revision}
                </StatusBadge>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <SecondaryButton
              type="button"
              onClick={() => setBannerDismissed(true)}
              className="!text-[12px]"
            >
              Dismiss
            </SecondaryButton>
            <SecondaryButton
              type="button"
              onClick={() => {
                startNavigation();
                navigate(`/projects/${projectId}/changes`);
              }}
              className="!text-[12px]"
            >
              View Changes
            </SecondaryButton>
            <PrimaryButton
              type="button"
              loading={busyAction}
              loadingText="Restarting..."
              onClick={() => runSessionAction(debugApi.restart)}
              className="!text-[12px]"
            >
              <RotateCcw size={13} />
              <span>Restart Debugging on Rev {revCheck.current_revision}</span>
            </PrimaryButton>
          </div>
        </div>
      )}

      {/* Main 4-Region Debugging Workspace */}
      {pageLoading && files.length === 0 ? (
        <div className="flex-1 flex min-h-0 mt-2 border-t border-[#E6DED1] overflow-hidden">
          <PageLoading
            fullScreen={false}
            message="Initializing debugging session..."
            subtitle="Fetching source files, breakpoints, and debug state."
          />
        </div>
      ) : (
      <div className="flex-1 flex min-h-0 mt-2 border-t border-[#E6DED1] overflow-hidden">
        {/* Left Narrow Debug Controls Sidebar */}
        <aside className="hidden lg:flex w-[190px] bg-[#F5F1EA] border-r border-[#E6DED1] flex-col justify-between p-3 shrink-0">
          <div className="space-y-1">
            <div className="px-2 pb-2 font-mono-code text-[10px] font-semibold uppercase tracking-wider text-[#6F7169]">
              DEBUG CONTROLS
            </div>
            {[
              { id: 'variables' as const, label: 'Variables & Scope', icon: <Layers size={14} /> },
              { id: 'stack' as const, label: 'Call Stack', icon: <ArrowRight size={14} /> },
              { id: 'watch' as const, label: 'Watch Expressions', icon: <Bug size={14} /> },
              { id: 'breakpoints' as const, label: 'Breakpoints', icon: <Pause size={14} /> },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setInspectorTab(item.id)}
                className={`w-full flex items-center gap-2 px-2.5 py-2 rounded-[9px] text-[12.5px] font-medium cursor-pointer transition-colors ${
                  inspectorTab === item.id
                    ? 'bg-white border border-[#E6DED1] text-[#242821] shadow-2xs'
                    : 'text-[#5C5E56] hover:bg-[#EAE3D6]'
                }`}
              >
                <span className="text-[#4A7C59]">{item.icon}</span>
                <span>{item.label}</span>
              </button>
            ))}
          </div>

          <div className="p-3 rounded-[12px] bg-white border border-[#E6DED1] text-[11.5px]">
            <div className="flex items-center justify-between font-semibold text-[#242821]">
              <span>Thread #1</span>
              <span className="font-mono-code text-[#4A7C59]">
                {session?.current_line ? `Line ${session.current_line}` : 'Idle'}
              </span>
            </div>
            <div className="mt-1.5 h-1.5 rounded-full bg-[#EFEAE0] overflow-hidden">
              <div
                className={`h-full rounded-full ${
                  session?.status === 'paused'
                    ? 'bg-[#B58C49] w-2/3'
                    : session?.status === 'running'
                    ? 'bg-[#4A7C59] w-full'
                    : 'bg-[#A1A39B] w-1/4'
                }`}
              />
            </div>
            <div className="mt-1.5 text-[11px] text-[#6F7169] capitalize">
              Status: {session?.status || 'Not started'}
            </div>
          </div>
        </aside>

        {/* Project Explorer */}
        <div className="hidden md:block w-[210px] shrink-0 h-full">
          <ProjectExplorer
            projectName={project?.name || 'Workspace'}
            files={files}
            activeFileId={activeFile?.id || null}
            onSelectFile={(f) => setActiveFileId(f.id)}
            readOnly
            loading={pageLoading}
          />
        </div>

        {/* Center Editor + Bottom Debug Console */}
        <main className="flex-1 flex flex-col min-w-0 bg-white">
          <div className="h-[36px] px-3 bg-[#FAF6F0] border-b border-[#EDE6DA] flex items-center justify-between text-[12px] font-mono-code shrink-0">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-[#242821]">
                {activeFile?.path || 'No file selected'}
              </span>
              {session && (
                <StatusBadge tone={session.status === 'paused' ? 'amber' : 'neutral'}>
                  {session.status.toUpperCase()}
                </StatusBadge>
              )}
            </div>
            <span className="text-[#6F7169]">
              Click line gutter to toggle breakpoints
            </span>
          </div>

          <div className="flex-1 min-h-0">
            {activeFile && (
              <CollaborativeCodeEditor
                projectId={projectId}
                fileId={activeFile.id}
                initialContent={activeFile.content}
                language={activeFile.language}
                userName={displayName}
                themeMode="terra-light"
                enableYjs={false}
                readOnly
                breakpoints={breakpoints}
                activeLine={session?.current_line ?? null}
                onToggleBreakpoint={handleToggleBreakpoint}
              />
            )}
          </div>

          {/* Bottom Debug Console */}
          <section className="h-[195px] bg-white border-t border-[#E6DED1] flex flex-col shrink-0">
            <div className="h-[34px] px-3 bg-[#FAF6F0] border-b border-[#EDE6DA] flex items-center gap-2">
              {[
                { id: 'console' as const, label: 'Debug Console' },
                { id: 'terminal' as const, label: 'Terminal' },
                { id: 'output' as const, label: 'Output' },
                {
                  id: 'problems' as const,
                  label: `Problems (${
                    (session?.output || '')
                      .split('\n')
                      .filter((l) => l.includes('[ERROR]') || l.includes('[EVAL ERROR]')).length
                  })`,
                },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setConsoleTab(t.id)}
                  className={`px-2.5 py-1 rounded text-[11.5px] font-medium inline-flex items-center gap-1.5 cursor-pointer ${
                    consoleTab === t.id
                      ? 'bg-white border border-[#E6DED1] text-[#242821]'
                      : 'text-[#6F7169] hover:text-[#242821]'
                  }`}
                >
                  {t.id === 'console' && <TerminalIcon size={12} />}
                  {t.label}
                </button>
              ))}
            </div>

            <div className="flex-1 px-3 py-2 overflow-y-auto font-mono-code text-[12px] text-[#242821] space-y-1">
              {(() => {
                const rawLines = (session?.output || '').split('\n').filter(Boolean);
                const visibleLines =
                  consoleTab === 'terminal'
                    ? rawLines.filter((l) => l.includes('[STDOUT]'))
                    : consoleTab === 'output'
                    ? rawLines.filter((l) => l.includes('[INFO]') || l.includes('[EVAL]'))
                    : consoleTab === 'problems'
                    ? rawLines.filter((l) => l.includes('[ERROR]') || l.includes('[EVAL ERROR]'))
                    : rawLines;
                if (visibleLines.length === 0) {
                  return (
                    <div className="text-[#8E9087]">
                      {consoleTab === 'problems'
                        ? 'No runtime or evaluation errors.'
                        : session
                        ? `No ${consoleTab} entries yet.`
                        : 'Click Start above to launch an isolated Python debug session.'}
                    </div>
                  );
                }
                return visibleLines.map((line, i) => (
                  <div
                    key={i}
                    className={
                      line.includes('[ERROR]') || line.includes('[EVAL ERROR]')
                        ? 'text-[#C84C45]'
                        : line.includes('[DEBUG]')
                        ? 'text-[#4A7C59]'
                        : ''
                    }
                  >
                    {line}
                  </div>
                ));
              })()}
            </div>

            <form
              onSubmit={handleEvaluate}
              className="px-3 py-2 bg-[#FAF6F0] border-t border-[#EDE6DA] flex items-center gap-2"
            >
              <span className="font-mono-code text-[#4A7C59] font-bold">&gt;</span>
              <input
                type="text"
                value={evalInput}
                onChange={(e) => setEvalInput(e.target.value)}
                disabled={session?.status !== 'paused'}
                placeholder={
                  session?.status === 'paused'
                    ? 'Evaluate expression in paused frame (e.g. len(products))'
                    : 'Pause at a breakpoint to evaluate expressions...'
                }
                className="flex-1 bg-transparent font-mono-code text-[12px] text-[#242821] placeholder:text-[#8E9087] focus:outline-none disabled:opacity-60"
              />
              <PrimaryButton
                type="submit"
                disabled={session?.status !== 'paused' || !evalInput.trim()}
                className="!px-3 !py-1 !text-[11.5px]"
              >
                Run ▶
              </PrimaryButton>
            </form>
          </section>
        </main>

        {/* Right Inspector */}
        <aside className="w-[300px] shrink-0 bg-[#FAF6F0] border-l border-[#E6DED1] flex flex-col overflow-hidden">
          <div className="px-2 py-2 border-b border-[#EDE6DA] grid grid-cols-4 gap-1 bg-[#F5F1EA]">
            {[
              { id: 'variables' as const, label: 'Variables' },
              { id: 'watch' as const, label: 'Watch' },
              { id: 'stack' as const, label: 'Stack' },
              { id: 'breakpoints' as const, label: 'Breaks' },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setInspectorTab(t.id)}
                className={`py-1 rounded-[7px] text-[11px] font-medium cursor-pointer ${
                  inspectorTab === t.id
                    ? 'bg-white border border-[#E6DED1] text-[#242821]'
                    : 'text-[#6F7169] hover:text-[#242821]'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-4 text-[12px]" aria-busy={busyAction || undefined}>
            {busyAction && (
              <InlineLoader
                text={session ? 'Updating debug state...' : 'Initializing debugging session...'}
                className="px-2 py-1.5 rounded-[8px] bg-white border border-[#E6DED1]"
              />
            )}
            {(inspectorTab === 'variables' || inspectorTab === 'watch') && (
              <>
                <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono-code text-[10px] font-semibold uppercase tracking-wider text-[#6F7169]">
                      LOCAL VARIABLES
                    </span>
                    <span className="font-mono-code text-[10px] text-[#8E9087]">
                      {localsEntries.length} ITEMS
                    </span>
                  </div>
                  {localsEntries.length === 0 ? (
                    <div className="text-[#8E9087] text-[11.5px]">
                      No local variables in current frame.
                    </div>
                  ) : (
                    <div className="space-y-1.5 font-mono-code text-[11.5px]">
                      {localsEntries.map(([k, v]) => (
                        <div
                          key={k}
                          className="flex items-start justify-between gap-2 py-1 border-b border-[#F5F1EA] last:border-0"
                        >
                          <span className="font-semibold text-[#4A7C59]">{k}:</span>
                          <span className="text-[#242821] text-right break-all">
                            {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono-code text-[10px] font-semibold uppercase tracking-wider text-[#6F7169]">
                      GLOBAL VARIABLES
                    </span>
                  </div>
                  {globalsEntries.length === 0 ? (
                    <div className="text-[#8E9087] text-[11.5px]">
                      No globals captured yet.
                    </div>
                  ) : (
                    <div className="space-y-1.5 font-mono-code text-[11px]">
                      {globalsEntries.slice(0, 6).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-2">
                          <span className="text-[#6F7169]">{k}</span>
                          <span className="text-[#242821] truncate max-w-[160px]">
                            {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
                  <div className="font-mono-code text-[10px] font-semibold uppercase tracking-wider text-[#6F7169] mb-2">
                    WATCH EXPRESSIONS
                  </div>
                  <div className="space-y-1.5 font-mono-code text-[11.5px]">
                    {watchExprs.length === 0 ? (
                      <div className="text-[#8E9087] text-[11px]">
                        Add a Python expression below to evaluate when paused.
                      </div>
                    ) : (
                      watchExprs.map((expr) => (
                        <div
                          key={expr}
                          className="flex items-center justify-between gap-2 py-1 border-b border-[#F5F1EA] last:border-0"
                        >
                          <span className="text-[#242821] truncate">{expr}</span>
                          <div className="flex items-center gap-2 shrink-0">
                            {session?.status === 'paused' && (
                              <button
                                type="button"
                                onClick={() =>
                                  runSessionAction((id) => debugApi.evaluate(id, expr))
                                }
                                className="text-[10.5px] text-[#4A7C59] hover:underline cursor-pointer"
                              >
                                Eval
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() =>
                                setWatchExprs((prev) => prev.filter((x) => x !== expr))
                              }
                              className="text-[10.5px] text-[#C84C45] hover:underline cursor-pointer"
                            >
                              ×
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                  <form onSubmit={handleAddWatch} className="mt-2 flex gap-1.5">
                    <input
                      type="text"
                      value={newWatch}
                      onChange={(e) => setNewWatch(e.target.value)}
                      placeholder="Add watch..."
                      className="flex-1 px-2 py-1 rounded bg-[#FAF6F0] border border-[#E6DED1] text-[11.5px] font-mono-code"
                    />
                    <button
                      type="submit"
                      className="px-2 py-1 rounded bg-[#EFEAE0] text-[#242821] hover:bg-[#E6DED1] cursor-pointer"
                    >
                      <Plus size={12} />
                    </button>
                  </form>
                </div>
              </>
            )}

            {(inspectorTab === 'stack' || inspectorTab === 'variables') && (
              <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
                <div className="flex items-center justify-between mb-2">
                  <span className="font-mono-code text-[10px] font-semibold uppercase tracking-wider text-[#6F7169]">
                    CALL STACK
                  </span>
                  <span className="font-mono-code text-[10px] text-[#8E9087]">
                    {session?.call_stack?.length || 0} FRAMES
                  </span>
                </div>
                {!session?.call_stack?.length ? (
                  <div className="text-[#8E9087] text-[11.5px]">
                    No active stack frames.
                  </div>
                ) : (
                  <div className="space-y-1.5 font-mono-code text-[11.5px]">
                    {session.call_stack.map((frame, i) => (
                      <div
                        key={i}
                        className={`p-2 rounded-lg border ${
                          i === 0
                            ? 'bg-[#E8F3EB] border-[#CBEAD2]'
                            : 'bg-[#FAF6F0] border-[#EDE6DA]'
                        }`}
                      >
                        <div className="flex justify-between font-semibold text-[#242821]">
                          <span>{frame.function}</span>
                          <span className="text-[#4A7C59]">
                            {frame.file}:{frame.line}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {(inspectorTab === 'breakpoints' || inspectorTab === 'variables') && (
              <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
                <div className="font-mono-code text-[10px] font-semibold uppercase tracking-wider text-[#6F7169] mb-2">
                  BREAKPOINTS
                </div>
                {breakpoints.length === 0 ? (
                  <div className="text-[#8E9087] text-[11.5px]">
                    Click a line number in the editor to add a breakpoint.
                  </div>
                ) : (
                  <div className="space-y-1.5 font-mono-code text-[11.5px]">
                    {breakpoints.map((bp) => (
                      <div
                        key={bp}
                        className="flex items-center justify-between py-1"
                      >
                        <span className="inline-flex items-center gap-2">
                          <span className="w-2.5 h-2.5 rounded-full bg-[#C84C45]" />
                          {activeFile?.path}:{bp}
                        </span>
                        <button
                          type="button"
                          onClick={() => handleToggleBreakpoint(bp)}
                          className="text-[11px] text-[#C84C45] hover:underline cursor-pointer"
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
              <div className="font-mono-code text-[10px] font-semibold uppercase tracking-wider text-[#6F7169] mb-2 inline-flex items-center gap-1.5">
                <Users size={12} /> COLLABORATORS IN SESSION
              </div>
              <div className="space-y-2">
                {(project?.collaborators || []).slice(0, 3).map((c) => (
                  <div key={c.user_id} className="flex items-center gap-2">
                    <Avatar name={c.name} size="xs" />
                    <div className="min-w-0">
                      <div className="font-semibold text-[#242821] truncate">
                        {c.name}
                      </div>
                      <div className="text-[10.5px] text-[#6F7169] capitalize">
                        {c.role}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </aside>
      </div>
      )}
    </div>
  );
};
