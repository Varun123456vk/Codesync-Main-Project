import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bug,
  CheckCircle2,
  Cloud,
  FileCode2,
  FolderOpen,
  Laptop,
  Pause,
  Play,
  Sparkles,
  Square,
  Terminal as TerminalIcon,
  Users,
} from 'lucide-react';
import { Avatar } from '../common/TerraUI';

interface HeroSectionProps {
  isAuthenticated: boolean;
}

const CAPABILITIES = [
  { icon: Users, label: 'Real-Time Collaboration' },
  { icon: Sparkles, label: 'AI-Powered Development' },
  { icon: Bug, label: 'Concurrent Debugging' },
  { icon: Cloud, label: 'Cloud + Local Execution' },
] as const;

export const HeroSection: React.FC<HeroSectionProps> = ({ isAuthenticated }) => {
  const [heroMode, setHeroMode] = useState<'cloud' | 'local'>('cloud');

  const scrollToDemo = () => {
    const el = document.getElementById('collaboration-showcase');
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <section id="product" className="relative pt-12 pb-16 sm:pt-16 sm:pb-24 overflow-hidden">
      <div
        className="pointer-events-none absolute inset-x-0 -top-24 h-[420px] opacity-60"
        style={{
          background:
            'radial-gradient(60% 60% at 50% 0%, rgba(74, 124, 89, 0.14) 0%, rgba(250, 246, 240, 0) 100%)',
        }}
      />

      <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="max-w-3xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-[#E8F3EB] border border-[#CBEAD2] text-[#2F6340] text-[11px] font-semibold tracking-[0.08em] uppercase mb-5">
            <span className="w-1.5 h-1.5 rounded-full bg-[#4A7C59]" />
            The Next Generation of Collaborative Development
          </div>

          <h1 className="font-serif-editorial text-[36px] sm:text-[52px] lg:text-[58px] font-semibold tracking-tight text-[#242821] leading-[1.08]">
            Your Entire Development Team.{' '}
            <span className="text-[#4A7C59]">One Intelligent IDE.</span>
          </h1>

          <p className="mt-5 text-[16px] sm:text-[18px] text-[#6F7169] leading-relaxed max-w-2xl mx-auto">
            Build complete applications with AI, collaborate with developers in real time, debug
            concurrently, and execute projects in the cloud or on your local machine.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link
              to={isAuthenticated ? '/dashboard' : '/register'}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-[11px] bg-[#4A7C59] hover:bg-[#3D684A] text-white text-[14px] font-medium shadow-sm transition-all terra-pressable"
            >
              <span>{isAuthenticated ? 'Open Workspace' : 'Start Building'}</span>
              <ArrowRight size={15} />
            </Link>

            <button
              type="button"
              onClick={scrollToDemo}
              className="inline-flex items-center gap-2 px-5 py-3 rounded-[11px] bg-white hover:bg-[#F5F1EA] border border-[#E6DED1] text-[#242821] text-[14px] font-medium transition-colors cursor-pointer"
            >
              <span>Explore the IDE</span>
            </button>
          </div>

          <div className="mt-7 flex flex-wrap items-center justify-center gap-2.5 sm:gap-4">
            {CAPABILITIES.map(({ icon: Icon, label }) => (
              <span
                key={label}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white border border-[#E6DED1] text-[12px] font-medium text-[#4D5048] shadow-2xs"
              >
                <Icon size={13} className="text-[#4A7C59]" />
                {label}
              </span>
            ))}
          </div>
        </div>

        {/* High-fidelity representation of the CodeSync IDE */}
        <div className="mt-12 sm:mt-14 rounded-[18px] border border-[#26332C] bg-[#111714] shadow-[0_24px_70px_rgba(24,32,28,0.22)] overflow-hidden text-[#E4EBE6]">
          {/* IDE Top Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 bg-[#18201C] border-b border-[#26332C] text-[12px]">
            <div className="flex items-center gap-2.5">
              <div className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#C84C45]" />
                <span className="w-2.5 h-2.5 rounded-full bg-[#B58C49]" />
                <span className="w-2.5 h-2.5 rounded-full bg-[#4A7C59]" />
              </div>
              <span className="text-[#8FA195] font-mono-code text-[11.5px]">
                codesync-api / src / main.py
              </span>
              <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#223029] text-[#7CE3A0] text-[10.5px] font-medium">
                <CheckCircle2 size={10} /> Yjs Synced
              </span>
            </div>

            <div className="flex items-center gap-2.5">
              <div className="flex items-center -space-x-1.5" title="Active collaborators">
                <Avatar name="Dev A" size="xs" status="Online" />
                <Avatar name="Dev B" size="xs" status="Online" />
                <Avatar name="Dev C" size="xs" status="Online" />
              </div>

              <div className="inline-flex items-center rounded-[7px] bg-[#111714] border border-[#26332C] p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setHeroMode('cloud')}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-[5px] cursor-pointer ${
                    heroMode === 'cloud' ? 'bg-[#4A7C59] text-white font-semibold' : 'text-[#8FA195]'
                  }`}
                >
                  <Cloud size={10} /> Cloud
                </button>
                <button
                  type="button"
                  onClick={() => setHeroMode('local')}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-[5px] cursor-pointer ${
                    heroMode === 'local' ? 'bg-[#C4704E] text-white font-semibold' : 'text-[#8FA195]'
                  }`}
                >
                  <Laptop size={10} /> Local
                </button>
              </div>

              <div className="hidden sm:flex items-center gap-1 px-2 py-1 rounded bg-[#223029] text-[#8CC9A2] text-[11px] font-medium">
                <Play size={11} />
                <span>Run</span>
              </div>
              <div className="hidden md:flex items-center gap-1 px-2 py-1 rounded bg-[#2D2418] border border-[#5E4725] text-[#F5C87A] text-[11px]">
                <Bug size={11} />
                <span>Paused (L5)</span>
              </div>
            </div>
          </div>

          {/* Main 3-Column IDE Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-12 min-h-[360px]">
            {/* Project Explorer */}
            <div className="lg:col-span-3 bg-[#151C18] border-b lg:border-b-0 lg:border-r border-[#26332C] p-3 text-[12px]">
              <div className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#7D9184] mb-2">
                Explorer
              </div>
              <div className="space-y-1 font-mono-code text-[11.5px]">
                <div className="flex items-center gap-1.5 text-[#C7D3CB] py-0.5">
                  <FolderOpen size={13} className="text-[#78A886]" /> src
                </div>
                <div className="pl-4 space-y-1">
                  <div className="flex items-center justify-between px-2 py-1 rounded bg-[#223029] text-white">
                    <span className="flex items-center gap-1.5">
                      <FileCode2 size={12} className="text-[#7CE3A0]" /> main.py
                    </span>
                    <span className="text-[10px] text-[#F5C87A]">Debug</span>
                  </div>
                  <div className="flex items-center justify-between px-2 py-1 rounded text-[#B7C5BC] hover:bg-[#1C2621]">
                    <span className="flex items-center gap-1.5">
                      <FileCode2 size={12} className="text-[#78A886]" /> agent.py
                    </span>
                    <span className="text-[10px] text-[#7CE3A0]">Dev A editing</span>
                  </div>
                  <div className="flex items-center justify-between px-2 py-1 rounded text-[#B7C5BC] hover:bg-[#1C2621]">
                    <span className="flex items-center gap-1.5">
                      <FileCode2 size={12} className="text-[#78A886]" /> database.py
                    </span>
                    <span className="text-[10px] text-[#93C5FD]">New</span>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 px-1 py-0.5 text-[#98ABA0]">
                  <FileCode2 size={12} /> requirements.txt
                </div>
                <div className="flex items-center gap-1.5 px-1 py-0.5 text-[#98ABA0]">
                  <FileCode2 size={12} /> index.html
                </div>
              </div>
            </div>

            {/* Center Monaco-style Code Editor */}
            <div className="lg:col-span-6 bg-[#111714] border-b lg:border-b-0 lg:border-r border-[#26332C] flex flex-col">
              <div className="flex items-center border-b border-[#26332C] bg-[#18201C] text-[11.5px] font-mono-code">
                <div className="px-3.5 py-2 bg-[#111714] border-r border-[#26332C] text-white flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[#F5C87A]" />
                  main.py
                </div>
                <div className="px-3.5 py-2 border-r border-[#26332C] text-[#8FA195] flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[#7CE3A0]" />
                  agent.py
                </div>
              </div>

              <div className="p-4 font-mono-code text-[12px] leading-6 overflow-x-auto flex-1">
                <div className="flex items-center gap-3 text-[#6E8075]">
                  <span className="w-5 text-right select-none">1</span>
                  <span className="text-[#D4DFD8]">
                    <span className="text-[#8CC9A2]">def</span> calculate_sprint_velocity(tasks):
                  </span>
                </div>
                <div className="flex items-center gap-3 text-[#6E8075]">
                  <span className="w-5 text-right select-none">2</span>
                  <span className="pl-4 text-[#D4DFD8]">
                    completed = [t <span className="text-[#8CC9A2]">for</span> t{' '}
                    <span className="text-[#8CC9A2]">in</span> tasks{' '}
                    <span className="text-[#8CC9A2]">if</span> t[<span className="text-[#E8C47C]">&quot;done&quot;</span>]]
                    <span className="ml-1 inline-flex items-center px-1.5 py-0.2 rounded bg-[#3B82F6] text-white text-[10px] font-sans">
                      Dev A
                    </span>
                  </span>
                </div>
                <div className="flex items-center gap-3 text-[#6E8075]">
                  <span className="w-5 text-right select-none">3</span>
                  <span className="pl-4 text-[#D4DFD8]">
                    total_points = sum(t[<span className="text-[#E8C47C]">&quot;points&quot;</span>]{' '}
                    <span className="text-[#8CC9A2]">for</span> t <span className="text-[#8CC9A2]">in</span> completed)
                  </span>
                </div>
                <div className="flex items-center gap-3 text-[#6E8075]">
                  <span className="w-5 text-right select-none">4</span>
                  <span className="pl-4 text-[#8FA195]"># Breakpoint active for Dev B</span>
                </div>
                <div className="flex items-center gap-3 bg-[#2B2415] border-l-2 border-[#F5C87A] -mx-4 px-4">
                  <span className="w-5 text-right text-[#F5C87A] font-semibold select-none">5</span>
                  <span className="pl-4 text-white">
                    <span className="text-[#8CC9A2]">return</span> {'{'}
                    <span className="text-[#E8C47C]">&quot;completed&quot;</span>: len(completed),{' '}
                    <span className="text-[#E8C47C]">&quot;points&quot;</span>: total_points{'}'}
                    <span className="ml-2 inline-flex items-center px-1.5 py-0.2 rounded bg-[#B58C49] text-white text-[10px] font-sans">
                      Dev B (Debugging)
                    </span>
                  </span>
                </div>
              </div>

              {/* Integrated Terminal */}
              <div className="border-t border-[#26332C] bg-[#0E1411] px-4 py-2.5 font-mono-code text-[11.5px]">
                <div className="flex items-center justify-between text-[#7D9184] mb-1">
                  <span className="inline-flex items-center gap-1.5">
                    <TerminalIcon size={11} />
                    {heroMode === 'cloud' ? 'Cloud Workspace Terminal' : 'CodeSync Local Agent Terminal'}
                  </span>
                  <span className="text-[#7CE3A0]">exit 0</span>
                </div>
                <div className="text-[#98ABA0]">
                  {heroMode === 'cloud' ? '/workspace $ python main.py' : '[local] $ python main.py'}
                </div>
                <div className="text-[#E4EBE6]">Hello from CodeSync • Velocity: 21 pts</div>
              </div>
            </div>

            {/* Right Debugger Panel */}
            <div className="lg:col-span-3 bg-[#151C18] p-3 text-[11.5px] space-y-3">
              <div className="flex items-center justify-between border-b border-[#26332C] pb-2">
                <span className="font-semibold text-white inline-flex items-center gap-1.5">
                  <Bug size={12} className="text-[#7CE3A0]" /> Debugger
                </span>
                <div className="flex items-center gap-1 text-[#B7C5BC]">
                  <Play size={11} />
                  <Pause size={11} />
                  <Square size={10} className="text-[#F28B82]" />
                </div>
              </div>

              <div>
                <div className="text-[10px] uppercase tracking-[0.07em] text-[#7D9184] mb-1">
                  Variables
                </div>
                <div className="rounded bg-[#111714] border border-[#26332C] p-2 font-mono-code text-[11px] space-y-1">
                  <div className="flex justify-between">
                    <span className="text-[#8CC9A2]">completed</span>
                    <span className="text-[#D4DFD8]">list (3)</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#8CC9A2]">total_points</span>
                    <span className="text-[#E8C47C]">21</span>
                  </div>
                </div>
              </div>

              <div>
                <div className="text-[10px] uppercase tracking-[0.07em] text-[#7D9184] mb-1">
                  Call Stack
                </div>
                <div className="rounded bg-[#111714] border border-[#26332C] p-2 font-mono-code text-[11px] space-y-1 text-[#C7D3CB]">
                  <div className="text-white">calculate_sprint_velocity (main.py:5)</div>
                  <div className="text-[#7D9184]">&lt;module&gt; (main.py:12)</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
