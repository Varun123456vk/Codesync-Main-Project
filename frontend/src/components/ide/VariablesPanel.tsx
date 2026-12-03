import React, { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { CdpVariableNode } from '../../types';

interface VariablesPanelProps {
  variables: CdpVariableNode[];
  status: string;
}

const VariableTreeRow: React.FC<{ node: CdpVariableNode; depth: number }> = ({
  node,
  depth,
}) => {
  const [expanded, setExpanded] = useState(false);
  const hasChildren = node.expandable && node.children && node.children.length > 0;

  return (
    <div>
      <div
        onClick={() => hasChildren && setExpanded((v) => !v)}
        style={{ paddingLeft: `${depth * 12}px` }}
        className={`flex items-start justify-between gap-2 py-1 border-b border-[#F0ECE4] last:border-0 font-mono-code text-[11.5px] ${
          hasChildren ? 'cursor-pointer hover:bg-[#FAF6F0]' : ''
        }`}
      >
        <div className="flex items-center gap-1 min-w-0">
          {hasChildren ? (
            <span className="text-[#6F7169] shrink-0">
              {expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
            </span>
          ) : (
            <span className="w-3 shrink-0" />
          )}
          <span className="font-semibold text-[#4A7C59] truncate" title={node.name}>
            {node.name}
          </span>
          <span className="text-[10px] px-1 py-[0.5px] rounded bg-[#F5F1EA] text-[#6F7169] shrink-0">
            {node.type}
          </span>
        </div>
        <span
          className="text-[#242821] text-right break-all max-w-[140px]"
          title={node.value}
        >
          {node.value}
        </span>
      </div>
      {hasChildren && expanded && (
        <div>
          {node.children.map((child, idx) => (
            <VariableTreeRow
              key={`${node.name}-${child.name}-${idx}`}
              node={child}
              depth={depth + 1}
            />
          ))}
        </div>
      )}
    </div>
  );
};

export const VariablesPanel: React.FC<VariablesPanelProps> = ({
  variables,
  status,
}) => {
  return (
    <div className="bg-white rounded-[12px] border border-[#E6DED1] p-3">
      <div className="flex items-center justify-between mb-2">
        <span className="font-mono-code text-[10.5px] font-semibold uppercase tracking-wider text-[#6F7169]">
          VARIABLES
        </span>
        <span className="font-mono-code text-[10px] text-[#8E9087]">
          {variables.length} SCOPE ITEMS
        </span>
      </div>

      {status !== 'paused' ? (
        <div className="text-[11.5px] text-[#8E9087]">
          {status === 'running' || status === 'starting'
            ? 'Execution running — pause or hit a breakpoint to inspect scope variables.'
            : 'Start debugging to inspect runtime variables.'}
        </div>
      ) : variables.length === 0 ? (
        <div className="text-[11.5px] text-[#8E9087]">
          No local variables in selected frame.
        </div>
      ) : (
        <div className="max-h-[240px] overflow-y-auto">
          {variables.map((v, i) => (
            <VariableTreeRow key={`${v.name}-${i}`} node={v} depth={0} />
          ))}
        </div>
      )}
    </div>
  );
};
