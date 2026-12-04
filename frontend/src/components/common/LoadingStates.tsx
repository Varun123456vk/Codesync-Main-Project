import React from 'react';
import { AlertTriangle, FolderOpen, Loader2, RefreshCw } from 'lucide-react';
import { CodeSyncLogo } from './CodeSyncLogo';

interface SpinnerProps {
  size?: number;
  className?: string;
}

const MinimalSpinner: React.FC<SpinnerProps> = ({ size = 16, className = '' }) => (
  <Loader2
    size={size}
    aria-hidden="true"
    className={`animate-spin shrink-0 ${className}`}
  />
);

/**
 * Slim top-of-screen progress indicator for route navigation and async transitions.
 */
export const PageProgressBar: React.FC<{
  active: boolean;
  progress?: number;
}> = ({ active, progress = 0 }) => {
  if (!active && progress <= 0) return null;

  const clamped = Math.max(0, Math.min(100, progress));
  return (
    <div
      role="progressbar"
      aria-label="Page navigation progress"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clamped)}
      className="fixed top-0 left-0 right-0 h-[3px] z-[9999] bg-[#E6DED1]/60 pointer-events-none"
    >
      <div
        className="h-full bg-[#4A7C59] transition-[width,opacity] duration-200 ease-out"
        style={{
          width: `${clamped}%`,
          opacity: active ? 1 : 0,
        }}
      />
    </div>
  );
};

/**
 * Clean centered full-page loader with CodeSync brand icon and descriptive status message.
 */
export const PageLoading: React.FC<{
  message?: string;
  subtitle?: string;
  fullScreen?: boolean;
}> = ({
  message = 'Loading your workspace...',
  subtitle,
  fullScreen = true,
}) => (
  <div
    role="status"
    aria-live="polite"
    aria-busy="true"
    className={`${
      fullScreen ? 'min-h-screen' : 'min-h-[320px] py-12'
    } w-full flex flex-col items-center justify-center gap-3.5 bg-[#FAF6F0] px-4 text-center`}
  >
    <CodeSyncLogo size={38} showWordmark={false} />
    <div className="inline-flex items-center gap-2.5 text-[14px] font-medium text-[#242821]">
      <MinimalSpinner size={17} className="text-[#4A7C59]" />
      <span>{message}</span>
    </div>
    {subtitle && (
      <p className="text-[12.5px] text-[#6F7169] max-w-[380px]">{subtitle}</p>
    )}
  </div>
);

/**
 * Reusable button content wrapper that renders a minimal spinner + loading label.
 */
export const ButtonLoader: React.FC<{
  loading: boolean;
  loadingText: string;
  children: React.ReactNode;
  icon?: React.ReactNode;
  spinnerSize?: number;
}> = ({ loading, loadingText, children, icon, spinnerSize = 14 }) => {
  if (loading) {
    return (
      <>
        <MinimalSpinner size={spinnerSize} />
        <span>{loadingText}</span>
      </>
    );
  }
  return (
    <>
      {icon}
      {children}
    </>
  );
};

/**
 * Compact inline status loader for file openings, synchronization, and drawer refreshes.
 */
export const InlineLoader: React.FC<{
  text?: string;
  className?: string;
  tone?: 'default' | 'light';
}> = ({ text = 'Loading...', className = '', tone = 'default' }) => (
  <span
    role="status"
    aria-live="polite"
    aria-busy="true"
    className={`inline-flex items-center gap-2 text-[12.5px] font-medium ${
      tone === 'light' ? 'text-[#C8D6CD]' : 'text-[#4E5149]'
    } ${className}`}
  >
    <MinimalSpinner
      size={13}
      className={tone === 'light' ? 'text-[#78A886]' : 'text-[#4A7C59]'}
    />
    <span>{text}</span>
  </span>
);

/**
 * Terra skeleton card matching Dashboard project cards and overview containers.
 */
export const SkeletonCard: React.FC<{
  lines?: number;
  className?: string;
}> = ({ lines = 3, className = '' }) => (
  <div
    aria-hidden="true"
    className={`rounded-[16px] bg-white border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-4 ${className}`}
  >
    <div className="flex items-start justify-between gap-3">
      <div className="flex items-center gap-3 flex-1">
        <div className="w-10 h-10 rounded-[11px] terra-skeleton shrink-0" />
        <div className="space-y-2 flex-1 max-w-[200px]">
          <div className="h-4 w-3/4 rounded-md terra-skeleton" />
          <div className="h-3 w-1/2 rounded-md terra-skeleton" />
        </div>
      </div>
      <div className="w-6 h-6 rounded-lg terra-skeleton" />
    </div>
    <div className="space-y-2">
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className={`h-3 rounded-md terra-skeleton ${
            idx === lines - 1 ? 'w-2/3' : 'w-full'
          }`}
        />
      ))}
    </div>
    <div className="pt-3 border-t border-[#F0ECE4] flex items-center justify-between gap-2">
      <div className="flex items-center gap-2">
        <div className="h-5 w-16 rounded-full terra-skeleton" />
        <div className="h-5 w-14 rounded-full terra-skeleton" />
      </div>
      <div className="h-6 w-16 rounded-full terra-skeleton" />
    </div>
  </div>
);

/**
 * Reusable skeleton table rows for Team Directory and Pending Invitations.
 */
