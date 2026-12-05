import React from 'react';
import { CheckCircle2, Cloud, Laptop, ShieldCheck } from 'lucide-react';
import { StatusBadge } from '../common/TerraUI';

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
        {/* Section 9 — Cloud and Local Execution */}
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

          <div className="mt-12 grid grid-cols-1 lg:grid-cols-11 gap-5 items-stretch">
            {/* Cloud Execution */}
            <div className="lg:col-span-4 bg-white rounded-[16px] border border-[#E6DED1] p-6 shadow-(--shadow-card) space-y-4">
              <div className="flex items-center justify-between">
                <span className="w-10 h-10 rounded-[11px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
                  <Cloud size={20} />
                </span>
                <StatusBadge tone="green">Remote Sandbox</StatusBadge>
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

            {/* Central IDE Bridge */}
            <div className="lg:col-span-3 rounded-[16px] bg-[#111714] border border-[#26332C] p-5 text-[#E4EBE6] flex flex-col justify-center items-center text-center gap-3">
              <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#8CC9A2]">
                CodeSync IDE Switch
              </div>
              <div className="inline-flex items-center rounded-[9px] bg-[#18201C] border border-[#26332C] p-1 text-[12px]">
                <span className="px-3 py-1 rounded-[6px] bg-[#4A7C59] text-white font-semibold">
                  Cloud
                </span>
                <span className="px-3 py-1 rounded-[6px] text-[#C7D3CB]">Local</span>
              </div>
              <p className="text-[12px] text-[#8FA195] leading-relaxed">
                Switch execution targets per session while keeping Yjs collaboration and project
                permissions consistent.
              </p>
              <div className="inline-flex items-center gap-1.5 text-[11px] text-[#7CE3A0]">
                <ShieldCheck size={13} /> Authenticated &amp; Origin-Verified
              </div>
            </div>

            {/* Local Execution */}
            <div className="lg:col-span-4 bg-white rounded-[16px] border border-[#E6DED1] p-6 shadow-(--shadow-card) space-y-4">
              <div className="flex items-center justify-between">
                <span className="w-10 h-10 rounded-[11px] bg-[#FCF4E1] text-[#B58C49] flex items-center justify-center">
                  <Laptop size={20} />
                </span>
                <StatusBadge tone="amber">CodeSync Local Agent</StatusBadge>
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
                className="bg-white rounded-[13px] border border-[#E6DED1] p-4 shadow-(--shadow-card) flex items-start gap-3"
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
