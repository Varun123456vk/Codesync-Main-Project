import React from 'react';

export type CodeSyncLoaderSize = 'sm' | 'md' | 'lg' | number;

export const CODESYNC_LOADING_MESSAGES = {
  startup: 'Initializing CodeSync...',
  auth: 'Verifying your session...',
  dashboard: 'Loading your workspace...',
  project: 'Preparing your project...',
  github: 'Fetching your repositories...',
  editor: 'Connecting your workspace...',
  collaboration: 'Synchronizing shared documents...',
  debug: 'Initializing debugging session...',
  import: 'Importing repository...',
} as const;

export interface CodeSyncLoaderProps {
  message?: string;
  subtitle?: string;
  fullscreen?: boolean;
  overlay?: boolean;
  size?: CodeSyncLoaderSize;
  dark?: boolean;
  className?: string;
}

function resolveLogoPixels(size: CodeSyncLoaderSize): number {
  if (typeof size === 'number') return size;
  if (size === 'sm') return 52;
  if (size === 'lg') return 84;
  return 68;
}

/**
 * Branded CodeSync full-screen / workspace loader featuring the official
 * CodeSync logo mark, orbiting synchronization arrows, and animated wordmark.
 */
export const CodeSyncLoader: React.FC<CodeSyncLoaderProps> = ({
  message = 'Preparing your workspace...',
  subtitle,
  fullscreen = true,
  overlay = false,
  size = 'md',
  dark = false,
  className = '',
}) => {
  const logoSize = resolveLogoPixels(size);
  const orbitSize = logoSize + 24;
  const radius = Math.max(12, Math.round(logoSize * 0.24));

  const containerClass = overlay
    ? `fixed inset-0 z-[100] backdrop-blur-[2px] ${
        dark ? 'bg-[#111714]/92 text-[#EDF2EE]' : 'bg-[#FAF6F0]/92 text-[#242821]'
      }`
    : fullscreen
    ? `min-h-screen w-full ${
        dark ? 'bg-[#111714] text-[#EDF2EE]' : 'bg-[#FAF6F0] text-[#242821]'
      }`
    : `w-full min-h-[280px] py-10 ${
        dark ? 'bg-[#111714]/94 text-[#EDF2EE]' : 'bg-[#FAF6F0]/94 text-[#242821]'
      }`;

  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy="true"
      data-testid="codesync-loader"
      className={`flex flex-col items-center justify-center px-6 text-center select-none ${containerClass} ${className}`}
    >
      {/* Branded Logo Emblem + Continuous Synchronization Arrow Arcs */}
      <div
        className="relative flex items-center justify-center codesync-logo-enter"
        style={{ width: orbitSize, height: orbitSize }}
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 100 100"
          className="absolute inset-0 w-full h-full codesync-sync-orbit pointer-events-none"
        >
          {/* Top Green Synchronization Arrow Arc */}
          <path
            d="M 18 42 A 34 34 0 0 1 80 38"
            fill="none"
            stroke="#4A7C59"
            strokeWidth="2.5"
            strokeLinecap="round"
            opacity="0.82"
          />
          <polygon points="83,41 75,39 80,32" fill="#4A7C59" opacity="0.88" />

          {/* Bottom Blue Synchronization Arrow Arc */}
          <path
            d="M 82 58 A 34 34 0 0 1 20 62"
            fill="none"
            stroke="#2563EB"
            strokeWidth="2.5"
            strokeLinecap="round"
            opacity="0.72"
          />
          <polygon points="17,59 25,61 20,68" fill="#2563EB" opacity="0.8" />
        </svg>

        <div
          className="relative flex items-center justify-center bg-white border border-[#E6DED1] shadow-sm codesync-logo-breathe overflow-hidden"
          style={{
            width: logoSize,
            height: logoSize,
            borderRadius: radius,
            padding: Math.max(7, Math.round(logoSize * 0.14)),
          }}
        >
          <img
            src="/logo-mark.png"
            alt="CodeSync logo"
            className="w-full h-full object-contain"
          />
        </div>
      </div>

      {/* CodeSync Wordmark */}
      <div className="mt-4 codesync-wordmark-enter">
        <div
          className={`text-[21px] font-semibold tracking-tight leading-none ${
            dark ? 'text-[#EDF2EE]' : 'text-[#242821]'
          }`}
        >
          Code<span className="text-[#4A7C59]">Sync</span>
        </div>
      </div>

      {/* Restrained Branded Progress Glide Indicator */}
      <div
        aria-hidden="true"
        className={`mt-3.5 h-[2.5px] w-28 rounded-full overflow-hidden ${
          dark ? 'bg-[#26332C]' : 'bg-[#E6DED1]'
        }`}
      >
        <div className="h-full w-1/2 rounded-full bg-gradient-to-r from-[#4A7C59] via-[#5E9470] to-[#2563EB] codesync-track-glide" />
      </div>

      {/* Dynamic Operation Message */}
      <p
        key={message}
        className={`mt-3 text-[13.5px] font-medium codesync-message-fade ${
          dark ? 'text-[#C8D5CD]' : 'text-[#4E5149]'
        }`}
      >
        {message}
      </p>

      {subtitle && (
        <p
          className={`mt-1 text-[12px] max-w-[360px] leading-relaxed ${
            dark ? 'text-[#89A093]' : 'text-[#6F7169]'
          }`}
        >
          {subtitle}
        </p>
      )}
    </div>
  );
};
