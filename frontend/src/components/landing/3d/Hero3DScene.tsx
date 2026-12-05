import React from 'react';
import {
  Bug,
  CheckCircle2,
  Cloud,
  FileCode2,
  FolderGit2,
  FolderOpen,
  Laptop,
  Pause,
  Play,
  Square,
  Terminal as TerminalIcon,
} from 'lucide-react';
import { Avatar } from '../../common/TerraUI';
import { Tilt3DStage } from './Tilt3DStage';

interface Hero3DSceneProps {
  heroMode: 'cloud' | 'local';
  onModeChange: (mode: 'cloud' | 'local') => void;
}

export const Hero3DScene: React.FC<Hero3DSceneProps> = ({ heroMode, onModeChange }) => {
  return (
    <div className="relative mt-12 sm:mt-16">
      {/* Glowing SVG connection lines linking floating satellites to the central 3D IDE */}
      <svg
        aria-hidden="true"
        className="pointer-events-none hidden xl:block absolute inset-0 w-full h-full z-0"
        viewBox="0 0 1200 460"
        fill="none"
      >
        <path
          d="M 80 75 Q 170 110 210 155"
          stroke="#4A7C59"
          strokeOpacity="0.45"
          strokeWidth="1.5"
          className="codesync-packet-flow"
        />
        <path
          d="M 1120 75 Q 1020 115 985 160"
          stroke="#B58C49"
          strokeOpacity="0.5"
          strokeWidth="1.5"
          className="codesync-packet-flow"
        />
        <path
          d="M 85 370 Q 170 335 215 295"
          stroke="#4A7C59"
          strokeOpacity="0.45"
          strokeWidth="1.5"
          className="codesync-packet-flow"
        />
        <path
          d="M 1115 370 Q 1025 335 980 295"
          stroke={heroMode === 'local' ? '#C4704E' : '#4A7C59'}
          strokeOpacity="0.5"
          strokeWidth="1.5"
          className="codesync-packet-flow"
        />
      </svg>

      {/* Surrounding 3D Floating Satellites (Desktop) */}
      <div
        aria-hidden="true"
        className="hidden xl:flex items-center gap-2 absolute -top-5 left-4 z-30 px-3 py-2 rounded-[12px] bg-white/95 border border-[#E6DED1] shadow-lg text-[11.5px] text-[#242821] codesync-float-slow"
      >
        <div className="flex -space-x-1.5">
          <Avatar name="Dev A" size="xs" status="Online" />
          <Avatar name="Dev B" size="xs" status="Online" />
          <Avatar name="Dev C" size="xs" status="Online" />
        </div>
        <span className="font-medium">3 Active Collaborators</span>
      </div>

      <div
        aria-hidden="true"
        className="hidden xl:flex items-center gap-2 absolute -top-5 right-4 z-30 px-3 py-2 rounded-[12px] bg-[#18201C] border border-[#5E4725] shadow-lg text-[11.5px] text-[#F5C87A] codesync-float-delayed"
      >
        <span className="w-2 h-2 rounded-full bg-[#C84C45]" />
        <Bug size={13} />
        <span className="font-mono-code">Breakpoint • main.py:L5</span>
      </div>

      <div
        aria-hidden="true"
        className="hidden xl:flex items-center gap-2 absolute -bottom-4 left-6 z-30 px-3 py-2 rounded-[12px] bg-[#18201C] border border-[#26332C] shadow-lg text-[11.5px] text-[#E4EBE6] codesync-float-delayed"
      >
        <FolderGit2 size={13} className="text-[#7CE3A0]" />
        <span className="font-mono-code">github: main • a94f2c1</span>
      </div>

      <div
        aria-hidden="true"
        className="hidden xl:flex items-center gap-2 absolute -bottom-4 right-6 z-30 px-3 py-2 rounded-[12px] bg-white/95 border border-[#E6DED1] shadow-lg text-[11.5px] text-[#242821] codesync-float-slow"
      >
        {heroMode === 'cloud' ? (
          <>
            <Cloud size={13} className="text-[#4A7C59]" />
            <span className="font-medium">Cloud Sandbox Ready</span>
          </>
        ) : (
          <>
            <Laptop size={13} className="text-[#C4704E]" />
            <span className="font-medium">Local Agent Bridge</span>
          </>
        )}
      </div>

      {/* Main 3D Tilted CodeSync IDE */}
      <Tilt3DStage maxTiltDeg={3.2} baseRotateX={1.6} className="relative z-10">
        <div className="rounded-[18px] border border-[#26332C] bg-[#111714] shadow-[0_28px_80px_rgba(24,32,28,0.26)] overflow-hidden text-[#E4EBE6]">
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
                  onClick={() => onModeChange('cloud')}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-[5px] cursor-pointer ${
                    heroMode === 'cloud' ? 'bg-[#4A7C59] text-white font-semibold' : 'text-[#8FA195]'
                  }`}
                >
                  <Cloud size={10} /> Cloud
                </button>
                <button
                  type="button"
                  onClick={() => onModeChange('local')}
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
                    <span className="text-[#8CC9A2]">if</span> t[
                    <span className="text-[#E8C47C]">&quot;done&quot;</span>]]
                    <span className="ml-1 inline-flex items-center px-1.5 py-0.2 rounded bg-[#3B82F6] text-white text-[10px] font-sans">
                      Dev A
                    </span>
                  </span>
                </div>
                <div className="flex items-center gap-3 text-[#6E8075]">
                  <span className="w-5 text-right select-none">3</span>
                  <span className="pl-4 text-[#D4DFD8]">
                    total_points = sum(t[<span className="text-[#E8C47C]">&quot;points&quot;</span>]{' '}
                    <span className="text-[#8CC9A2]">for</span> t{' '}
                    <span className="text-[#8CC9A2]">in</span> completed)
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
                    {heroMode === 'cloud'
                      ? 'Cloud Workspace Terminal'
                      : 'CodeSync Local Agent Terminal'}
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
      </Tilt3DStage>
    </div>
  );
};
