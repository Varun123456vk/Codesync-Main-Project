import React, { Suspense, lazy, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bug,
  Cloud,
  Sparkles,
  Users,
} from 'lucide-react';
import { Hero3DScene } from './3d/Hero3DScene';

const WebGLWorkspaceBackdrop = lazy(() => import('./3d/WebGLWorkspaceBackdrop'));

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
  const startBuildingTo = isAuthenticated ? '/dashboard' : '/login?redirect=%2Fdashboard';

  const scrollToDemo = () => {
    const el = document.getElementById('collaboration-showcase');
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <section
      id="product"
      className="relative pt-12 pb-16 sm:pt-16 sm:pb-24 overflow-hidden codesync-3d-grid"
    >
      <Suspense fallback={null}>
        <WebGLWorkspaceBackdrop nodeCount={28} />
      </Suspense>
      <div
        className="pointer-events-none absolute inset-x-0 -top-24 h-[420px] opacity-65"
        style={{
          background:
            'radial-gradient(60% 60% at 50% 0%, rgba(74, 124, 89, 0.16) 0%, rgba(250, 246, 240, 0) 100%)',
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
              to={startBuildingTo}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-[11px] bg-[#4A7C59] hover:bg-[#3D684A] text-white text-[14px] font-medium shadow-sm transition-all terra-pressable"
            >
              <span>Start Building</span>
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

        {/* High-fidelity 3D CodeSync IDE Composition */}
        <Hero3DScene heroMode={heroMode} onModeChange={setHeroMode} />
      </div>
    </section>
  );
};
