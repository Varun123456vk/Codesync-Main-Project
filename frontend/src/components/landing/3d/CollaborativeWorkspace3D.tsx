import React, { useState } from 'react';
import { AlertTriangle, Bug, Edit3, FilePlus2 } from 'lucide-react';
import { Avatar, StatusBadge } from '../../common/TerraUI';
import { Tilt3DStage } from './Tilt3DStage';

const WORKSTATIONS = [
  {
    id: 'devA',
    name: 'Developer A',
    role: 'Editor',
    activity: 'Editing src/agent.py (Line 18)',
    detail: 'Updating Yjs CRDT buffer in real time without locking the project.',
    color: '#3B82F6',
    badge: 'Editing',
    icon: Edit3,
  },
  {
    id: 'devB',
    name: 'Developer B',
    role: 'Owner',
    activity: 'Debugging src/main.py (Rev 24)',
    detail: 'Stepping through an isolated snapshot while Dev A keeps coding.',
    color: '#B58C49',
    badge: 'Debugging',
    icon: Bug,
  },
  {
    id: 'devC',
    name: 'Developer C',
    role: 'Editor',
    activity: 'Creating src/database.py',
    detail: 'Adding PostgreSQL models synced immediately to the shared explorer.',
    color: '#4A7C59',
    badge: 'Creating Files',
    icon: FilePlus2,
  },
] as const;

