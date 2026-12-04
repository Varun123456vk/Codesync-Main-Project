import React from 'react';
import type { CodeSyncLoaderSize } from './CodeSyncLoader';

export interface CodeSyncInlineLoaderProps {
  message?: string;
  size?: CodeSyncLoaderSize;
  dark?: boolean;
  className?: string;
}

function resolveInlinePixels(size: CodeSyncLoaderSize): number {
  if (typeof size === 'number') return size;
  if (size === 'md') return 26;
  if (size === 'lg') return 32;
  return 20;
}

/**
 * Compact branded inline CodeSync logo loader for section updates,
 * repository fetches, imports, and secondary loading panels.
 */
export const CodeSyncInlineLoader: React.FC<CodeSyncInlineLoaderProps> = ({
  message = 'Synchronizing...',
  size = 'sm',
  dark = false,
  className = '',
}) => {
  const iconSize = resolveInlinePixels(size);
  const frameSize = iconSize + 8;

  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy="true"
      data-testid="codesync-inline-loader"
      className={`inline-flex items-center gap-2.5 text-[12.5px] font-medium select-none ${
        dark ? 'text-[#C8D5CD]' : 'text-[#4E5149]'
      } ${className}`}
    >
      <span
        className="relative inline-flex items-center justify-center shrink-0"
        style={{ width: frameSize, height: frameSize }}
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 40 40"
          className="absolute inset-0 w-full h-full codesync-sync-orbit pointer-events-none"
        >
          <path
            d="M 7 16 A 14 14 0 0 1 32 14"
            fill="none"
            stroke="#4A7C59"
            strokeWidth="2.2"
            strokeLinecap="round"
            opacity="0.85"
          />
          <path
            d="M 33 24 A 14 14 0 0 1 8 26"
            fill="none"
            stroke="#2563EB"
            strokeWidth="2.2"
            strokeLinecap="round"
            opacity="0.72"
          />
        </svg>
        <span
          className="flex items-center justify-center rounded-[6px] bg-white border border-[#E6DED1] shadow-2xs codesync-logo-breathe overflow-hidden"
          style={{
            width: iconSize,
            height: iconSize,
            padding: Math.max(2, Math.round(iconSize * 0.14)),
          }}
        >
          <img
            src="/logo-mark.png"
            alt="CodeSync logo"
            className="w-full h-full object-contain"
          />
        </span>
      </span>

      {message && (
        <span key={message} className="codesync-message-fade">
          {message}
        </span>
      )}
    </div>
  );
};
