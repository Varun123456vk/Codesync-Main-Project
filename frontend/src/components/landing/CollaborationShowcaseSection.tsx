import React from 'react';
import { Activity, AlertTriangle, Bug, FilePlus2, GitBranch } from 'lucide-react';
import { Avatar, StatusBadge } from '../common/TerraUI';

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

        {/* Large Multi-Developer IDE Showcase */}
        <div className="mt-12 rounded-[18px] border border-[#26332C] bg-[#111714] shadow-[0_20px_60px_rgba(24,32,28,0.18)] overflow-hidden text-[#E4EBE6]">
          {/* Divergence Notification Bar */}
          <div className="px-4 py-2.5 bg-[#2A2216] border-b border-[#5E4725] flex flex-wrap items-center justify-between gap-2 text-[12px]">
            <div className="flex items-center gap-2 text-[#F5C87A]">
              <AlertTriangle size={14} className="shrink-0" />
              <span>
                <strong>Source revision divergence:</strong> Developer A updated{' '}
                <code className="font-mono-code text-white">agent.py</code> while Developer B is
                debugging snapshot <code className="font-mono-code text-white">rev 24</code>.
              </span>
            </div>
            <span className="px-2 py-0.5 rounded bg-[#3B2E1A] border border-[#735629] text-[11px] font-medium text-[#F5C87A]">
              Stale Snapshot Notice
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12">
            {/* Shared Project Tree & Online Presence */}
            <div className="lg:col-span-4 bg-[#151C18] border-b lg:border-b-0 lg:border-r border-[#26332C] p-4 space-y-5">
              <div>
                <div className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#7D9184] mb-2.5">
                  Shared Project Tree
                </div>
                <div className="space-y-1.5 font-mono-code text-[12px]">
                  <div className="flex items-center justify-between px-2.5 py-1.5 rounded bg-[#223029] text-white">
                    <span>src/agent.py</span>
                    <span className="text-[10px] font-sans px-1.5 py-0.5 rounded bg-[#3B82F6] text-white">
                      Dev A editing
                    </span>
                  </div>
                  <div className="flex items-center justify-between px-2.5 py-1.5 rounded bg-[#1C2621] text-[#E4EBE6]">
                    <span>src/main.py</span>
                    <span className="text-[10px] font-sans px-1.5 py-0.5 rounded bg-[#B58C49] text-white">
                      Dev B debugging
                    </span>
                  </div>
                  <div className="flex items-center justify-between px-2.5 py-1.5 rounded bg-[#18201C] text-[#B7C5BC]">
                    <span className="inline-flex items-center gap-1.5">
                      <FilePlus2 size={12} className="text-[#7CE3A0]" />
                      src/database.py
                    </span>
                    <span className="text-[10px] font-sans px-1.5 py-0.5 rounded bg-[#4A7C59] text-white">
                      Dev C created
                    </span>
                  </div>
                </div>
              </div>

              <div>
                <div className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#7D9184] mb-2.5">
                  Online Presence
                </div>
                <div className="space-y-2 text-[12px]">
                  {[
                    { name: 'Developer A', role: 'Editor • agent.py:18', badge: 'Editing' },
                    { name: 'Developer B', role: 'Owner • main.py:14 (Rev 24)', badge: 'Debugging' },
                    { name: 'Developer C', role: 'Editor • database.py', badge: 'Created File' },
                  ].map((dev) => (
                    <div
                      key={dev.name}
                      className="flex items-center justify-between gap-2 px-2.5 py-2 rounded-[9px] bg-[#111714] border border-[#26332C]"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <Avatar name={dev.name} size="xs" status="Online" />
                        <div className="min-w-0">
                          <div className="font-medium text-white truncate">{dev.name}</div>
                          <div className="text-[10.5px] text-[#8FA195] truncate">{dev.role}</div>
                        </div>
                      </div>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-[#223029] text-[#7CE3A0] shrink-0">
                        {dev.badge}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Dual Live Workspace View */}
            <div className="lg:col-span-8 p-4 sm:p-5 grid grid-cols-1 md:grid-cols-2 gap-4 bg-[#111714]">
              <div className="rounded-[12px] border border-[#26332C] bg-[#161E1A] overflow-hidden">
                <div className="px-3 py-2 border-b border-[#26332C] flex items-center justify-between text-[11.5px]">
                  <span className="font-mono-code text-white">agent.py — Live Yjs Buffer</span>
                  <StatusBadge tone="blue">Rev 25</StatusBadge>
                </div>
                <div className="p-3.5 font-mono-code text-[11.5px] leading-6 text-[#D4DFD8]">
                  <div>
                    <span className="text-[#8CC9A2]">def</span> sync_workspace(project_id):
                  </div>
                  <div className="pl-3">
                    db = connect_database()
                    <span className="ml-1 px-1.5 rounded bg-[#3B82F6] text-white text-[9.5px] font-sans">
                      Dev A
                    </span>
                  </div>
                  <div className="pl-3 text-[#8FA195]"># Auto-merged with Yjs CRDT</div>
                  <div className="pl-3">
                    <span className="text-[#8CC9A2]">return</span> db.verify_schema(project_id)
                  </div>
                </div>
              </div>

              <div className="rounded-[12px] border border-[#26332C] bg-[#161E1A] overflow-hidden">
                <div className="px-3 py-2 border-b border-[#26332C] flex items-center justify-between text-[11.5px]">
                  <span className="font-mono-code text-white">main.py — Debug Snapshot</span>
                  <StatusBadge tone="amber">Rev 24</StatusBadge>
                </div>
                <div className="p-3.5 font-mono-code text-[11.5px] leading-6 text-[#D4DFD8]">
                  <div>
                    <span className="text-[#8CC9A2]">def</span> handle_request(payload):
                  </div>
                  <div className="pl-3 bg-[#2B2415] border-l-2 border-[#F5C87A] -mx-3.5 px-6 text-white">
                    result = validate(payload)
                    <span className="ml-1 px-1.5 rounded bg-[#B58C49] text-white text-[9.5px] font-sans">
                      Dev B Paused
                    </span>
                  </div>
                  <div className="pl-3 text-[#8FA195]"># Isolated from Dev A&apos;s edits</div>
                  <div className="pl-3">
                    <span className="text-[#8CC9A2]">return</span> {'{'}&quot;ok&quot;: result{'}'}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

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