export const CollaborativeWorkspace3D: React.FC = () => {
  const [hoveredId, setHoveredId] = useState<string>('devA');
  const activeDev = WORKSTATIONS.find((d) => d.id === hoveredId) ?? WORKSTATIONS[0];

  return (
    <div className="mt-12 space-y-6">
      {/* Interactive 3D Developer Workstations + Central Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
        {/* Three Interactive Developer Workstations */}
        <div className="lg:col-span-5 space-y-3">
          {WORKSTATIONS.map((dev) => {
            const Icon = dev.icon;
            const isActive = hoveredId === dev.id;
            return (
              <button
                key={dev.id}
                type="button"
                onMouseEnter={() => setHoveredId(dev.id)}
                onFocus={() => setHoveredId(dev.id)}
                onClick={() => setHoveredId(dev.id)}
                className={`w-full text-left rounded-[14px] border p-4 transition-all duration-200 cursor-pointer ${
                  isActive
                    ? 'bg-[#111714] border-[#4A7C59] text-white shadow-[0_14px_34px_rgba(24,32,28,0.18)] -translate-y-0.5'
                    : 'bg-white border-[#E6DED1] text-[#242821] hover:border-[#4A7C59]/45'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Avatar name={dev.name} size="sm" status="Online" />
                    <div className="min-w-0">
                      <div className="font-semibold text-[14px] truncate">{dev.name}</div>
                      <div
                        className={`text-[12px] font-mono-code truncate ${
                          isActive ? 'text-[#8CC9A2]' : 'text-[#6F7169]'
                        }`}
                      >
                        {dev.activity}
                      </div>
                    </div>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium shrink-0 ${
                      isActive
                        ? 'bg-[#223029] text-[#7CE3A0]'
                        : 'bg-[#FAF6F0] text-[#5C5E56] border border-[#E6DED1]'
                    }`}
                  >
                    <Icon size={11} />
                    {dev.badge}
                  </span>
                </div>
                {isActive && (
                  <p className="mt-2.5 text-[12px] text-[#C7D3CB] leading-relaxed border-t border-[#26332C] pt-2">
                    {dev.detail}
                  </p>
                )}
              </button>
            );
          })}
        </div>

        {/* Animated Sync Conduit */}
        <div className="hidden lg:flex lg:col-span-1 items-center justify-center">
          <svg aria-hidden="true" className="w-full h-44" viewBox="0 0 80 180" fill="none">
            <path
              d="M 4 28 C 36 28, 44 90, 76 90"
              stroke={hoveredId === 'devA' ? '#3B82F6' : '#4A7C59'}
              strokeWidth={hoveredId === 'devA' ? '2.5' : '1.4'}
              strokeOpacity={hoveredId === 'devA' ? '0.95' : '0.35'}
              className="codesync-packet-flow"
            />
            <path
              d="M 4 90 L 76 90"
              stroke={hoveredId === 'devB' ? '#F5C87A' : '#4A7C59'}
              strokeWidth={hoveredId === 'devB' ? '2.5' : '1.4'}
              strokeOpacity={hoveredId === 'devB' ? '0.95' : '0.35'}
              className="codesync-packet-flow"
            />
            <path
              d="M 4 152 C 36 152, 44 90, 76 90"
              stroke={hoveredId === 'devC' ? '#7CE3A0' : '#4A7C59'}
              strokeWidth={hoveredId === 'devC' ? '2.5' : '1.4'}
              strokeOpacity={hoveredId === 'devC' ? '0.95' : '0.35'}
              className="codesync-packet-flow"
            />
          </svg>
        </div>

        {/* Central 3D Project Workspace */}
        <div className="lg:col-span-6">
          <Tilt3DStage maxTiltDeg={3.5} baseRotateX={1.5}>
            <div className="rounded-[18px] border border-[#26332C] bg-[#111714] shadow-[0_22px_60px_rgba(24,32,28,0.22)] overflow-hidden text-[#E4EBE6]">
              <div className="px-4 py-2.5 bg-[#2A2216] border-b border-[#5E4725] flex items-center justify-between gap-2 text-[11.5px]">
                <div className="flex items-center gap-2 text-[#F5C87A]">
                  <AlertTriangle size={13} className="shrink-0" />
                  <span>
                    Focused stream: <strong className="text-white">{activeDev.name}</strong> —{' '}
                    {activeDev.activity}
                  </span>
                </div>
                <StatusBadge tone="amber">Rev 24 / Rev 25</StatusBadge>
              </div>

              <div className="p-4 sm:p-5 grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div
                  className={`rounded-[12px] border p-3.5 transition-colors ${
                    hoveredId === 'devA' || hoveredId === 'devC'
                      ? 'border-[#4A7C59] bg-[#18221D]'
                      : 'border-[#26332C] bg-[#161E1A]'
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] mb-2">
                    <span className="font-mono-code text-white">agent.py • Live Yjs</span>
                    <StatusBadge tone="green">Synced</StatusBadge>
                  </div>
                  <div className="font-mono-code text-[11.5px] leading-6 text-[#D4DFD8]">
                    <div>
                      <span className="text-[#8CC9A2]">def</span> sync_workspace():
                    </div>
                    <div className="pl-3">
                      db = connect_db()
                      <span className="ml-1.5 px-1.5 rounded bg-[#3B82F6] text-white text-[9.5px] font-sans">
                        Dev A
                      </span>
                    </div>
                    <div className="pl-3 text-[#7CE3A0]">+ database.py ready (Dev C)</div>
                  </div>
                </div>

                <div
                  className={`rounded-[12px] border p-3.5 transition-colors ${
                    hoveredId === 'devB'
                      ? 'border-[#B58C49] bg-[#221D15]'
                      : 'border-[#26332C] bg-[#161E1A]'
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] mb-2">
                    <span className="font-mono-code text-white">main.py • Snapshot</span>
                    <StatusBadge tone="amber">Rev 24</StatusBadge>
                  </div>
                  <div className="font-mono-code text-[11.5px] leading-6 text-[#D4DFD8]">
                    <div>
                      <span className="text-[#8CC9A2]">def</span> handle_req(p):
                    </div>
                    <div className="pl-3 bg-[#2B2415] border-l-2 border-[#F5C87A] -mx-3.5 px-6 text-white">
                      ok = validate(p)
                      <span className="ml-1 px-1.5 rounded bg-[#B58C49] text-white text-[9.5px] font-sans">
                        Dev B
                      </span>
                    </div>
                    <div className="pl-3 text-[#8FA195]">Isolated debug session</div>
                  </div>
                </div>
              </div>
            </div>
          </Tilt3DStage>
        </div>
      </div>
    </div>
  );
};
