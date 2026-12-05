import React from 'react';

export interface GlobalPageLoaderProps {
  visible?: boolean;
  exiting?: boolean;
  message?: string;
  subtitle?: string;
  dark?: boolean;
  className?: string;
}

function detectDarkTheme(explicitDark?: boolean): boolean {
  if (typeof explicitDark === 'boolean') return explicitDark;
  if (typeof document === 'undefined') return false;
  if (document.documentElement.classList.contains('dark')) return true;
  if (document.documentElement.getAttribute('data-theme') === 'dark') return true;
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    return window.matchMedia('(prefers-color-scheme: dark)').matches;
  }
  return false;
}

/**
 * Full-screen CodeSync global page transition overlay.
 * Renders the official CodeSync logo, animated circular progress ring,
 * 3D-inspired rotating orbital rings, subtle Terra glow, and contextual status copy.
 */
export const GlobalPageLoader: React.FC<GlobalPageLoaderProps> = ({
  visible = true,
  exiting = false,
  message = 'Preparing your workspace...',
  subtitle = 'Synchronizing your development environment',
  dark,
  className = '',
}) => {
  if (!visible) return null;

  const isDark = detectDarkTheme(dark);

  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy={!exiting}
      data-testid="global-page-loader"
      data-exiting={exiting ? 'true' : 'false'}
      className={`fixed inset-0 z-[120] flex flex-col items-center justify-center px-6 text-center select-none overflow-hidden backdrop-blur-md transition-all duration-300 ease-out ${
        exiting ? 'opacity-0 scale-[0.985] pointer-events-none' : 'opacity-100 scale-100'
      } ${
        isDark
          ? 'bg-[#111714]/94 text-[#EDF2EE]'
          : 'bg-[#FAF6F0]/94 text-[#242821]'
      } ${className}`}
    >
      {/* Subtle Terra Ambient Glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute w-64 h-64 sm:w-80 sm:h-80 rounded-full codesync-terra-glow"
        style={{
          background: isDark
            ? 'radial-gradient(circle, rgba(74,124,89,0.28) 0%, rgba(74,124,89,0.06) 52%, transparent 72%)'
            : 'radial-gradient(circle, rgba(74,124,89,0.20) 0%, rgba(74,124,89,0.05) 54%, transparent 74%)',
          filter: 'blur(20px)',
        }}
      />

      {/* 3D Orbital Stage + Circular Progress Ring + CodeSync Logo */}
      <div
        className="relative flex items-center justify-center w-28 h-28 sm:w-32 sm:h-32 codesync-logo-enter"
        style={{ perspective: '720px' }}
      >
        {/* Rotating 3D-inspired Outer & Inner Rings */}
        <div
          aria-hidden="true"
          className="absolute inset-0 rounded-full border border-[#4A7C59]/35 codesync-ring-3d-outer pointer-events-none"
          style={{
            boxShadow: isDark
              ? '0 0 18px rgba(74, 124, 89, 0.22)'
              : '0 0 16px rgba(74, 124, 89, 0.16)',
          }}
        />
        <div
          aria-hidden="true"
          className="absolute inset-2 rounded-full border border-dashed border-[#2563EB]/30 codesync-ring-3d-inner pointer-events-none"
        />

        {/* Animated Circular Progress Ring */}
        <svg
          aria-hidden="true"
          viewBox="0 0 120 120"
          className="absolute inset-0 w-full h-full codesync-sync-orbit pointer-events-none"
        >
          <circle
            cx="60"
            cy="60"
            r="50"
            fill="none"
            stroke={isDark ? 'rgba(237,242,238,0.10)' : 'rgba(36,40,33,0.08)'}
            strokeWidth="2.5"
          />
          <path
            d="M 16 46 A 46 46 0 0 1 98 34"
            fill="none"
            stroke="#4A7C59"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <polygon points="103,37 94,36 99,28" fill="#4A7C59" />
          <path
            d="M 104 74 A 46 46 0 0 1 22 86"
            fill="none"
            stroke="#2563EB"
            strokeWidth="2.5"
            strokeLinecap="round"
            opacity="0.78"
          />
          <polygon points="17,83 26,84 21,92" fill="#2563EB" opacity="0.82" />
        </svg>

        {/* Official CodeSync Logo Mark */}
        <div
          className={`relative flex items-center justify-center w-16 h-16 sm:w-[72px] sm:h-[72px] rounded-[18px] border shadow-md codesync-logo-breathe overflow-hidden ${
            isDark
              ? 'bg-[#18211C] border-[#2B3A32]'
              : 'bg-white border-[#E6DED1]'
          }`}
          style={{
            padding: '10px',
            boxShadow: isDark
              ? '0 10px 30px rgba(0, 0, 0, 0.35), 0 0 22px rgba(74, 124, 89, 0.20)'
              : '0 10px 28px rgba(36, 40, 33, 0.08), 0 0 20px rgba(74, 124, 89, 0.14)',
          }}
        >
          <img
            src="/logo-mark.png"
            alt="CodeSync logo"
            className="w-full h-full object-contain"
          />
        </div>
      </div>

      {/* Wordmark */}
      <div className="relative mt-5 codesync-wordmark-enter">
        <div
          className={`text-[21px] sm:text-[23px] font-semibold tracking-tight leading-none ${
            isDark ? 'text-[#EDF2EE]' : 'text-[#242821]'
          }`}
        >
          Code<span className="text-[#4A7C59]">Sync</span>
        </div>
      </div>

      {/* Animated Loading Glide Indicator */}
      <div
        aria-hidden="true"
        className={`relative mt-4 h-[3px] w-32 sm:w-36 rounded-full overflow-hidden ${
          isDark ? 'bg-[#26332C]' : 'bg-[#E6DED1]'
        }`}
      >
        <div className="h-full w-1/2 rounded-full bg-gradient-to-r from-[#4A7C59] via-[#66A178] to-[#2563EB] codesync-track-glide" />
      </div>

      {/* Contextual Status & Subtitle */}
      <p
        className={`relative mt-3.5 text-[13.5px] sm:text-[14px] font-medium codesync-message-fade ${
          isDark ? 'text-[#DFE7E1]' : 'text-[#242821]'
        }`}
      >
        {message}
      </p>
      {subtitle && (
        <p
          className={`relative mt-1 text-[11.5px] sm:text-[12px] codesync-message-fade ${
            isDark ? 'text-[#8FA396]' : 'text-[#6F7169]'
          }`}
        >
          {subtitle}
        </p>
      )}
    </div>
  );
};
