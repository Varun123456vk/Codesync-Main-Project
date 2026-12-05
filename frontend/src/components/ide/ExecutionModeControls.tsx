import React, { useState } from 'react';
import { Cloud, Cpu, Laptop, Link2, RefreshCw, ShieldCheck, X } from 'lucide-react';
import type { ProjectBuildInfo, RuntimeProbeInfo } from '../../types';
import type { LocalRuntimeInfo } from '../../services/localAgent';

interface ExecutionModeControlsProps {
  mode: 'cloud' | 'local';
  onModeChange: (mode: 'cloud' | 'local') => void;
  cloudRuntimes: RuntimeProbeInfo[];
  dockerAvailable: boolean;
  localConnected: boolean;
  localRuntimes: LocalRuntimeInfo[];
  localWorkspace: string | null;
  localError: string | null;
  onPairLocalAgent: (code: string) => Promise<void>;
  onRefreshRuntimes: () => Promise<void>;
  buildInfo: ProjectBuildInfo | null;
  selectedEntryFile: string;
  onSelectEntryFile: (path: string) => void;
}

export const ExecutionModeControls: React.FC<ExecutionModeControlsProps> = ({
  mode,
  onModeChange,
  cloudRuntimes,
  dockerAvailable,
  localConnected,
  localRuntimes,
  localWorkspace,
  localError,
  onPairLocalAgent,
  onRefreshRuntimes,
  buildInfo,
  selectedEntryFile,
  onSelectEntryFile,
}) => {
  const [openPanel, setOpenPanel] = useState(false);
  const [pairingCode, setPairingCode] = useState('');
  const [pairingBusy, setPairingBusy] = useState(false);
  const [pairErr, setPairErr] = useState<string | null>(null);

  const handlePair = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pairingCode.trim()) return;
    setPairingBusy(true);
    setPairErr(null);
    try {
      await onPairLocalAgent(pairingCode.trim());
      setPairingCode('');
    } catch (err: any) {
      setPairErr(err?.message || 'Failed to pair Local Agent.');
    } finally {
      setPairingBusy(false);
    }
  };

  const entryOptions = buildInfo?.entry_points ?? [];

  return (
    <div className="relative flex items-center gap-1.5">
      {entryOptions.length > 0 && (
        <select
          aria-label="Execution Entry Point"
          value={selectedEntryFile}
          onChange={(e) => onSelectEntryFile(e.target.value)}
          className="hidden md:block max-w-[165px] px-2 py-1 rounded-[7px] bg-[#2B3028] border border-[#3E4539] text-[#E6E3DC] text-[11px] font-mono-code focus:outline-none focus:border-[#4A7C59]"
          title="Select project entry point to run"
        >
          {entryOptions.map((ep) => (
            <option key={ep.path} value={ep.path}>
              {ep.path} ({ep.language})
            </option>
          ))}
        </select>
      )}

      <div
        className="inline-flex items-center rounded-[7px] bg-[#2B3028] border border-[#3E4539] p-0.5 text-[11px]"
        role="group"
        aria-label="Execution Mode"
      >
        <button
          type="button"
          onClick={() => onModeChange('cloud')}
          className={`inline-flex items-center gap-1 px-2 py-1 rounded-[5px] transition-colors cursor-pointer ${
            mode === 'cloud'
              ? 'bg-[#4A7C59] text-white font-semibold'
              : 'text-[#C2C0B8] hover:text-white'
          }`}
          title="Cloud Execution (Isolated Remote Workspace)"
        >
          <Cloud size={11} />
          <span className="hidden sm:inline">Cloud</span>
        </button>
        <button
          type="button"
          onClick={() => {
            onModeChange('local');
            if (!localConnected) setOpenPanel(true);
          }}
          className={`inline-flex items-center gap-1 px-2 py-1 rounded-[5px] transition-colors cursor-pointer ${
            mode === 'local'
              ? 'bg-[#C4704E] text-white font-semibold'
              : 'text-[#C2C0B8] hover:text-white'
          }`}
          title="Local Execution (Your Computer via CodeSync Local Agent)"
        >
          <Laptop size={11} />
          <span className="hidden sm:inline">Local</span>
          {mode === 'local' && (
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                localConnected ? 'bg-[#7CE3A0]' : 'bg-[#FCD34D]'
              }`}
            />
          )}
        </button>
      </div>

      <button
        type="button"
        onClick={() => setOpenPanel((v) => !v)}
        className="inline-flex items-center gap-1 px-2 py-1 rounded-[7px] bg-[#2B3028] border border-[#3E4539] text-[#C2C0B8] hover:text-white text-[11px] cursor-pointer"
        title="Inspect installed runtimes & Local Agent connection"
      >
        <Cpu size={12} />
        <span className="hidden lg:inline">Runtimes</span>
      </button>

      {openPanel && (
        <div className="absolute right-0 top-9 z-50 w-[360px] max-w-[92vw] rounded-[12px] bg-[#232720] border border-[#3E4539] shadow-2xl p-3.5 text-[#EFECE6] space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-[12.5px] font-semibold">
              {mode === 'cloud' ? (
                <>
                  <Cloud size={14} className="text-[#7CE3A0]" />
                  <span>Cloud Execution Runtimes</span>
                </>
              ) : (
                <>
                  <Laptop size={14} className="text-[#F5B59B]" />
                  <span>CodeSync Local Agent</span>
                </>
              )}
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => void onRefreshRuntimes()}
                className="p-1 rounded hover:bg-[#2F352C] text-[#A8ABA2] cursor-pointer"
                title="Refresh runtime detection"
              >
                <RefreshCw size={12} />
              </button>
              <button
                type="button"
                onClick={() => setOpenPanel(false)}
                className="p-1 rounded hover:bg-[#2F352C] text-[#A8ABA2] cursor-pointer"
              >
                <X size={13} />
              </button>
            </div>
          </div>

          {mode === 'local' && (
            <div className="rounded-[9px] bg-[#1A1D18] border border-[#343A30] p-2.5 space-y-2">
              <div className="flex items-center justify-between text-[11.5px]">
                <span className="text-[#A8ABA2]">Connection Status</span>
                <span
                  className={`font-semibold ${
                    localConnected ? 'text-[#7CE3A0]' : 'text-[#FCD34D]'
                  }`}
                >
                  {localConnected ? 'Paired & Connected' : 'Disconnected'}
                </span>
              </div>
              {localWorkspace && (
                <div className="text-[11px] font-mono-code text-[#A8ABA2] truncate" title={localWorkspace}>
                  Workspace: {localWorkspace}
                </div>
              )}
              {(localError || pairErr) && (
                <div className="text-[11px] text-[#FCA5A5] bg-[#3B1E1E] border border-[#7F1D1D] rounded px-2 py-1">
                  {pairErr || localError}
                </div>
              )}
              <form onSubmit={handlePair} className="flex items-center gap-1.5">
                <input
                  type="text"
                  value={pairingCode}
                  onChange={(e) => setPairingCode(e.target.value)}
                  placeholder="Pairing code (e.g. CS-A1B2C3)"
                  className="flex-1 px-2 py-1 rounded bg-[#232720] border border-[#3E4539] text-[11.5px] font-mono-code text-white focus:outline-none focus:border-[#C4704E]"
                />
                <button
                  type="submit"
                  disabled={pairingBusy}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#C4704E] hover:bg-[#B3603E] text-white text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                >
                  <Link2 size={11} />
                  <span>{pairingBusy ? 'Pairing...' : 'Pair'}</span>
                </button>
              </form>
              <div className="text-[10.5px] text-[#8E9289]">
                Start the agent locally: <code className="text-[#D4D2CA]">python local-agent/agent.py</code>
              </div>
            </div>
          )}

          {mode === 'cloud' && (
            <div className="flex items-center justify-between text-[11px] rounded-[8px] bg-[#1A1D18] border border-[#343A30] px-2.5 py-1.5">
              <span className="flex items-center gap-1.5 text-[#C2C0B8]">
                <ShieldCheck size={12} className="text-[#7CE3A0]" />
                Isolated Subprocess Sandbox
              </span>
              <span className="text-[#8E9289]">
                Docker: {dockerAvailable ? 'Available' : 'Not Installed'}
              </span>
            </div>
          )}

          <div className="max-h-[220px] overflow-y-auto space-y-1 pr-1">
            {(mode === 'cloud' ? cloudRuntimes : localRuntimes).map((rt) => (
              <div
                key={rt.id}
                className="flex items-center justify-between gap-2 px-2 py-1.5 rounded-[7px] bg-[#1A1D18] text-[11.5px]"
                title={'install_hint' in rt ? rt.install_hint : ''}
              >
                <span className="font-medium text-[#EFECE6]">{rt.display_name}</span>
                <span
                  className={`text-[10.5px] font-mono-code truncate max-w-[180px] ${
                    rt.installed ? 'text-[#7CE3A0]' : 'text-[#8E9289]'
                  }`}
                >
                  {rt.installed ? rt.version || rt.status_label : 'Not Installed'}
                </span>
              </div>
            ))}
            {mode === 'local' && localRuntimes.length === 0 && (
              <div className="text-[11.5px] text-[#8E9289] py-2 text-center">
                Pair the CodeSync Local Agent to inspect runtimes installed on your computer.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
