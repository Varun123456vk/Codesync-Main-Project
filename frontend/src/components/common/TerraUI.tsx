import React from 'react';
import { Search, X } from 'lucide-react';
import { ButtonLoader } from './LoadingStates';

const AVATAR_COLORS = [
  'bg-[#356348] text-white',
  'bg-[#CBEAD2] text-[#24422E]',
  'bg-[#E6DED1] text-[#3B3932]',
  'bg-[#D9E7DF] text-[#2B4E39]',
  'bg-[#B58C49] text-white',
];

export function getInitials(name?: string | null): string {
  if (!name) return 'US';
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return name.slice(0, 2).toUpperCase();
}

export const Avatar: React.FC<{
  name: string;
  size?: 'xs' | 'sm' | 'md' | 'lg';
  status?: 'Online' | 'Away' | 'Offline' | string;
  className?: string;
}> = ({ name, size = 'sm', status, className = '' }) => {
  const idx =
    name.split('').reduce((acc, ch) => acc + ch.charCodeAt(0), 0) %
    AVATAR_COLORS.length;
  const sizeClass =
    size === 'xs'
      ? 'w-6 h-6 text-[10px]'
      : size === 'sm'
      ? 'w-8 h-8 text-[11px]'
      : size === 'md'
      ? 'w-10 h-10 text-[13px]'
      : 'w-16 h-16 text-[20px]';

  const dotColor =
    status === 'Online'
      ? 'bg-[#3E8E5A]'
      : status === 'Away'
      ? 'bg-[#B58C49]'
      : 'bg-[#A1A39B]';

  return (
    <div className={`relative inline-flex shrink-0 ${className}`}>
      <div
        title={name}
        className={`${sizeClass} ${AVATAR_COLORS[idx]} rounded-full font-semibold flex items-center justify-center border border-white/80 select-none`}
      >
        {getInitials(name)}
      </div>
      {status && (
        <span
          className={`absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full border-2 border-white ${dotColor}`}
        />
      )}
    </div>
  );
};

export const AvatarGroup: React.FC<{
  items: Array<{ name: string }>;
  max?: number;
}> = ({ items, max = 3 }) => {
  const visible = items.slice(0, max);
  const extra = items.length - visible.length;
  return (
    <div className="flex items-center -space-x-1.5">
      {visible.map((it, i) => (
        <Avatar key={`${it.name}-${i}`} name={it.name} size="xs" />
      ))}
      {extra > 0 && (
        <span className="w-6 h-6 rounded-full bg-[#EFEAE0] border border-white text-[10px] font-semibold text-[#5C5E56] flex items-center justify-center">
          +{extra}
        </span>
      )}
    </div>
  );
};

