import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Menu, X } from 'lucide-react';
import { CodeSyncLogo } from '../common/CodeSyncLogo';

interface LandingNavbarProps {
  isAuthenticated: boolean;
}

const NAV_ITEMS = [
  { id: 'product', label: 'Product' },
  { id: 'features', label: 'Features' },
  { id: 'how-it-works', label: 'How It Works' },
  { id: 'developers', label: 'Developers' },
  { id: 'security', label: 'Security' },
] as const;

export const LandingNavbar: React.FC<LandingNavbarProps> = ({ isAuthenticated }) => {
  const [activeId, setActiveId] = useState<string>('product');
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const sections = NAV_ITEMS.map((item) => document.getElementById(item.id)).filter(
      (el): el is HTMLElement => Boolean(el)
    );
    if (sections.length === 0 || typeof IntersectionObserver === 'undefined') return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]?.target?.id) {
          setActiveId(visible[0].target.id);
        }
      },
      { rootMargin: '-25% 0px -55% 0px', threshold: [0.1, 0.35] }
    );
    sections.forEach((sec) => observer.observe(sec));
    return () => observer.disconnect();
  }, []);

  const scrollToSection = (id: string) => {
    setMobileOpen(false);
    setActiveId(id);
    const target = document.getElementById(id);
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <header className="sticky top-0 z-50 w-full bg-[#FAF6F0]/92 backdrop-blur-md border-b border-[#E6DED1]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        <a
          href="#product"
          onClick={(e) => {
            e.preventDefault();
            scrollToSection('product');
          }}
          className="focus:outline-none focus-visible:ring-2 focus-visible:ring-[#4A7C59] rounded-lg"
          aria-label="CodeSync home"
        >
          <CodeSyncLogo size={34} />
        </a>

        <nav className="hidden md:flex items-center gap-1" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const isActive = activeId === item.id;
            return (
              <a
                key={item.id}
                href={`#${item.id}`}
                onClick={(e) => {
                  e.preventDefault();
                  scrollToSection(item.id);
                }}
                className={`px-3 py-1.5 rounded-[9px] text-[13px] font-medium transition-colors ${
                  isActive
                    ? 'bg-[#E8F3EB] text-[#2F6340]'
                    : 'text-[#6F7169] hover:text-[#242821] hover:bg-[#F0ECE4]'
                }`}
              >
                {item.label}
              </a>
            );
          })}
        </nav>

        <div className="hidden md:flex items-center gap-2.5">
          {isAuthenticated ? (
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-[10px] bg-[#4A7C59] hover:bg-[#3D684A] text-white text-[13px] font-medium transition-colors shadow-xs"
            >
              <span>Open Dashboard</span>
              <ArrowRight size={14} />
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="px-3.5 py-2 rounded-[10px] text-[13px] font-medium text-[#242821] hover:bg-[#F0ECE4] transition-colors"
              >
                Sign In
              </Link>
              <Link
                to="/register"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-[10px] bg-[#4A7C59] hover:bg-[#3D684A] text-white text-[13px] font-medium transition-colors shadow-xs"
              >
                <span>Get Started</span>
                <ArrowRight size={14} />
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
          aria-expanded={mobileOpen}
          className="md:hidden p-2 rounded-[10px] border border-[#E6DED1] bg-white text-[#242821] hover:bg-[#F0ECE4] cursor-pointer"
        >
          {mobileOpen ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-[#E6DED1] bg-[#FAF6F0] px-4 py-4 space-y-2">
          <nav className="flex flex-col gap-1" aria-label="Mobile navigation">
            {NAV_ITEMS.map((item) => (
              <a
                key={item.id}
                href={`#${item.id}`}
                onClick={(e) => {
                  e.preventDefault();
                  scrollToSection(item.id);
                }}
                className={`px-3 py-2.5 rounded-[10px] text-[13.5px] font-medium ${
                  activeId === item.id
                    ? 'bg-[#E8F3EB] text-[#2F6340]'
                    : 'text-[#242821] hover:bg-[#F0ECE4]'
                }`}
              >
                {item.label}
              </a>
            ))}
          </nav>
          <div className="pt-2 border-t border-[#E6DED1] flex flex-col gap-2">
            {isAuthenticated ? (
              <Link
                to="/dashboard"
                onClick={() => setMobileOpen(false)}
                className="w-full text-center px-4 py-2.5 rounded-[10px] bg-[#4A7C59] text-white text-[13.5px] font-medium"
              >
                Open Dashboard
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  onClick={() => setMobileOpen(false)}
                  className="w-full text-center px-4 py-2.5 rounded-[10px] border border-[#E6DED1] bg-white text-[#242821] text-[13.5px] font-medium"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  onClick={() => setMobileOpen(false)}
                  className="w-full text-center px-4 py-2.5 rounded-[10px] bg-[#4A7C59] text-white text-[13.5px] font-medium"
                >
                  Get Started
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
