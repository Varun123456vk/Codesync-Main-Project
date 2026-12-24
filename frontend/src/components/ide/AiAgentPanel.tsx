import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Check,
  Cloud,
  Cpu,
  ExternalLink,
  FileCode2,
  Laptop,
  ListChecks,
  Loader2,
  MessageSquare,
  Paperclip,
  Pause,
  Play,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Terminal,
  X,
} from 'lucide-react';
import { WS_BASE_URL, aiApi, getAccessToken } from '../../services/api';
import type {
  AiAgentEvent,
  AiControlMode,
  AiFileChangeRecord,
  AiProposal,
  AiStatusResponse,
  AiTargetMode,
  AiTerminalLog,
  AiUsageResponse,
} from '../../types';

interface AiAgentPanelProps {
  projectId: string;
  canEdit: boolean;
  activeFilePath?: string | null;
  onFilesUpdated?: () => Promise<void> | void;
  onOpenFilePath?: (path: string) => void;
  onOpenPreview?: () => void;
}

export const AiAgentPanel: React.FC<AiAgentPanelProps> = ({
  projectId,
  canEdit,
  activeFilePath,
  onFilesUpdated,
  onOpenFilePath,
  onOpenPreview,
}) => {
  const [status, setStatus] = useState<AiStatusResponse | null>(null);
  const [usage, setUsage] = useState<AiUsageResponse | null>(null);
  const [prompt, setPrompt] = useState('');
  const [aiMode, setAiMode] = useState<'chat' | 'agent'>('agent');
  const [attachActiveFile, setAttachActiveFile] = useState(true);
  const [controlMode, setControlMode] = useState<AiControlMode>('autonomous');
  const [targetMode, setTargetMode] = useState<AiTargetMode>('cloud');
  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [stage, setStage] = useState<string>('idle');
  const [planMarkdown, setPlanMarkdown] = useState<string>('');
  const [implementedFiles, setImplementedFiles] = useState<string[]>([]);
  const [fileChanges, setFileChanges] = useState<AiFileChangeRecord[]>([]);
  const [terminalLogs, setTerminalLogs] = useState<AiTerminalLog[]>([]);
  const [expandedDiffId, setExpandedDiffId] = useState<string | null>(null);
  const [revertingChangeId, setRevertingChangeId] = useState<string | null>(null);
  const [proposals, setProposals] = useState<AiProposal[]>([]);
  const [conversation, setConversation] = useState<Array<{ role: string; content: string }>>([]);
  const [events, setEvents] = useState<AiAgentEvent[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [resolvingProposalId, setResolvingProposalId] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const loadContextAndStatus = async () => {
    try {
      const [st, ctx, usg] = await Promise.all([
        aiApi.status(),
        aiApi.context(projectId),
        aiApi.usage(),
      ]);
      setStatus(st);
      setUsage(usg);
      setStage(ctx.stage || 'idle');
      setPlanMarkdown(ctx.plan_markdown || '');
      setImplementedFiles(ctx.implemented_files || []);
      setFileChanges(ctx.file_changes || []);
      setTerminalLogs(ctx.terminal_logs || []);
      setProposals(ctx.pending_proposals || []);
      setConversation(ctx.conversation || []);
    } catch {
      // Non-fatal on initial load
    }
  };

  useEffect(() => {
    loadContextAndStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  useEffect(() => {
    if (!canEdit || typeof WebSocket === 'undefined') return;
    let closed = false;
    let ws: WebSocket | null = null;

    const connect = async () => {
      const token = await getAccessToken();
      if (!token || closed) return;
      try {
        ws = new WebSocket(
          `${WS_BASE_URL}/ws/projects/${projectId}/ai?token=${encodeURIComponent(token)}`
        );
        wsRef.current = ws;

        ws.onmessage = (evt) => {
          if (closed) return;
          try {
            const data = JSON.parse(evt.data) as AiAgentEvent;
            if (data.type === 'ai_ready') return;
            if (data.task_id) setActiveTaskId(data.task_id);
            setEvents((prev) => [...prev.slice(-49), data]);

            if (data.type === 'plan_delta' && data.text) {
              setStage('planning');
              setPlanMarkdown((prev) => prev + data.text);
            } else if (data.type === 'plan_complete') {
              setStage('planned');
              if (data.plan_markdown) setPlanMarkdown(data.plan_markdown);
              setRunning(false);
            } else if (data.type === 'file_changed' && data.path) {
              setImplementedFiles((prev) =>
                prev.includes(data.path!) ? prev : [...prev, data.path!]
              );
              void onFilesUpdated?.();
            } else if (data.type === 'terminal_output') {
              const ev = data as unknown as {
                command?: string;
                exit_code?: number;
                stdout?: string;
                stderr?: string;
              };
              setTerminalLogs((prev) => [
                ...prev.slice(-19),
                {
                  command: ev.command || 'command',
                  exit_code: Number(ev.exit_code ?? 0),
                  stdout: ev.stdout || '',
                  stderr: ev.stderr || '',
                },
              ]);
            } else if (data.type === 'agent_paused') {
              setPaused(true);
              setStage('paused');
            } else if (data.type === 'agent_resumed') {
              setPaused(false);
              setStage('implementing');
            } else if (data.type === 'proposal_created' && data.result) {
              void loadContextAndStatus();
            } else if (data.type === 'agent_complete') {
              setRunning(false);
              setPaused(false);
              setActiveTaskId(null);
              setStage(data.status === 'awaiting_approval' ? 'awaiting_approval' : 'completed');
              if (data.plan_markdown) setPlanMarkdown(data.plan_markdown);
              if (data.pending_proposals) setProposals(data.pending_proposals);
              if (data.summary) {
                setConversation((prev) => [...prev, { role: 'assistant', content: data.summary! }]);
              }
              void loadContextAndStatus();
              void onFilesUpdated?.();
              void aiApi.usage().then(setUsage).catch(() => {});
            } else if (data.type === 'agent_cancelled') {
              setRunning(false);
              setPaused(false);
              setActiveTaskId(null);
              setStage('cancelled');
            } else if (data.type === 'agent_error') {
              setRunning(false);
              setPaused(false);
              setActiveTaskId(null);
              setStage('failed');
              setErrorMsg(data.message || 'Gemini AI request failed.');
            }
          } catch {
            // ignore malformed event
          }
        };
      } catch {
        // ignore WS setup error
      }
    };

    void connect();

    return () => {
      closed = true;
      ws?.close();
      wsRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, canEdit]);

  const extractApiError = (err: unknown): string => {
    const anyErr = err as { response?: { data?: { detail?: string | { message?: string } } }; message?: string };
    const detail = anyErr?.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (detail && typeof detail === 'object' && detail.message) return detail.message;
    return anyErr?.message || 'AI request failed.';
  };

  const handlePlanOnly = async () => {
    const trimmed = prompt.trim();
    if (!trimmed || running || !canEdit) return;
    setErrorMsg(null);
    setRunning(true);
    setStage('planning');
    setPlanMarkdown('');
    setConversation((prev) => [...prev, { role: 'user', content: trimmed }]);

    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'plan', prompt: trimmed }));
      setPrompt('');
      return;
    }

    try {
      const res = await aiApi.plan(projectId, trimmed);
      setPlanMarkdown(res.plan_markdown);
      setStage(res.stage);
      setConversation((prev) => [...prev, { role: 'assistant', content: res.plan_markdown }]);
      setPrompt('');
      void aiApi.usage().then(setUsage).catch(() => {});
    } catch (err) {
      setErrorMsg(extractApiError(err));
      setStage('failed');
    } finally {
      setRunning(false);
    }
  };

  const attachedList = attachActiveFile && activeFilePath ? [activeFilePath] : [];

  const handleChatSend = async () => {
    const trimmed = prompt.trim();
    if (!trimmed || running) return;
    setErrorMsg(null);
    setRunning(true);
    setStage('chatting');
    setConversation((prev) => [...prev, { role: 'user', content: trimmed }]);
    setPrompt('');
    try {
      const res = await aiApi.chat({
        project_id: projectId,
        prompt: trimmed,
        attached_files: attachedList,
      });
      setConversation((prev) => [...prev, { role: 'assistant', content: res.answer }]);
      setStage('completed');
      void aiApi.usage().then(setUsage).catch(() => {});
    } catch (err) {
      setErrorMsg(extractApiError(err));
      setStage('failed');
    } finally {
      setRunning(false);
    }
  };

  const handleRunAgent = async (isContinue = false) => {
    const trimmed = prompt.trim() || (isContinue ? 'Continue implementing and verifying the remaining tasks.' : '');
    if (!trimmed || running || !canEdit) return;
    setErrorMsg(null);
    setRunning(true);
    setPaused(false);
    setStage('implementing');
    setConversation((prev) => [...prev, { role: 'user', content: trimmed }]);
    setPrompt('');

    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: isContinue ? 'continue' : 'generate',
          prompt: trimmed,
          control_mode: controlMode,
          target_mode: targetMode,
          attached_files: attachedList,
        })
      );
      return;
    }

    try {
      const res = isContinue
        ? await aiApi.continueTask({
            project_id: projectId,
            prompt: trimmed,
            control_mode: controlMode,
            target_mode: targetMode,
            attached_files: attachedList,
          })
        : await aiApi.generate({
            project_id: projectId,
            prompt: trimmed,
            control_mode: controlMode,
            target_mode: targetMode,
            include_plan: !planMarkdown,
            attached_files: attachedList,
          });
      setActiveTaskId(res.task_id);
      setStage(res.stage || res.status);
      if (res.plan_markdown) setPlanMarkdown(res.plan_markdown);
      if (res.implemented_files) setImplementedFiles(res.implemented_files);
      if (res.pending_proposals) setProposals(res.pending_proposals);
      if (res.summary) {
        setConversation((prev) => [...prev, { role: 'assistant', content: res.summary! }]);
      }
      void aiApi.context(projectId).then((ctx) => {
        if (ctx.file_changes?.length) setFileChanges(ctx.file_changes);
        if (ctx.terminal_logs?.length) setTerminalLogs(ctx.terminal_logs);
        if (ctx.pending_proposals?.length) setProposals(ctx.pending_proposals);
      }).catch(() => {});
      await onFilesUpdated?.();
      void aiApi.usage().then(setUsage).catch(() => {});
    } catch (err) {
      setErrorMsg(extractApiError(err));
      setStage('failed');
    } finally {
      setRunning(false);
      setPaused(false);
      setActiveTaskId(null);
    }
  };

  const handlePauseResume = async () => {
    if (!activeTaskId) return;
    try {
      if (paused) {
        await aiApi.resume(activeTaskId);
        setPaused(false);
        setStage('implementing');
      } else {
        await aiApi.pause(activeTaskId);
        setPaused(true);
        setStage('paused');
      }
    } catch {
      // ignore
    }
  };

  const handleRevertChange = async (changeId: string) => {
    setRevertingChangeId(changeId);
    setErrorMsg(null);
    try {
      await aiApi.revert(projectId, changeId);
      await loadContextAndStatus();
      await onFilesUpdated?.();
    } catch (err) {
      setErrorMsg(extractApiError(err));
    } finally {
      setRevertingChangeId(null);
    }
  };

  const handleStop = async () => {
    if (!activeTaskId) {
      setRunning(false);
      return;
    }
    try {
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'stop', task_id: activeTaskId }));
      } else {
        await aiApi.stop(activeTaskId);
      }
    } catch {
      // ignore
    } finally {
      setRunning(false);
      setStage('cancelled');
    }
  };

  const handleProposalDecision = async (proposalId: string, decision: 'approve' | 'reject') => {
    setResolvingProposalId(proposalId);
    setErrorMsg(null);
    try {
      await aiApi.approveProposal(projectId, proposalId, decision);
      await loadContextAndStatus();
      await onFilesUpdated?.();
    } catch (err) {
      setErrorMsg(extractApiError(err));
    } finally {
      setResolvingProposalId(null);
    }
  };

  const pendingProposals = proposals.filter((p) => p.status === 'pending');

  const applyQuickAction = (kind: 'explain' | 'fix' | 'refactor') => {
    const target = activeFilePath ? ` in ${activeFilePath}` : '';
    if (kind === 'explain') {
      setPrompt(`Explain the architecture and key logic${target}.`);
    } else if (kind === 'fix') {
      setPrompt(`Inspect${target || ' the project'} for bugs or errors, fix them, and run tests.`);
    } else {
      setPrompt(`Suggest and apply clean refactoring improvements${target}.`);
    }
  };

  return (
    <div className="h-full flex flex-col justify-between min-h-0" data-testid="ai-agent-panel">
      {/* Scrollable Message, Plan & Activity Area */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3 min-h-0">
      {/* Status & Model Header */}
      <div className="bg-white rounded-[12px] border border-[#E6DED1] p-2.5 space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Sparkles size={13} className="text-[#4A7C59]" />
            <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#242821]">
              AI Assistant
            </span>
          </div>
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
              status?.configured
                ? 'bg-[#EEF5F0] text-[#3B6447] border border-[#CFE2D4]'
                : 'bg-[#FDF4E7] text-[#9A6324] border border-[#EBD5B3]'
            }`}
          >
            {status?.configured ? status.model : 'Key Missing'}
          </span>
        </div>

        <div className="flex items-center justify-between text-[11px] text-[#6F7169]">
          <span>
            Stage: <strong className="text-[#242821] capitalize">{stage.replace('_', ' ')}</strong>
          </span>
          {usage && (
            <span className="font-mono-code text-[10px]">
              {usage.total_tokens.toLocaleString()} tok
            </span>
          )}
        </div>

        {activeFilePath && (
          <button
            type="button"
            onClick={() => setAttachActiveFile((v) => !v)}
            className={`w-full text-left text-[10.5px] font-mono-code px-2 py-1 rounded-[6px] truncate flex items-center justify-between gap-1.5 cursor-pointer border ${
              attachActiveFile
                ? 'bg-[#EEF5F0] text-[#2F6340] border-[#CFE2D4]'
                : 'bg-[#F5F1EA] text-[#6F7169] border-transparent'
            }`}
            title="Toggle attaching the active editor file to AI context"
          >
            <span className="inline-flex items-center gap-1 truncate">
              <Paperclip size={10} /> {activeFilePath}
            </span>
            <span className="text-[9.5px] uppercase">{attachActiveFile ? 'Attached' : 'Attach'}</span>
          </button>
        )}

        {!status?.configured && status !== null && (
          <div className="p-2 rounded-[8px] bg-[#FDF4E7] border border-[#EBD5B3] text-[11px] text-[#7D4F1B] flex items-start gap-1.5">
            <AlertTriangle size={13} className="shrink-0 mt-0.5" />
            <span>
              Set <code className="font-mono-code">GEMINI_API_KEY</code> on the FastAPI server to enable live AI generation.
            </span>
          </div>
        )}
      </div>

      {/* Mode Toggles */}
      <div className="bg-white rounded-[12px] border border-[#E6DED1] p-2 space-y-1.5">
        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            onClick={() => setAiMode('chat')}
            className={`py-1 px-2 rounded-[7px] text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer ${
              aiMode === 'chat'
                ? 'bg-[#242821] text-white'
                : 'bg-[#F5F1EA] text-[#5C5E56] hover:text-[#242821]'
            }`}
          >
            <MessageSquare size={11} /> Chat Mode
          </button>
          <button
            type="button"
            onClick={() => setAiMode('agent')}
            className={`py-1 px-2 rounded-[7px] text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer ${
              aiMode === 'agent'
                ? 'bg-[#4A7C59] text-white'
                : 'bg-[#F5F1EA] text-[#5C5E56] hover:text-[#242821]'
            }`}
          >
            <Bot size={11} /> Agent Mode
          </button>
        </div>

        {aiMode === 'agent' && (
          <>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                onClick={() => setControlMode('autonomous')}
                className={`py-1 px-2 rounded-[7px] text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer ${
                  controlMode === 'autonomous'
                    ? 'bg-[#4A7C59] text-white'
                    : 'bg-[#F5F1EA] text-[#5C5E56] hover:text-[#242821]'
                }`}
              >
                <Bot size={11} /> Autonomous
              </button>
              <button
                type="button"
                onClick={() => setControlMode('interactive')}
                className={`py-1 px-2 rounded-[7px] text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer ${
                  controlMode === 'interactive'
                    ? 'bg-[#4A7C59] text-white'
                    : 'bg-[#F5F1EA] text-[#5C5E56] hover:text-[#242821]'
                }`}
              >
                <ShieldCheck size={11} /> Interactive
              </button>
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                onClick={() => setTargetMode('cloud')}
                className={`py-1 px-2 rounded-[7px] text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer ${
                  targetMode === 'cloud'
                    ? 'bg-[#242821] text-white'
                    : 'bg-[#F5F1EA] text-[#5C5E56] hover:text-[#242821]'
                }`}
              >
                <Cloud size={11} /> Cloud Run
              </button>
              <button
                type="button"
                onClick={() => setTargetMode('local')}
                className={`py-1 px-2 rounded-[7px] text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer ${
                  targetMode === 'local'
                    ? 'bg-[#242821] text-white'
                    : 'bg-[#F5F1EA] text-[#5C5E56] hover:text-[#242821]'
                }`}
              >
                <Laptop size={11} /> Local Agent
              </button>
            </div>
          </>
        )}
      </div>

      {/* Pending Approvals (Interactive Mode / Deletions) */}
      {pendingProposals.length > 0 && (
        <div className="bg-white rounded-[12px] border border-[#EBD5B3] p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#9A6324]">
              Pending Approvals ({pendingProposals.length})
            </span>
          </div>
          <div className="space-y-2">
            {pendingProposals.map((prop) => (
              <div
                key={prop.proposal_id}
                className="rounded-[8px] border border-[#E6DED1] bg-[#FAF8F4] p-2 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-1 text-[11px]">
                  <span className="font-mono-code font-medium text-[#242821] truncate">
                    {prop.action}: {prop.path}
                  </span>
                </div>
                {prop.summary && (
                  <p className="text-[10.5px] text-[#5C5E56]">{prop.summary}</p>
                )}
                {prop.diff_preview && (
                  <pre className="whitespace-pre-wrap font-mono-code text-[10px] bg-white border border-[#E6DED1] rounded-[6px] p-1.5 max-h-28 overflow-y-auto text-[#242821]">
                    {prop.diff_preview}
                  </pre>
                )}
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={resolvingProposalId === prop.proposal_id}
                    onClick={() => handleProposalDecision(prop.proposal_id, 'approve')}
                    className="flex-1 py-1 px-2 rounded-[6px] bg-[#4A7C59] text-white text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer disabled:opacity-50"
                  >
                    <Check size={11} /> Approve
                  </button>
                  <button
                    type="button"
                    disabled={resolvingProposalId === prop.proposal_id}
                    onClick={() => handleProposalDecision(prop.proposal_id, 'reject')}
                    className="flex-1 py-1 px-2 rounded-[6px] border border-[#E6DED1] bg-white text-[#5C5E56] text-[11px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer disabled:opacity-50"
                  >
                    <X size={11} /> Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Architecture Plan */}
      {planMarkdown && (
        <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3 space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
              Development Plan
            </span>
          </div>
          <pre className="whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-[#242821] max-h-44 overflow-y-auto">
            {planMarkdown}
          </pre>
        </div>
      )}

      {/* Implemented / Modified Files */}
      {implementedFiles.length > 0 && (
        <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
              Generated Files ({implementedFiles.length})
            </span>
            {onOpenPreview && (
              <button
                type="button"
                onClick={onOpenPreview}
                className="text-[10.5px] text-[#4A7C59] hover:underline inline-flex items-center gap-1 cursor-pointer"
              >
                <ExternalLink size={10} /> Web Preview
              </button>
            )}
          </div>
          <div className="space-y-1 max-h-32 overflow-y-auto">
            {implementedFiles.map((filePath) => (
              <button
                key={filePath}
                type="button"
                onClick={() => onOpenFilePath?.(filePath)}
                className="w-full text-left px-2 py-1 rounded-[6px] hover:bg-[#F5F1EA] text-[11px] font-mono-code text-[#242821] flex items-center gap-1.5 cursor-pointer"
              >
                <FileCode2 size={11} className="text-[#4A7C59] shrink-0" />
                <span className="truncate">{filePath}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* File Changes History with Diff Preview & Revert */}
      {fileChanges.length > 0 && (
        <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3 space-y-2">
          <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
            AI File Changes ({fileChanges.length})
          </span>
          <div className="space-y-1.5 max-h-44 overflow-y-auto">
            {fileChanges.slice(-10).reverse().map((chg) => (
              <div key={chg.change_id} className="rounded-[8px] border border-[#E6DED1] bg-[#FAF8F4] p-2 space-y-1">
                <div className="flex items-center justify-between gap-1.5">
                  <button
                    type="button"
                    onClick={() => setExpandedDiffId(expandedDiffId === chg.change_id ? null : chg.change_id)}
                    className="text-left text-[11px] font-mono-code text-[#242821] truncate hover:underline cursor-pointer"
                  >
                    {chg.action}: {chg.path}
                  </button>
                  {canEdit && !chg.reverted && (
                    <button
                      type="button"
                      disabled={revertingChangeId === chg.change_id}
                      onClick={() => handleRevertChange(chg.change_id)}
                      className="px-1.5 py-0.5 rounded-[5px] border border-[#E6DED1] bg-white text-[10px] text-[#5C5E56] hover:text-[#9E3528] inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                      title="Revert this AI change"
                    >
                      <RotateCcw size={10} /> Revert
                    </button>
                  )}
                  {chg.reverted && (
                    <span className="text-[9.5px] font-mono-code text-[#6F7169]">Reverted</span>
                  )}
                </div>
                {expandedDiffId === chg.change_id && chg.diff_preview && (
                  <pre className="whitespace-pre-wrap font-mono-code text-[10px] bg-white border border-[#E6DED1] rounded-[6px] p-1.5 max-h-32 overflow-y-auto text-[#242821]">
                    {chg.diff_preview}
                  </pre>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Sandboxed Terminal Output Viewer */}
      {terminalLogs.length > 0 && (
        <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3 space-y-1.5">
          <div className="flex items-center gap-1.5">
            <Terminal size={12} className="text-[#6F7169]" />
            <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
              Terminal Output ({terminalLogs.length})
            </span>
          </div>
          <div className="space-y-1.5 max-h-36 overflow-y-auto">
            {terminalLogs.slice(-5).map((log, i) => (
              <div key={`${log.command}-${i}`} className="rounded-[6px] bg-[#242821] text-[#FAF8F4] p-2 font-mono-code text-[10px]">
                <div className="flex items-center justify-between text-[#CFE2D4] mb-1">
                  <span className="truncate">$ {log.command}</span>
                  <span>exit {log.exit_code}</span>
                </div>
                {log.stdout && <pre className="whitespace-pre-wrap text-[#FAF8F4]">{log.stdout}</pre>}
                {log.stderr && <pre className="whitespace-pre-wrap text-[#F2C6BE]">{log.stderr}</pre>}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Live Tool & Progress Stream */}
      {events.length > 0 && (
        <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3 space-y-1.5">
          <div className="flex items-center gap-1.5">
            <Cpu size={12} className="text-[#6F7169]" />
            <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
              Agent Activity
            </span>
          </div>
          <div className="space-y-1 max-h-32 overflow-y-auto text-[10.5px] font-mono-code text-[#5C5E56]">
            {events.slice(-12).map((ev, idx) => (
              <div key={`${ev.type}-${idx}`} className="truncate">
                {ev.type === 'tool_call'
                  ? `→ ${ev.tool}(${Object.keys(ev.args || {}).join(', ')})`
                  : ev.type === 'file_changed'
                    ? `✓ ${ev.action}: ${ev.path}`
                    : ev.type === 'agent_turn'
                      ? `• Turn ${String((ev as unknown as { turn?: number }).turn ?? '')}`
                      : `• ${ev.type}`}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Conversation History */}
      {conversation.length > 0 && (
        <div className="bg-white rounded-[12px] border border-[#E6DED1] p-2.5 space-y-1.5">
          <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
            Conversation
          </span>
          <div className="space-y-2">
            {conversation.slice(-12).map((msg, idx) => (
              <div
                key={idx}
                className={`p-2 rounded-[8px] text-[11px] ${
                  msg.role === 'user'
                    ? 'bg-[#F5F1EA] text-[#242821]'
                    : 'bg-[#EEF5F0] text-[#242821]'
                }`}
              >
                <div className="font-mono-code text-[9.5px] uppercase text-[#6F7169] mb-0.5">
                  {msg.role}
                </div>
                <div className="whitespace-pre-wrap">{msg.content}</div>
              </div>
            ))}
          </div>
        </div>
      )}
      </div>

      {/* Fixed Bottom Chat Input Area */}
      <div className="shrink-0 border-t border-[#E6DED1] bg-[#FAF8F4] p-2.5 space-y-2">
        {canEdit && !running && (
          <div className="flex items-center gap-1 flex-wrap">
            <button
              type="button"
              onClick={() => applyQuickAction('explain')}
              className="px-2 py-0.5 rounded-[6px] bg-white border border-[#E6DED1] hover:bg-[#F5F1EA] text-[10px] font-medium text-[#4E5149] cursor-pointer"
            >
              Explain
            </button>
            <button
              type="button"
              onClick={() => applyQuickAction('fix')}
              className="px-2 py-0.5 rounded-[6px] bg-white border border-[#E6DED1] hover:bg-[#F5F1EA] text-[10px] font-medium text-[#4E5149] cursor-pointer"
            >
              Fix Bug
            </button>
            <button
              type="button"
              onClick={() => applyQuickAction('refactor')}
              className="px-2 py-0.5 rounded-[6px] bg-white border border-[#E6DED1] hover:bg-[#F5F1EA] text-[10px] font-medium text-[#4E5149] cursor-pointer"
            >
              Refactor
            </button>
          </div>
        )}

        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          disabled={(aiMode === 'agent' && !canEdit) || running}
          rows={2}
          placeholder={
            aiMode === 'chat'
              ? 'Ask a coding question or explain the selected file...'
              : canEdit
                ? 'Describe the app or feature to build with Gemini...'
                : 'Read-only access: Editor role required to run AI edits.'
          }
          className="w-full rounded-[8px] border border-[#E6DED1] bg-white px-2.5 py-1.5 text-[12px] text-[#242821] placeholder:text-[#8E8F87] focus:outline-none focus:border-[#4A7C59] resize-none"
        />

        <div className="flex flex-wrap items-center gap-1.5">
          {running ? (
            <>
              {activeTaskId && (
                <button
                  type="button"
                  onClick={handlePauseResume}
                  className="py-1.5 px-2.5 rounded-[8px] border border-[#E6DED1] bg-white text-[#242821] text-[11.5px] font-medium inline-flex items-center justify-center gap-1 cursor-pointer"
                >
                  {paused ? <Play size={11} /> : <Pause size={11} />} {paused ? 'Resume' : 'Pause'}
                </button>
              )}
              <button
                type="button"
                onClick={handleStop}
                className="flex-1 py-1.5 px-2.5 rounded-[8px] bg-[#C04B3E] text-white text-[11.5px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Square size={11} /> Stop
              </button>
            </>
          ) : aiMode === 'chat' ? (
            <button
              type="button"
              onClick={handleChatSend}
              disabled={!prompt.trim()}
              className="flex-1 py-1.5 px-2.5 rounded-[8px] bg-[#242821] text-white text-[11.5px] font-medium inline-flex items-center justify-center gap-1.5 disabled:opacity-50 cursor-pointer"
            >
              <Send size={11} /> Ask Chat
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={handlePlanOnly}
                disabled={!canEdit || !prompt.trim()}
                className="py-1.5 px-2.5 rounded-[8px] border border-[#E6DED1] bg-white text-[#242821] text-[11px] font-medium inline-flex items-center gap-1 disabled:opacity-50 cursor-pointer"
              >
                <ListChecks size={11} /> Plan
              </button>
              <button
                type="button"
                onClick={() => handleRunAgent(false)}
                disabled={!canEdit || !prompt.trim()}
                className="flex-1 py-1.5 px-2.5 rounded-[8px] bg-[#4A7C59] text-white text-[11.5px] font-medium inline-flex items-center justify-center gap-1.5 disabled:opacity-50 cursor-pointer"
              >
                <Send size={11} /> Build App
              </button>
              {conversation.length > 0 && (
                <button
                  type="button"
                  onClick={() => handleRunAgent(true)}
                  disabled={!canEdit}
                  className="py-1.5 px-2 rounded-[8px] border border-[#CFE2D4] bg-[#EEF5F0] text-[#3B6447] text-[11px] font-medium inline-flex items-center gap-1 disabled:opacity-50 cursor-pointer"
                  title="Continue implementing remaining tasks"
                >
                  <Play size={11} /> Continue
                </button>
              )}
            </>
          )}
        </div>

        {running && (
          <div className="flex items-center gap-1.5 text-[11px] text-[#4A7C59]">
            <Loader2 size={12} className="animate-spin" />
            <span>Gemini agent is working...</span>
          </div>
        )}

        {errorMsg && (
          <div className="p-2 rounded-[8px] bg-[#FCECE9] border border-[#F2C6BE] text-[11px] text-[#9E3528]">
            {errorMsg}
          </div>
        )}
      </div>
    </div>
  );
};
