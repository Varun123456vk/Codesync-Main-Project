import React from 'react';

interface CodeSyncLogoProps {
  size?: number;
  showWordmark?: boolean;
  subtitle?: string;
}

export const CodeSyncLogo: React.FC<CodeSyncLogoProps> = ({
  size = 34,
  showWordmark = true,
  subtitle,
}) => {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div
        className="flex items-center justify-center rounded-[10px] bg-white border border-[#E6DED1] shadow-xs overflow-hidden shrink-0"
        style={{ width: size, height: size, padding: Math.max(3, Math.round(size * 0.1)) }}
      >
        <img
          src="/logo-mark.png"
          alt="CodeSync logo"
          className="w-full h-full object-contain"
        />
      </div>
      {showWordmark && (
        <div className="flex flex-col leading-tight">
          <span className="text-[16px] font-semibold tracking-tight text-[#242821]">
            Code<span className="text-[#4A7C59]">Sync</span>
          </span>
          {subtitle && (
            <span className="inline-block mt-0.5 px-1.5 py-[1px] text-[9px] font-semibold tracking-[0.06em] uppercase rounded bg-[#EFEAE0] text-[#6F7169] border border-[#E6DED1] w-fit">
              {subtitle}
            </span>
          )}
        </div>
      )}
    </div>
  );
};
