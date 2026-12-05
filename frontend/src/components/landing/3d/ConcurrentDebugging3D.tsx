import React, { useState } from 'react';
import { AlertTriangle, Bug, GitBranch, Play, RefreshCw } from 'lucide-react';
import { StatusBadge } from '../../common/TerraUI';
import { Tilt3DStage } from './Tilt3DStage';

export const ConcurrentDebugging3D: React.FC = () => {
  const [debugRevision, setDebugRevision] = useState<'rev24' | 'rev25'>('rev24');

  return (
    <div className="mt-12 grid grid-cols-1 lg:grid-cols-11 gap-5 items-center">
      {/* Left: Developer A Live Editing Workstation */}
      <div className="lg:col-span-5">
        <Tilt3DStage maxTiltDeg={3.5} baseRotateX={1.5}>
          <div className="rounded-[16px] border border-[#E6DED1] bg-white p-5 shadow-[0_16px_40px_rgba(36,40,33,0.08)] space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-[11px] font-semibold uppercase tracking-[0.07em] text-[#4A7C59]">
                  Developer A • Shared Editor
                </span>
                <h3 className="text-[16px] font-semibold text-[#242821] mt-0.5">
                  Editing Shared Source Code
                </h3>
              </div>
              <StatusBadge tone="green">Revision 25</StatusBadge>
            </div>
            <div className="rounded-[11px] bg-[#111714] border border-[#26332C] p-4 font-mono-code text-[12px] text-[#D4DFD8] leading-6">
              <div>
                <span className="text-[#8CC9A2]">def</span> compute_payroll(hours, rate):
              </div>
              <div className="pl-4 bg-[#1E3326] border-l-2 border-[#7CE3A0] -mx-4 px-6 text-white">
                overtime = max(0, hours - 40) * rate * 1.5
                <span className="ml-2 px-1.5 rounded bg-[#4A7C59] text-[10px] font-sans">
                  Dev A cursor
                </span>
              </div>
              <div className="pl-4">
                <span className="text-[#8CC9A2]">return</span> (min(hours, 40) * rate) + overtime
              </div>
            </div>
          </div>
        </Tilt3DStage>
      </div>

      {/* Center: 3D Dual-Stream Project Hub */}
      <div className="lg:col-span-1 flex flex-col items-center justify-center gap-2 py-2">
        <div className="w-12 h-12 rounded-[14px] bg-[#111714] border border-[#4A7C59] text-[#7CE3A0] flex items-center justify-center shadow-md">
          <GitBranch size={18} />
        </div>
        <span className="text-[10.5px] font-mono-code text-[#6F7169] text-center">
          Sync vs Debug
        </span>
      </div>

      {/* Right: Developer B Isolated Debugging Workstation */}
      <div className="lg:col-span-5">
        <Tilt3DStage maxTiltDeg={3.5} baseRotateX={1.5}>
          <div className="rounded-[16px] border border-[#26332C] bg-[#111714] p-5 text-[#E4EBE6] shadow-[0_22px_60px_rgba(24,32,28,0.24)] space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <span className="text-[11px] font-semibold uppercase tracking-[0.07em] text-[#F5C87A] inline-flex items-center gap-1">
                  <Bug size={12} /> Developer B • Isolated Debugger
                </span>
                <h3 className="text-[16px] font-semibold text-white mt-0.5">
                  Debugging Immutable Snapshot
                </h3>
              </div>
              <StatusBadge tone={debugRevision === 'rev24' ? 'amber' : 'green'}>
                {debugRevision === 'rev24'
                  ? 'Debug Revision 24 (Stale)'
                  : 'Debug Revision 25 (Synced)'}
              </StatusBadge>
            </div>

            {debugRevision === 'rev24' && (
              <div className="rounded-[10px] bg-[#2A2216] border border-[#5E4725] p-3 text-[12px] text-[#F5C87A] space-y-2.5">
                <div className="flex items-start gap-2">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <span>
                    Code changed since debug session started (Debug rev 24 vs Current rev 25).
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setDebugRevision('rev24')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#3B2E1A] border border-[#735629] text-white text-[11px] font-medium cursor-pointer"
                  >
                    <Play size={10} /> Continue Old Snapshot
                  </button>
                  <button
                    type="button"
                    onClick={() => setDebugRevision('rev25')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#4A7C59] hover:bg-[#3D684A] text-white text-[11px] font-medium cursor-pointer"
                  >
                    <RefreshCw size={10} /> Restart With Latest Source
                  </button>
                </div>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3 font-mono-code text-[11.5px]">
              <div className="rounded-[9px] bg-[#18201C] border border-[#26332C] p-3">
                <div className="text-[#7D9184] text-[10px] uppercase mb-1">Variables</div>
                <div className="flex justify-between">
                  <span className="text-[#8CC9A2]">hours</span>
                  <span>45</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#8CC9A2]">rate</span>
                  <span>60</span>
                </div>
              </div>
              <div className="rounded-[9px] bg-[#18201C] border border-[#26332C] p-3">
                <div className="text-[#7D9184] text-[10px] uppercase mb-1">Breakpoints</div>
                <div className="text-[#F5C87A]">● payroll.py : L2</div>
                <div className="text-[#8FA195] mt-0.5">
                  {debugRevision === 'rev25' ? 'Synced to rev 25' : 'Stepping rev 24'}
                </div>
              </div>
            </div>
          </div>
        </Tilt3DStage>
      </div>
    </div>
  );
};
