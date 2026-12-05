import React, { useState } from 'react';
import { CheckCircle2, Cloud, Laptop, ShieldCheck } from 'lucide-react';
import { StatusBadge } from '../../common/TerraUI';
import { Tilt3DStage } from './Tilt3DStage';

export const CloudLocalExecution3D: React.FC = () => {
  const [selectedEnv, setSelectedEnv] = useState<'cloud' | 'local'>('cloud');

  return (
    <div className="mt-12 grid grid-cols-1 lg:grid-cols-11 gap-5 items-stretch">
      {/* Cloud Execution Card */}
      <div
        onClick={() => setSelectedEnv('cloud')}
        className={`lg:col-span-4 rounded-[16px] border p-6 shadow-(--shadow-card) space-y-4 transition-all duration-300 cursor-pointer ${
          selectedEnv === 'cloud'
            ? 'bg-white border-[#4A7C59] shadow-[0_18px_42px_rgba(74,124,89,0.14)] -translate-y-1'
            : 'bg-white/85 border-[#E6DED1] opacity-85 hover:opacity-100'
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="w-10 h-10 rounded-[11px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
            <Cloud size={20} />
          </span>
          <StatusBadge tone={selectedEnv === 'cloud' ? 'green' : 'neutral'}>
            {selectedEnv === 'cloud' ? 'Active Target' : 'Remote Sandbox'}
          </StatusBadge>
        </div>
        <h3 className="text-[19px] font-semibold text-[#242821]">Cloud Execution</h3>
        <ul className="space-y-2.5 text-[13.5px] text-[#4D5048]">
          {[
            'Isolated remote execution environments',
            'Shared project access',
            'Managed language runtimes',
            'Controlled execution resources & timeouts',
            'Team collaboration without local setup',
          ].map((item) => (
            <li key={item} className="flex items-start gap-2">
              <CheckCircle2 size={15} className="text-[#4A7C59] shrink-0 mt-0.5" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* Central 3D CodeSync IDE Switch + Animated Data Packets */}
      <div className="lg:col-span-3 flex flex-col justify-center">
        <Tilt3DStage maxTiltDeg={4} baseRotateX={2}>
          <div className="rounded-[16px] bg-[#111714] border border-[#26332C] p-5 text-[#E4EBE6] flex flex-col justify-center items-center text-center gap-3 shadow-[0_18px_45px_rgba(24,32,28,0.22)]">
            <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#8CC9A2]">
              CodeSync 3D IDE Switch
            </div>

            <div className="inline-flex items-center rounded-[9px] bg-[#18201C] border border-[#26332C] p-1 text-[12px]">
              <button
                type="button"
                onClick={() => setSelectedEnv('cloud')}
                className={`px-3 py-1 rounded-[6px] transition-colors cursor-pointer ${
                  selectedEnv === 'cloud'
                    ? 'bg-[#4A7C59] text-white font-semibold'
                    : 'text-[#C7D3CB]'
                }`}
              >
                Cloud
              </button>
              <button
                type="button"
                onClick={() => setSelectedEnv('local')}
                className={`px-3 py-1 rounded-[6px] transition-colors cursor-pointer ${
                  selectedEnv === 'local'
                    ? 'bg-[#C4704E] text-white font-semibold'
                    : 'text-[#C7D3CB]'
                }`}
              >
                Local
              </button>
            </div>

            {/* Animated Packet Conduit */}
            <svg aria-hidden="true" className="w-full h-10" viewBox="0 0 220 40" fill="none">
              <line
                x1="10"
                y1="20"
                x2="100"
                y2="20"
                stroke={selectedEnv === 'cloud' ? '#7CE3A0' : '#35443B'}
                strokeWidth={selectedEnv === 'cloud' ? '2.5' : '1.5'}
                className={selectedEnv === 'cloud' ? 'codesync-packet-flow' : undefined}
              />
              <circle
                cx="110"
                cy="20"
                r="6"
                fill={selectedEnv === 'cloud' ? '#4A7C59' : '#C4704E'}
              />
              <line
                x1="120"
                y1="20"
                x2="210"
                y2="20"
                stroke={selectedEnv === 'local' ? '#F5B59B' : '#35443B'}
                strokeWidth={selectedEnv === 'local' ? '2.5' : '1.5'}
                className={selectedEnv === 'local' ? 'codesync-packet-flow' : undefined}
              />
            </svg>

            <p className="text-[12px] text-[#8FA195] leading-relaxed">
              {selectedEnv === 'cloud'
                ? 'Routing execution to isolated remote workspace containers.'
                : 'Routing execution via paired Local Agent to your installed runtimes.'}
            </p>
            <div className="inline-flex items-center gap-1.5 text-[11px] text-[#7CE3A0]">
              <ShieldCheck size={13} /> Authenticated &amp; Origin-Verified
            </div>
          </div>
        </Tilt3DStage>
      </div>

      {/* Local Execution Card */}
      <div
        onClick={() => setSelectedEnv('local')}
        className={`lg:col-span-4 rounded-[16px] border p-6 shadow-(--shadow-card) space-y-4 transition-all duration-300 cursor-pointer ${
          selectedEnv === 'local'
            ? 'bg-white border-[#C4704E] shadow-[0_18px_42px_rgba(196,112,78,0.14)] -translate-y-1'
            : 'bg-white/85 border-[#E6DED1] opacity-85 hover:opacity-100'
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="w-10 h-10 rounded-[11px] bg-[#FCF4E1] text-[#B58C49] flex items-center justify-center">
            <Laptop size={20} />
          </span>
          <StatusBadge tone={selectedEnv === 'local' ? 'amber' : 'neutral'}>
            {selectedEnv === 'local' ? 'Active Target' : 'CodeSync Local Agent'}
          </StatusBadge>
        </div>
        <h3 className="text-[19px] font-semibold text-[#242821]">Local Execution</h3>
        <ul className="space-y-2.5 text-[13.5px] text-[#4D5048]">
          {[
            'Lightweight CodeSync Local Agent on your computer',
            'Uses compilers & runtimes installed locally',
            'Access strictly to approved local workspaces',
            'Real local runtime version detection',
            'One-time pairing code & short-lived Bearer auth',
          ].map((item) => (
            <li key={item} className="flex items-start gap-2">
              <CheckCircle2 size={15} className="text-[#B58C49] shrink-0 mt-0.5" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
};
