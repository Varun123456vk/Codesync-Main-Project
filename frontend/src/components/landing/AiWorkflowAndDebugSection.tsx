import React, { Suspense, lazy } from 'react';
import { StatusBadge } from '../common/TerraUI';

const AIDevelopment3D = lazy(() =>
  import('./3d/AIDevelopment3D').then((m) => ({ default: m.AIDevelopment3D }))
);
const ConcurrentDebugging3D = lazy(() =>
  import('./3d/ConcurrentDebugging3D').then((m) => ({ default: m.ConcurrentDebugging3D }))
);

export const AiWorkflowAndDebugSection: React.FC = () => {
  return (
    <>
      {/* Section 7 — 3D AI Development Section */}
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

          <Suspense
            fallback={
              <div className="mt-12 h-[320px] rounded-[16px] border border-[#E6DED1] bg-white terra-skeleton" />
            }
          >
            <AIDevelopment3D />
          </Suspense>
        </div>
      </section>

      {/* Section 8 — 3D Concurrent Debugging Section */}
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

          <Suspense
            fallback={
              <div className="mt-12 h-[280px] rounded-[16px] border border-[#E6DED1] bg-[#F5F1EA] terra-skeleton" />
            }
          >
            <ConcurrentDebugging3D />
          </Suspense>
        </div>
      </section>
    </>
  );
};
