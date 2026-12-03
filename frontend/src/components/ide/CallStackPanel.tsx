import React from 'react';
import type { CdpCallFrame } from '../../types';

interface CallStackPanelProps {
  frames: CdpCallFrame[];
  selectedFrameId?: string | null;
  canControl: boolean;
  status: string;
  onSelectFrame: (frame: CdpCallFrame, index: number) => void;
}

export const CallStackPanel: React.FC<CallStackPanelProps> = ({
  frames,
  selectedFrameId,
  canControl,
  status,
  onSelectFrame,
}) => {
  return (
    <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
      <div className="flex items-center justify-between mb-2">
        <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
          CALL STACK
        </span>
        <span className="font-mono-code text-[10px] text-[#8E9087]">
          {frames.length} {frames.length === 1 ? 'FRAME' : 'FRAMES'}
        </span>
      </div>

      {status !== 'paused' || frames.length === 0 ? (
        <div className="text-[11.5px] text-[#8E9087]">
          No active call frames.
        </div>
      ) : (
        <div className="space-y-1.5 max-h-[200px] overflow-y-auto font-mono-code text-[11px]">
          {frames.map((frame, idx) => {
            const isSelected = selectedFrameId
              ? frame.frame_id === selectedFrameId
              : idx === 0;
            return (
              <button
                key={`${frame.frame_id}-${idx}`}
                type="button"
                disabled={!canControl}
                onClick={() => onSelectFrame(frame, idx)}
                className={`w-full text-left p-2 rounded-[8px] border transition-colors ${
                  isSelected
                    ? 'bg-[#E8F3EB] border-[#CBEAD2] text-[#242821]'
                    : 'bg-[#FAF6F0] border-[#EDE6DA] text-[#4E5149] hover:bg-[#F0ECE4]'
                } ${canControl ? 'cursor-pointer' : 'cursor-default opacity-85'}`}
              >
                <div className="flex items-center justify-between gap-2 font-semibold">
                  <span className="truncate">{frame.function_name}</span>
                  <span className="text-[#4A7C59] shrink-0">
                    {frame.file_path}:{frame.line}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};
