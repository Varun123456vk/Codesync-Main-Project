import React from 'react';
import { FolderGit2, GitBranch, GitCommitHorizontal } from 'lucide-react';
import { Tilt3DStage } from './Tilt3DStage';

export const GitHubIntegration3D: React.FC = () => {
  return (
    <Tilt3DStage maxTiltDeg={3.8} baseRotateX={1.6}>
      <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-[0_18px_45px_rgba(36,40,33,0.10)] space-y-4">
        <div className="flex items-center justify-between border-b border-[#E6DED1] pb-3">
          <div className="flex items-center gap-2 font-semibold text-[#242821] text-[14px]">
            <FolderGit2 size={16} className="text-[#4A7C59]" />
            <span>Repository → CodeSync Workspace</span>
          </div>
          <span className="inline-flex items-center gap-1 text-[11.5px] font-mono-code px-2 py-0.5 rounded bg-[#FAF6F0] border border-[#E6DED1] text-[#4D5048]">
            <GitBranch size={11} /> main
          </span>
        </div>

        {/* Commit History Nodes */}
        <div className="flex items-center justify-between gap-2 text-[11px] font-mono-code text-[#6F7169] px-1">
          <span className="inline-flex items-center gap-1 text-[#2F6340]">
            <GitCommitHorizontal size={14} /> a94f2c1
          </span>
          <span className="flex-1 h-[2px] bg-gradient-to-r from-[#4A7C59] to-[#CBEAD2]" />
          <span>zipball archive</span>
          <span className="flex-1 h-[2px] bg-gradient-to-r from-[#CBEAD2] to-[#4A7C59]" />
          <span className="px-2 py-0.5 rounded bg-[#E8F3EB] text-[#2F6340] font-semibold">
            Workspace Ready
          </span>
        </div>

        <div className="rounded-[11px] bg-[#111714] border border-[#26332C] p-3.5 font-mono-code text-[11.5px] text-[#D4DFD8] space-y-1">
          <div className="text-[#8CC9A2]">acme/fullstack-portal @ main (a94f2c1)</div>
          <div className="pl-3">├── src/app.py</div>
          <div className="pl-3">├── src/components/Dashboard.tsx</div>
          <div className="pl-3">├── package.json</div>
          <div className="pl-3 text-[#8FA195]">└── requirements.txt</div>
        </div>
      </div>
    </Tilt3DStage>
  );
};
