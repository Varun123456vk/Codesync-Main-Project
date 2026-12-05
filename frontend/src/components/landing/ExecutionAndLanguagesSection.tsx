import React, { Suspense, lazy } from 'react';

const CloudLocalExecution3D = lazy(() =>
  import('./3d/CloudLocalExecution3D').then((m) => ({ default: m.CloudLocalExecution3D }))
);

const LANGUAGES = [
  { name: 'Python', badge: 'Py', color: 'bg-[#E8F3EB] text-[#2F6340]', capabilities: 'Edit • Execute • Debug (bdb)', status: 'Verified' },
  { name: 'JavaScript', badge: 'JS', color: 'bg-[#FCF4E1] text-[#8E6826]', capabilities: 'Edit • Execute • Debug (CDP w/ Docker)', status: 'Verified' },
  { name: 'TypeScript', badge: 'TS', color: 'bg-[#E9F1FB] text-[#2E5D94]', capabilities: 'Edit • Execute (with tsc/tsx)', status: 'Verified' },
  { name: 'HTML', badge: 'HTML', color: 'bg-[#FDECEB] text-[#B33A34]', capabilities: 'Edit • Sandboxed Live Preview', status: 'Preview Ready' },
  { name: 'CSS', badge: 'CSS', color: 'bg-[#E9F1FB] text-[#2E5D94]', capabilities: 'Edit • Linked Preview Styles', status: 'Preview Ready' },
  { name: 'React', badge: 'JSX', color: 'bg-[#E9F1FB] text-[#2E5D94]', capabilities: 'Edit • Vite Project Config', status: 'Verified' },
  { name: 'Node.js', badge: 'Node', color: 'bg-[#E8F3EB] text-[#2F6340]', capabilities: 'Edit • Execute • npm', status: 'Verified' },
  { name: 'Java', badge: 'Java', color: 'bg-[#F0ECE4] text-[#5C5E56]', capabilities: 'Edit • Compile/Run (requires JDK)', status: 'Toolchain Ready' },
  { name: 'C', badge: 'C', color: 'bg-[#F0ECE4] text-[#5C5E56]', capabilities: 'Edit • Compile/Run (requires GCC)', status: 'Toolchain Ready' },
  { name: 'C++', badge: 'C++', color: 'bg-[#F0ECE4] text-[#5C5E56]', capabilities: 'Edit • Compile/Run (requires G++)', status: 'Toolchain Ready' },
  { name: 'Go', badge: 'Go', color: 'bg-[#F0ECE4] text-[#5C5E56]', capabilities: 'Edit • go run (requires Go)', status: 'Toolchain Ready' },
  { name: 'PHP', badge: 'PHP', color: 'bg-[#F0ECE4] text-[#5C5E56]', capabilities: 'Edit • Execute (requires PHP)', status: 'Toolchain Ready' },
  { name: 'C#', badge: 'C#', color: 'bg-[#F0ECE4] text-[#5C5E56]', capabilities: 'Edit • dotnet run (requires .NET)', status: 'Toolchain Ready' },
] as const;

export const ExecutionAndLanguagesSection: React.FC = () => {
  return (
    <section id="developers" className="py-16 sm:py-24 bg-[#F5F1EA] border-y border-[#E6DED1]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-20">
        {/* Section 9 — 3D Cloud and Local Execution */}
        <div>
          <div className="max-w-2xl mx-auto text-center">
            <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
              Your Environment. Your Workflow.
            </h2>
            <p className="mt-3.5 text-[15.5px] text-[#6F7169] leading-relaxed">
              Choose where your code runs without changing how your team collaborates. Local
              execution requires installing and pairing the authenticated CodeSync Local Agent.
            </p>
          </div>

          <Suspense
            fallback={
              <div className="mt-12 h-[260px] rounded-[16px] border border-[#E6DED1] bg-white terra-skeleton" />
            }
          >
            <CloudLocalExecution3D />
          </Suspense>
        </div>

        {/* Section 10 — Language Support Section */}
        <div>
          <div className="max-w-2xl mx-auto text-center">
            <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
              Your Languages. One Collaborative Workspace.
            </h2>
            <p className="mt-3.5 text-[15.5px] text-[#6F7169] leading-relaxed">
              Automatic Monaco syntax detection and project-aware build rules across 13+ languages.
              Execution availability reflects verified host or Local Agent toolchains.
            </p>
          </div>

          <div className="mt-10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            {LANGUAGES.map((lang) => (
              <div
                key={lang.name}
                className="bg-white rounded-[13px] border border-[#E6DED1] p-4 shadow-(--shadow-card) flex items-start gap-3 hover:-translate-y-0.5 hover:border-[#4A7C59]/45 transition-all duration-200"
              >
                <div
                  className={`w-10 h-10 rounded-[10px] ${lang.color} font-mono-code text-[11px] font-bold flex items-center justify-center shrink-0`}
                >
                  {lang.badge}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-[14px] font-semibold text-[#242821]">{lang.name}</h3>
                    <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-[#FAF6F0] border border-[#E6DED1] text-[#6F7169] shrink-0">
                      {lang.status}
                    </span>
                  </div>
                  <p className="mt-1 text-[11.5px] text-[#6F7169] leading-snug">
                    {lang.capabilities}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
};
