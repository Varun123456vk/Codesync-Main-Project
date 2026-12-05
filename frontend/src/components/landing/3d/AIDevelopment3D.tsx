import React, { useState } from 'react';
import {
  CheckCircle2,
  Database,
  FolderTree,
  Lock,
  Server,
  Sparkles,
} from 'lucide-react';
import { Tilt3DStage } from './Tilt3DStage';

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

export const AIDevelopment3D: React.FC = () => {
  const [activeAiStep, setActiveAiStep] = useState(0);

  return (
    <div className="mt-12 space-y-8">
      {/* 3D Transformation Flow: Prompt -> Glowing Core -> Emerging Project Tree */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
        {/* Left: Floating 3D Prompt Panel */}
        <div className="lg:col-span-4">
          <Tilt3DStage maxTiltDeg={4} baseRotateX={1.5}>
            <div className="rounded-[16px] bg-white border border-[#E6DED1] p-5 shadow-[0_14px_35px_rgba(36,40,33,0.08)] space-y-3">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-[0.07em] text-[#4A7C59]">
                <span className="inline-flex items-center gap-1.5">
                  <Sparkles size={13} /> Prompt Input
                </span>
                <span className="text-[#8E9087]">Step {activeAiStep + 1}/8</span>
              </div>
              <p className="text-[13.5px] font-medium text-[#242821] leading-relaxed bg-[#FAF6F0] border border-[#E6DED1] rounded-[10px] p-3">
                &ldquo;Build a full-stack employee management system using React, FastAPI and
                PostgreSQL.&rdquo;
              </p>
              <div className="text-[11.5px] text-[#6F7169]">
                Active stage: <strong className="text-[#242821]">{AI_STEPS[activeAiStep]}</strong>
              </div>
            </div>
          </Tilt3DStage>
        </div>

        {/* Center: Glowing Project-Generation Core */}
        <div className="lg:col-span-2 flex flex-col items-center justify-center py-2">
          <div className="w-24 h-24 rounded-full bg-[#111714] border-2 border-[#4A7C59] flex flex-col items-center justify-center text-center codesync-core-pulse">
            <Sparkles size={22} className="text-[#7CE3A0]" />
            <span className="mt-1 text-[10px] font-mono-code text-[#C7D3CB] uppercase tracking-wider">
              AI Core
            </span>
          </div>
          <span className="mt-2 text-[11px] font-medium text-[#6F7169]">
            Plan → Structure → Build
          </span>
        </div>

        {/* Right: 3D Project Folder Structure Emerging */}
        <div className="lg:col-span-6">
          <Tilt3DStage maxTiltDeg={3.5} baseRotateX={1.5}>
            <div className="rounded-[16px] bg-[#111714] border border-[#26332C] p-5 text-[#E4EBE6] shadow-[0_22px_60px_rgba(24,32,28,0.22)]">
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
          </Tilt3DStage>
        </div>
      </div>

      {/* Interactive 8-Step Sequence Pills */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
        {AI_STEPS.map((step, idx) => {
          const selected = activeAiStep === idx;
          return (
            <button
              key={step}
              type="button"
              onClick={() => setActiveAiStep(idx)}
              className={`text-left px-3.5 py-2.5 rounded-[10px] text-[12.5px] font-medium flex items-center justify-between gap-2 transition-colors cursor-pointer ${
                selected
                  ? 'bg-[#4A7C59] text-white shadow-xs'
                  : 'bg-white text-[#4D5048] border border-[#E6DED1] hover:border-[#4A7C59]/45'
              }`}
            >
              <span>{step}</span>
              {selected && <CheckCircle2 size={14} className="shrink-0" />}
            </button>
          );
        })}
      </div>
    </div>
  );
};
