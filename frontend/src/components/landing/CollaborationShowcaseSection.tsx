import React, { Suspense, lazy } from 'react';
import { Activity, Bug, GitBranch } from 'lucide-react';

const CollaborativeWorkspace3D = lazy(() =>
  import('./3d/CollaborativeWorkspace3D').then((m) => ({ default: m.CollaborativeWorkspace3D }))
);

export const CollaborationShowcaseSection: React.FC = () => {
  return (
    <section id="collaboration-showcase" className="py-16 sm:py-24 bg-[#FAF6F0]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="max-w-2xl mx-auto text-center">
          <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
            One Workspace. Your Entire Team. In Sync.
          </h2>
          <p className="mt-3.5 text-[15.5px] text-[#6F7169] leading-relaxed">
            Stop passing files around and waiting for someone to finish. Developers can edit,
            inspect and debug the same project simultaneously.
          </p>
        </div>

        <Suspense
          fallback={
            <div className="mt-12 h-[300px] rounded-[18px] border border-[#E6DED1] bg-[#F5F1EA] terra-skeleton" />
          }
        >
          <CollaborativeWorkspace3D />
        </Suspense>

        {/* Three Explanatory Points */}
        <div className="mt-10 grid grid-cols-1 md:grid-cols-3 gap-6">
          {[
            {
              icon: GitBranch,
              title: '1. Live source synchronization.',
              desc: 'Yjs CRDT document rooms merge concurrent edits character-by-character over WebSockets and persist snapshots to PostgreSQL.',
            },
            {
              icon: Bug,
              title: '2. Independent debugging sessions.',
              desc: 'Each debugger binds to its own execution session and source snapshot so teammates can keep coding uninterrupted.',
            },
            {
              icon: Activity,
              title: '3. Transparent project activity.',
              desc: 'Track online presence, file creation, role updates, and revision divergence notifications in real time across the team.',
            },
          ].map(({ icon: Icon, title, desc }) => (
            <div
              key={title}
              className="bg-white rounded-[14px] border border-[#E6DED1] p-5 shadow-(--shadow-card)"
            >
              <div className="w-8 h-8 rounded-[9px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center mb-3">
                <Icon size={16} />
              </div>
              <h3 className="text-[15.5px] font-semibold text-[#242821]">{title}</h3>
              <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
