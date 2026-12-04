import React from 'react';
import { AlertTriangle, RefreshCw, RotateCcw, X } from 'lucide-react';
import type { ChangedLineRange } from '../../types';
import { ButtonLoader } from '../common/LoadingStates';

interface CodeChangeBannerProps {
  filePath: string;
  modifiedBy?: string | null;
  changedLineRange?: ChangedLineRange | null;
  restarting?: boolean;
  refreshing?: boolean;
  canRestart?: boolean;
  onRestartDebugging: () => void;
  onRefreshView: () => void;
  onDismiss: () => void;
}

export const CodeChangeBanner: React.FC<CodeChangeBannerProps> = ({
  filePath,
  modifiedBy,
  changedLineRange,
  restarting = false,
  refreshing = false,
  canRestart = true,
  onRestartDebugging,
  onRefreshView,
  onDismiss,
}) => {
  const fileName = filePath.split('/').pop() || filePath;
  const lineText =
    changedLineRange && changedLineRange.start_line > 0
      ? changedLineRange.end_line > changedLineRange.start_line
        ? `Lines ${changedLineRange.start_line}–${changedLineRange.end_line}`
        : `Line ${changedLineRange.start_line}`
      : null;

  return (
    <div
      role="status"
      data-testid="code-change-banner"
      className="px-3.5 py-2 bg-[#2B2416] border-b border-[#634C22] text-[#F4D594] text-[12px] flex items-center justify-between gap-3 flex-wrap shrink-0"
    >
      <div className="flex items-center gap-2.5 min-w-0 flex-wrap">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#3E3119] border border-[#755A26] text-[#F8CA71] text-[10.5px] font-semibold uppercase tracking-wide shrink-0">
          <span className="w-1.5 h-1.5 rounded-full bg-[#E2B259]" />
          Stale
        </span>
        <AlertTriangle size={14} className="text-[#E2B259] shrink-0" />
        <span className="text-[#FCE3AE]">
          Code changed since this debug session started. Execution state may belong to an older version.
        </span>
        <span className="font-mono-code text-[11px] px-2 py-0.5 rounded bg-[#1E1A11] border border-[#4E3D1C] text-[#F4D594]">
          {fileName}
          {lineText ? ` · ${lineText}` : ''}
        </span>
        {modifiedBy && (
          <span className="text-[11px] text-[#E6C78A]">
            Modified by <strong className="text-[#FCE3AE]">{modifiedBy}</strong>
          </span>
        )}
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        {canRestart && (
          <button
            type="button"
            disabled={restarting}
            aria-busy={restarting || undefined}
            onClick={onRestartDebugging}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[7px] bg-[#C84C45] hover:bg-[#B33D37] text-white text-[11.5px] font-semibold disabled:opacity-50 cursor-pointer disabled:cursor-not-allowed transition-colors terra-pressable"
          >
            <ButtonLoader
              loading={restarting}
              loadingText="Restarting..."
              icon={<RotateCcw size={12} />}
              spinnerSize={12}
            >
              Restart Debugging
            </ButtonLoader>
          </button>
        )}

        <button
          type="button"
          disabled={refreshing}
          aria-busy={refreshing || undefined}
          onClick={onRefreshView}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[7px] bg-[#3C321E] hover:bg-[#4C3F27] border border-[#634C22] text-[#FCE3AE] text-[11.5px] font-medium disabled:opacity-50 cursor-pointer disabled:cursor-not-allowed transition-colors terra-pressable"
        >
          <ButtonLoader
            loading={refreshing}
            loadingText="Refreshing..."
            icon={<RefreshCw size={12} />}
            spinnerSize={12}
          >
            Refresh View
          </ButtonLoader>
        </button>

        <button
          type="button"
          onClick={onDismiss}
          title="Dismiss notification (debug session remains marked Stale)"
          className="inline-flex items-center gap-1 px-2 py-1 rounded-[7px] hover:bg-[#3C321E] text-[#DFC184] hover:text-[#FCE3AE] text-[11.5px] cursor-pointer transition-colors terra-pressable"
        >
          <X size={13} />
          <span>Dismiss</span>
        </button>
      </div>
    </div>
  );
};