export const StatusBadge: React.FC<{
  tone?: 'green' | 'amber' | 'red' | 'neutral' | 'blue';
  dot?: boolean;
  children: React.ReactNode;
  className?: string;
}> = ({ tone = 'neutral', dot = false, children, className = '' }) => {
  const styles: Record<string, string> = {
    green: 'bg-[#E5F3E9] text-[#2F6340] border-[#CBEAD2]',
    amber: 'bg-[#FCF4E1] text-[#8E6826] border-[#EAD7A7]',
    red: 'bg-[#FDECEB] text-[#B33A34] border-[#F4C7C3]',
    blue: 'bg-[#E9F1FB] text-[#2E5D94] border-[#C9DDF6]',
    neutral: 'bg-[#F0ECE4] text-[#5C5E56] border-[#E6DED1]',
  };
  const dotColors: Record<string, string> = {
    green: 'bg-[#4A7C59]',
    amber: 'bg-[#B58C49]',
    red: 'bg-[#C84C45]',
    blue: 'bg-[#3B82F6]',
    neutral: 'bg-[#8E9087]',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${styles[tone]} ${className}`}
    >
      {dot && <span className={`w-1.5 h-1.5 rounded-full ${dotColors[tone]}`} />}
      {children}
    </span>
  );
};

export const PrimaryButton: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    loading?: boolean;
    loadingText?: string;
  }
> = ({ children, className = '', loading = false, loadingText, disabled, ...props }) => (
  <button
    {...props}
    disabled={disabled || loading}
    aria-busy={loading || undefined}
    className={`inline-flex items-center justify-center gap-2 px-4 py-2 rounded-[10px] text-[13px] font-medium bg-[#4A7C59] text-white hover:bg-[#3D684A] disabled:opacity-55 disabled:cursor-not-allowed terra-pressable cursor-pointer ${className}`}
  >
    <ButtonLoader loading={loading} loadingText={loadingText || 'Processing...'}>
      {children}
    </ButtonLoader>
  </button>
);

export const SecondaryButton: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    loading?: boolean;
    loadingText?: string;
  }
> = ({ children, className = '', loading = false, loadingText, disabled, ...props }) => (
  <button
    {...props}
    disabled={disabled || loading}
    aria-busy={loading || undefined}
    className={`inline-flex items-center justify-center gap-2 px-3.5 py-2 rounded-[10px] text-[13px] font-medium bg-white text-[#242821] border border-[#E6DED1] hover:bg-[#F5F1EA] disabled:opacity-55 disabled:cursor-not-allowed terra-pressable cursor-pointer ${className}`}
  >
    <ButtonLoader loading={loading} loadingText={loadingText || 'Loading...'}>
      {children}
    </ButtonLoader>
  </button>
);

export const SearchInput: React.FC<{
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  className?: string;
}> = ({ value, onChange, placeholder = 'Search...', className = '' }) => (
  <div className={`relative flex items-center ${className}`}>
    <Search size={14} className="absolute left-3 text-[#8E9087] pointer-events-none" />
    <input
      type="text"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      className="w-full pl-8.5 pr-3 py-1.5 rounded-[10px] bg-[#F5F1EA] border border-[#E6DED1] text-[13px] text-[#242821] placeholder:text-[#8E9087] focus:outline-none focus:border-[#4A7C59] focus:bg-white transition-colors"
    />
  </div>
);

export const StatisticsCard: React.FC<{
  label: string;
  value: string | number;
  sublabel?: React.ReactNode;
  icon: React.ReactNode;
  progressPercent?: number;
  progressTone?: 'green' | 'amber';
  footer?: React.ReactNode;
}> = ({
  label,
  value,
  sublabel,
  icon,
  progressPercent,
  progressTone = 'green',
  footer,
}) => (
  <div className="bg-white rounded-[14px] border border-[#E6DED1] p-4 shadow-(--shadow-card) flex flex-col justify-between">
    <div className="flex items-start justify-between gap-2">
      <div>
        <div className="text-[10.5px] font-semibold uppercase tracking-[0.06em] text-[#6F7169]">
          {label}
        </div>
        <div className="mt-1.5 flex items-baseline gap-2.5">
          <span className="text-[26px] font-semibold tracking-tight text-[#242821] leading-none">
            {value}
          </span>
          {sublabel && (
            <span className="text-[12px] text-[#4A7C59] font-medium">
              {sublabel}
            </span>
          )}
        </div>
      </div>
      <div className="w-9 h-9 rounded-full bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center shrink-0">
        {icon}
      </div>
    </div>
    {progressPercent !== undefined && (
      <div className="mt-3.5 h-1.5 w-full rounded-full bg-[#EFEAE0] overflow-hidden">
        <div
          className={`h-full rounded-full ${
            progressTone === 'amber' ? 'bg-[#B58C49]' : 'bg-[#4A7C59]'
          }`}
          style={{ width: `${Math.min(100, Math.max(8, progressPercent))}%` }}
        />
      </div>
    )}
    {footer && <div className="mt-2.5">{footer}</div>}
  </div>
);

export const Modal: React.FC<{
  open: boolean;
  onClose: () => void;
  title?: React.ReactNode;
  subtitle?: string;
  maxWidthClass?: string;
  children: React.ReactNode;
}> = ({
  open,
  onClose,
  title,
  subtitle,
  maxWidthClass = 'max-w-[680px]',
  children,
}) => {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#242821]/45 backdrop-blur-[2px] p-4 overflow-y-auto"
      onClick={onClose}
    >
      <div
        className={`w-full ${maxWidthClass} bg-white rounded-[18px] border border-[#E6DED1] shadow-(--shadow-modal) overflow-hidden my-auto`}
        onClick={(e) => e.stopPropagation()}
      >
        {(title || subtitle) && (
          <div className="flex items-start justify-between px-6 py-5 border-b border-[#EDE6DA]">
            <div>
              {title && (
                <div className="font-serif-editorial text-[22px] font-semibold text-[#242821] leading-tight">
                  {title}
                </div>
              )}
              {subtitle && (
                <p className="mt-1 text-[13px] text-[#6F7169]">{subtitle}</p>
              )}
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close modal"
              className="p-1.5 rounded-lg text-[#6F7169] hover:text-[#242821] hover:bg-[#F5F1EA] transition-colors cursor-pointer"
            >
              <X size={18} />
            </button>
          </div>
        )}
        {children}
      </div>
    </div>
  );
};
