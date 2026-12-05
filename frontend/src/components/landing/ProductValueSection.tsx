import React from 'react';
import {
  Bug,
  Cloud,
  Code2,
  FolderTree,
  Laptop,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';
import { Avatar, StatusBadge } from '../common/TerraUI';

export const ProductValueSection: React.FC = () => {
  return (
    <section id="features" className="py-16 sm:py-24 bg-[#F5F1EA] border-y border-[#E6DED1]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="max-w-2xl mx-auto text-center">
          <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
            Everything Your Development Workflow Needs.
          </h2>
          <p className="mt-3.5 text-[15.5px] text-[#6F7169] leading-relaxed">
            From the first project description to the final execution, CodeSync brings your entire
            development workflow into one collaborative environment.
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {/* Card 1 — Real-Time Collaboration */}
          <article className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4 hover:border-[#4A7C59]/45 transition-colors">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="w-9 h-9 rounded-[10px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
                  <Users size={18} />
                </span>
                <StatusBadge tone="green">Available</StatusBadge>
              </div>
              <h3 className="text-[17px] font-semibold text-[#242821]">
                Code Together, Instantly.
              </h3>
              <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">
                Work in the same project with multiple developers. See live cursors, file changes,
                collaborator activity and synchronized source code.
              </p>
            </div>
            <div className="rounded-[11px] bg-[#111714] border border-[#26332C] p-3 font-mono-code text-[11px] text-[#D4DFD8] space-y-1.5">
              <div className="flex items-center justify-between text-[#8FA195] text-[10.5px]">
                <span>api/routes.py</span>
                <div className="flex -space-x-1">
                  <Avatar name="Dev A" size="xs" />
                  <Avatar name="Dev B" size="xs" />
                </div>
              </div>
              <div>
                <span className="text-[#8CC9A2]">async def</span> list_tasks():
                <span className="ml-1.5 px-1.5 rounded bg-[#3B82F6] text-white text-[9.5px] font-sans">
                  Dev A L12
                </span>
              </div>
              <div className="pl-3 text-[#98ABA0]">
                return await repo.fetch()
                <span className="ml-1.5 px-1.5 rounded bg-[#4A7C59] text-white text-[9.5px] font-sans">
                  Dev B L13
                </span>
              </div>
            </div>
          </article>

          {/* Card 2 — AI Full-Project Development */}
          <article className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4 hover:border-[#4A7C59]/45 transition-colors">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="w-9 h-9 rounded-[10px] bg-[#FCF4E1] text-[#B58C49] flex items-center justify-center">
                  <Sparkles size={18} />
                </span>
                <StatusBadge tone="amber">Planned Workflow</StatusBadge>
              </div>
              <h3 className="text-[17px] font-semibold text-[#242821]">
                Describe It. Build It.
              </h3>
              <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">
                Turn natural-language requirements into complete project structures, source files,
                configurations and working application implementations.
              </p>
            </div>
            <div className="rounded-[11px] bg-[#FAF6F0] border border-[#E6DED1] p-3 text-[11.5px] space-y-2">
              <div className="px-2.5 py-1.5 rounded-[8px] bg-white border border-[#E6DED1] text-[#242821] truncate">
                &ldquo;Build an employee management app...&rdquo;
              </div>
              <div className="flex items-center gap-2 font-mono-code text-[11px] text-[#4A7C59]">
                <FolderTree size={13} />
                <span>frontend/ • backend/ • auth.py</span>
              </div>
            </div>
          </article>

          {/* Card 3 — Concurrent Debugging */}
          <article className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4 hover:border-[#4A7C59]/45 transition-colors">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="w-9 h-9 rounded-[10px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
                  <Bug size={18} />
                </span>
                <StatusBadge tone="green">Available</StatusBadge>
              </div>
              <h3 className="text-[17px] font-semibold text-[#242821]">
                Develop While Others Debug.
              </h3>
              <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">
                One developer can edit the shared project while another independently debugs an
                isolated source snapshot. Track revisions without interrupting the team.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <div className="rounded-[9px] bg-[#FAF6F0] border border-[#E6DED1] p-2.5">
                <div className="font-semibold text-[#242821]">Editor (Rev 25)</div>
                <div className="text-[#6F7169] mt-0.5 font-mono-code">Editing agent.py</div>
              </div>
              <div className="rounded-[9px] bg-[#18201C] border border-[#26332C] p-2.5 text-[#E4EBE6]">
                <div className="font-semibold text-[#F5C87A]">Debug (Rev 24)</div>
                <div className="text-[#8FA195] mt-0.5 font-mono-code">Paused L14</div>
              </div>
            </div>
          </article>

          {/* Card 4 — Cloud and Local Execution */}
          <article className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4 hover:border-[#4A7C59]/45 transition-colors">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="w-9 h-9 rounded-[10px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
                  <Cloud size={18} />
                </span>
                <StatusBadge tone="green">Available</StatusBadge>
              </div>
              <h3 className="text-[17px] font-semibold text-[#242821]">
                Run Projects Your Way.
              </h3>
              <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">
                Execute applications in isolated cloud environments or through the CodeSync Local
                Agent using runtimes installed on your machine.
              </p>
            </div>
            <div className="flex items-center justify-between gap-2 rounded-[11px] bg-[#FAF6F0] border border-[#E6DED1] p-2.5 text-[11.5px]">
              <span className="inline-flex items-center gap-1.5 font-medium text-[#2F6340]">
                <Cloud size={13} /> Cloud Runner
              </span>
              <span className="text-[#8E9087]">⇄</span>
              <span className="inline-flex items-center gap-1.5 font-medium text-[#9E563B]">
                <Laptop size={13} /> Local Agent
              </span>
            </div>
          </article>

          {/* Card 5 — Multi-Language Development */}
          <article className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4 hover:border-[#4A7C59]/45 transition-colors">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="w-9 h-9 rounded-[10px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
                  <Code2 size={18} />
                </span>
                <StatusBadge tone="green">Available</StatusBadge>
              </div>
              <h3 className="text-[17px] font-semibold text-[#242821]">
                One Workspace. Multiple Languages.
              </h3>
              <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">
                Develop across Python, Java, JavaScript, TypeScript, C, C++, HTML, CSS and other
                supported technologies with verified runtime detection.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5 font-mono-code text-[11px]">
              {['main.py', 'app.js', 'index.html', 'styles.css', 'query.sql', 'Main.java'].map(
                (tab) => (
                  <span
                    key={tab}
                    className="px-2 py-1 rounded-[7px] bg-[#FAF6F0] border border-[#E6DED1] text-[#242821]"
                  >
                    {tab}
                  </span>
                )
              )}
            </div>
          </article>

          {/* Card 6 — Secure Team Collaboration */}
          <article className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4 hover:border-[#4A7C59]/45 transition-colors">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="w-9 h-9 rounded-[10px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
                  <ShieldCheck size={18} />
                </span>
                <StatusBadge tone="green">Available</StatusBadge>
              </div>
              <h3 className="text-[17px] font-semibold text-[#242821]">
                Share Projects With Confidence.
              </h3>
              <p className="mt-1.5 text-[13.5px] text-[#6F7169] leading-relaxed">
                Invite team members through secure authentication, role-based permissions and
                controlled project access.
              </p>
            </div>
            <div className="rounded-[11px] bg-[#FAF6F0] border border-[#E6DED1] p-2.5 space-y-1.5 text-[11.5px]">
              <div className="flex items-center justify-between">
                <span className="font-medium text-[#242821]">Owner • Editor • Viewer</span>
                <StatusBadge tone="green">RBAC</StatusBadge>
              </div>
              <div className="text-[#6F7169] text-[11px]">
                Single-use email invitations &amp; server-side permission checks
              </div>
            </div>
          </article>
        </div>
      </div>
    </section>
  );
};