export const SkeletonTable: React.FC<{
  rows?: number;
  columns?: number;
}> = ({ rows = 4, columns = 5 }) => (
  <div aria-hidden="true" aria-busy="true" className="space-y-3 py-2">
    {Array.from({ length: rows }).map((_, rIdx) => (
      <div
        key={rIdx}
        className="flex items-center justify-between gap-4 py-2.5 border-b border-[#F0ECE4] last:border-b-0"
      >
        <div className="flex items-center gap-2.5 flex-1 min-w-0">
          <div className="w-8 h-8 rounded-full terra-skeleton shrink-0" />
          <div className="space-y-1.5 flex-1 max-w-[180px]">
            <div className="h-3.5 w-3/4 rounded terra-skeleton" />
            <div className="h-2.5 w-full rounded terra-skeleton" />
          </div>
        </div>
        {Array.from({ length: Math.max(1, columns - 1) }).map((__, cIdx) => (
          <div
            key={cIdx}
            className="h-3.5 w-20 rounded terra-skeleton hidden sm:block"
          />
        ))}
      </div>
    ))}
  </div>
);

/**
 * Compact avatar + text skeleton for activity feeds and member profile drawers.
 */
export const SkeletonAvatar: React.FC<{
  withSubtitle?: boolean;
  className?: string;
}> = ({ withSubtitle = true, className = '' }) => (
  <div aria-hidden="true" className={`flex items-start gap-2.5 ${className}`}>
    <div className="w-6 h-6 rounded-full terra-skeleton shrink-0 mt-0.5" />
    <div className="flex-1 space-y-1.5 min-w-0">
      <div className="h-3 w-4/5 rounded terra-skeleton" />
      {withSubtitle && <div className="h-2.5 w-1/2 rounded terra-skeleton" />}
    </div>
  </div>
);

/**
 * Skeleton tree view for ProjectExplorer while files load.
 */
export const SkeletonProjectExplorer: React.FC = () => (
  <div
    role="status"
    aria-label="Loading project files"
    aria-busy="true"
    className="p-3 space-y-2.5"
  >
    <InlineLoader text="Loading files..." className="text-[11.5px] mb-2" />
    {['w-4/5', 'w-3/5 ml-3', 'w-2/3 ml-3', 'w-1/2 ml-6', 'w-3/4', 'w-2/3 ml-3'].map(
      (cls, idx) => (
        <div key={idx} className={`h-3.5 rounded terra-skeleton ${cls}`} />
      )
    )}
  </div>
);

/**
 * Centered editor / workspace initialization overlay preserving IDE layout clarity.
 */
export const EditorLoading: React.FC<{
  message?: string;
  dark?: boolean;
}> = ({ message = 'Opening file...', dark = false }) => (
  <div
    role="status"
    aria-live="polite"
    aria-busy="true"
    className={`absolute inset-0 z-20 flex flex-col items-center justify-center gap-2.5 px-4 text-center backdrop-blur-[1px] ${
      dark
        ? 'bg-[#111714]/88 text-[#D1DDD5]'
        : 'bg-[#FAF6F0]/88 text-[#242821]'
    }`}
  >
    <MinimalSpinner
      size={20}
      className={dark ? 'text-[#78A886]' : 'text-[#4A7C59]'}
    />
    <span className="text-[13px] font-medium">{message}</span>
  </div>
);

/**
 * GitHub repositories loading grid + status banner.
 */
export const GitHubLoading: React.FC<{
  message?: string;
}> = ({ message = 'Fetching GitHub repositories...' }) => (
  <div role="status" aria-live="polite" aria-busy="true" className="space-y-3">
    <InlineLoader text={message} />
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {[1, 2, 3, 4].map((n) => (
        <SkeletonCard key={n} lines={2} className="!p-4" />
      ))}
    </div>
  </div>
);

/**
 * Reusable Terra empty state container.
 */
export const EmptyState: React.FC<{
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}> = ({ icon, title, description, action, className = '' }) => (
  <div
    className={`rounded-[16px] bg-white border border-[#E6DED1] p-8 sm:p-10 text-center shadow-(--shadow-card) ${className}`}
  >
    <div className="mx-auto w-12 h-12 rounded-2xl bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center mb-3.5">
      {icon || <FolderOpen size={22} />}
    </div>
    <h3 className="font-serif-editorial text-[22px] font-semibold text-[#242821]">
      {title}
    </h3>
    <p className="mt-1.5 text-[13px] text-[#6F7169] max-w-[460px] mx-auto leading-relaxed">
      {description}
    </p>
    {action && <div className="mt-5 flex justify-center gap-3 flex-wrap">{action}</div>}
  </div>
);

/**
 * Reusable Terra error banner / panel with accessible alert semantics and Retry action.
 */
export const ErrorState: React.FC<{
  title?: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}> = ({
  title,
  message,
  onRetry,
  retryLabel = 'Retry',
  className = '',
}) => (
  <div
    role="alert"
    className={`rounded-[12px] bg-[#FDECEB] border border-[#F4C7C3] p-4 text-[#9E3530] flex flex-wrap items-center justify-between gap-3 ${className}`}
  >
    <div className="flex items-start gap-2.5 text-[13px]">
      <AlertTriangle size={16} className="shrink-0 mt-0.5 text-[#C84C45]" />
      <div>
        {title && <div className="font-semibold text-[#7A2420]">{title}</div>}
        <div>{message}</div>
      </div>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[8px] bg-white border border-[#F4C7C3] hover:bg-[#FAF6F0] text-[12px] font-medium text-[#7A2420] cursor-pointer terra-pressable shrink-0"
      >
        <RefreshCw size={12} />
        <span>{retryLabel}</span>
      </button>
    )}
  </div>
);
