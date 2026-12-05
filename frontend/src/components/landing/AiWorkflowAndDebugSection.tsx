import React, { useState } from 'react';
import {
  AlertTriangle,
  Bug,
  CheckCircle2,
  Database,
  FolderTree,
  Lock,
  Play,
  RefreshCw,
  Server,
  Sparkles,
} from 'lucide-react';
import { StatusBadge } from '../common/TerraUI';

const AI_STEPS = [
  '1. Describe application requirements',
  '2. Generate the implementation plan',
  '3. Create project structure',
  '4. Generate and edit multiple files',
  '5. Install required dependencies',
  '6. Execute and test the application',
  '7. Inspect and fix errors',
  '8. Preview the finished application',
] as const;

export const AiWorkflowAndDebugSection: React.FC = () => {
  const [activeAiStep, setActiveAiStep] = useState(0);
  const [debugRevision, setDebugRevision] = useState<'rev24' | 'rev25'>('rev24');

  return (
    <>
      {/* Section 7 — AI Development Section */}
      <section className="py-16 sm:py-24 bg-[#F5F1EA] border-y border-[#E6DED1]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mx-auto text-center">
            <div className="inline-flex items-center gap-1.5 mb-3">
              <StatusBadge tone="amber">Planned Agent Workflow</StatusBadge>
            </div>
            <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
              From an Idea to an Entire Application.
            </h2>
            <p className="mt-3.5 text-[15.5px] text-[#6F7169] leading-relaxed">
              Describe what you want to build. CodeSync&apos;s development agent architecture is
              designed to plan the structure, organize files, configure dependencies, and verify
              execution inside the collaborative workspace.
            </p>
          </div>

          <div className="mt-12 grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left: 8-Step Interactive Workflow */}
            <div className="lg:col-span-5 bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-[0.07em] text-[#6F7169] mb-3">
                8-Step Project Workflow
              </div>
              {AI_STEPS.map((step, idx) => {
                const selected = activeAiStep === idx;
                return (
                  <button
                    key={step}
                    type="button"
                    onClick={() => setActiveAiStep(idx)}
                    className={`w-full text-left px-3 py-2 rounded-[9px] text-[13px] font-medium flex items-center justify-between transition-colors cursor-pointer ${
                      selected
                        ? 'bg-[#E8F3EB] text-[#2F6340] border border-[#CBEAD2]'
                        : 'bg-[#FAF6F0] text-[#4D5048] hover:bg-[#EFEAE0] border border-transparent'
                    }`}
                  >
                    <span>{step}</span>
                    {selected && <CheckCircle2 size={14} className="text-[#4A7C59] shrink-0" />}
                  </button>
                );
              })}
            </div>

            {/* Right: Prompt & Resulting Full-Stack Structure */}
            <div className="lg:col-span-7 bg-[#111714] rounded-[16px] border border-[#26332C] p-5 sm:p-6 text-[#E4EBE6] shadow-lg space-y-5">
              <div className="rounded-[12px] bg-[#18201C] border border-[#26332C] p-4">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="inline-flex items-center gap-1.5 text-[11px] uppercase tracking-[0.07em] text-[#8CC9A2] font-semibold">
                    <Sparkles size={12} /> Project Specification
                  </span>
                  <span className="text-[11px] text-[#8FA195]">Step {activeAiStep + 1} of 8</span>
                </div>
                <p className="text-[13.5px] text-white font-medium">
                  &ldquo;Build a full-stack employee management system using React, FastAPI and
                  PostgreSQL.&rdquo;
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12px]">
                <div className="rounded-[11px] bg-[#161E1A] border border-[#26332C] p-3.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 font-semibold text-[#8CC9A2]">
                    <FolderTree size={13} /> Frontend Directory
                  </div>
                  <div className="font-mono-code text-[11px] text-[#C7D3CB] space-y-0.5">
                    <div>frontend/src/pages/EmployeesPage.tsx</div>
                    <div>frontend/src/services/api.ts</div>
                    <div>frontend/package.json</div>
                  </div>
                </div>

                <div className="rounded-[11px] bg-[#161E1A] border border-[#26332C] p-3.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 font-semibold text-[#8CC9A2]">
                    <Server size={13} /> Backend Directory
                  </div>
                  <div className="font-mono-code text-[11px] text-[#C7D3CB] space-y-0.5">
                    <div>backend/app/main.py</div>
                    <div>backend/app/routes/employees.py</div>
                    <div>backend/requirements.txt</div>
                  </div>
                </div>

                <div className="rounded-[11px] bg-[#161E1A] border border-[#26332C] p-3.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 font-semibold text-[#F5C87A]">
                    <Database size={13} /> Database Configuration
                  </div>
                  <div className="font-mono-code text-[11px] text-[#C7D3CB] space-y-0.5">
                    <div>backend/app/db/database.py</div>
                    <div>backend/alembic/versions/init.py</div>
                  </div>
                </div>

                <div className="rounded-[11px] bg-[#161E1A] border border-[#26332C] p-3.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 font-semibold text-[#93C5FD]">
                    <Lock size={13} /> Authentication Module
                  </div>
                  <div className="font-mono-code text-[11px] text-[#C7D3CB] space-y-0.5">
                    <div>backend/app/core/supabase_auth.py</div>
                    <div>frontend/src/context/AuthContext.tsx</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Section 8 — Concurrent Debugging Section */}
      <section className="py-16 sm:py-24 bg-[#FAF6F0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mx-auto text-center">
            <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
              Debug Without Blocking Development.
            </h2>
            <p className="mt-3.5 text-[15.5px] text-[#6F7169] leading-relaxed">
              Your team should never have to stop coding because someone else is debugging. Shared
              source synchronization and isolated debugger execution operate independently.
            </p>
          </div>

          <div className="mt-12 grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Left Side: Developer A Editing */}
            <div className="rounded-[16px] border border-[#E6DED1] bg-white p-5 shadow-(--shadow-card) space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-[0.07em] text-[#4A7C59]">
                    Developer A • Shared Editor
                  </span>
                  <h3 className="text-[16px] font-semibold text-[#242821] mt-0.5">
                    Editing Shared Source Code
                  </h3>
                </div>
                <StatusBadge tone="green">Latest Revision 25</StatusBadge>
              </div>
              <ul className="text-[13px] text-[#6F7169] space-y-1">
                <li>• Updating functions and creating files in real time</li>
                <li>• Live synchronized Yjs cursor across team browsers</li>
              </ul>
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

            {/* Right Side: Developer B Debugging Snapshot */}
            <div className="rounded-[16px] border border-[#26332C] bg-[#111714] p-5 text-[#E4EBE6] shadow-lg space-y-4">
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
                  {debugRevision === 'rev24' ? 'Debug Revision 24 (Stale)' : 'Debug Revision 25 (Synced)'}
                </StatusBadge>
              </div>

              {debugRevision === 'rev24' && (
                <div className="rounded-[10px] bg-[#2A2216] border border-[#5E4725] p-3 text-[12px] text-[#F5C87A] space-y-2.5">
                  <div className="flex items-start gap-2">
                    <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                    <span>
                      Code changed since this debug session started (Debug rev 24 vs Latest rev 25).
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
          </div>
        </div>
      </section>
    </>
  );
};
