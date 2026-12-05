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
import { Feature3DCard } from './3d/Feature3DCard';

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
          <Feature3DCard
            icon={<Users size={18} />}
            iconBgClass="bg-[#E8F3EB] text-[#4A7C59]"
            badgeLabel="Available"
            badgeTone="green"
            title="Code Together, Instantly."
            description="Work in the same project with multiple developers. See live cursors, file changes, collaborator activity and synchronized source code."
            visual={
              <div className="rounded-[11px] bg-[#111714] border border-[#26332C] p-3 font-mono-code text-[11px] text-[#D4DFD8] space-y-1.5 shadow-inner">
                <div className="flex items-center justify-between text-[#8FA195] text-[10.5px]">
                  <span>api/routes.py</span>
                  <div className="flex -space-x-1">
                    <Avatar name="Dev A" size="xs" />
                    <Avatar name="Dev B" size="xs" />
                    <Avatar name="Dev C" size="xs" />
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
            }
          />

          <Feature3DCard
            icon={<Sparkles size={18} />}
            iconBgClass="bg-[#FCF4E1] text-[#B58C49]"
            badgeLabel="Planned Workflow"
            badgeTone="amber"
            title="Describe It. Build It."
            description="Turn natural-language requirements into complete project structures, source files, configurations and working application implementations."
            visual={
              <div className="rounded-[11px] bg-[#FAF6F0] border border-[#E6DED1] p-3 text-[11.5px] space-y-2">
                <div className="px-2.5 py-1.5 rounded-[8px] bg-white border border-[#E6DED1] text-[#242821] truncate shadow-2xs">
                  &ldquo;Build an employee management app...&rdquo;
                </div>
                <div className="flex items-center gap-2 font-mono-code text-[11px] text-[#4A7C59]">
                  <FolderTree size={13} />
                  <span>frontend/ • backend/ • auth.py</span>
                </div>
              </div>
            }
          />

          <Feature3DCard
            icon={<Bug size={18} />}
            iconBgClass="bg-[#E8F3EB] text-[#4A7C59]"
            badgeLabel="Available"
            badgeTone="green"
            title="Develop While Others Debug."
            description="One developer can edit the shared project while another independently debugs an isolated source snapshot. Track revisions without interrupting the team."
            visual={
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
            }
          />

          <Feature3DCard
            icon={<Cloud size={18} />}
            iconBgClass="bg-[#E8F3EB] text-[#4A7C59]"
            badgeLabel="Available"
            badgeTone="green"
            title="Run Projects Your Way."
            description="Execute applications in isolated cloud environments or through the CodeSync Local Agent using runtimes installed on your machine."
            visual={
              <div className="flex items-center justify-between gap-2 rounded-[11px] bg-[#FAF6F0] border border-[#E6DED1] p-2.5 text-[11.5px]">
                <span className="inline-flex items-center gap-1.5 font-medium text-[#2F6340]">
                  <Cloud size={13} /> Cloud Runner
                </span>
                <span className="text-[#8E9087]">⇄</span>
                <span className="inline-flex items-center gap-1.5 font-medium text-[#9E563B]">
                  <Laptop size={13} /> Local Agent
                </span>
              </div>
            }
          />

          <Feature3DCard
            icon={<Code2 size={18} />}
            iconBgClass="bg-[#E8F3EB] text-[#4A7C59]"
            badgeLabel="Available"
            badgeTone="green"
            title="One Workspace. Multiple Languages."
            description="Develop across Python, Java, JavaScript, TypeScript, C, C++, HTML, CSS and other supported technologies with verified runtime detection."
            visual={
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
            }
          />

          <Feature3DCard
            icon={<ShieldCheck size={18} />}
            iconBgClass="bg-[#E8F3EB] text-[#4A7C59]"
            badgeLabel="Available"
            badgeTone="green"
            title="Share Projects With Confidence."
            description="Invite team members through secure authentication, role-based permissions and controlled project access."
            visual={
              <div className="rounded-[11px] bg-[#FAF6F0] border border-[#E6DED1] p-2.5 space-y-1.5 text-[11.5px]">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-[#242821]">Owner • Editor • Viewer</span>
                  <StatusBadge tone="green">RBAC</StatusBadge>
                </div>
                <div className="text-[#6F7169] text-[11px]">
                  Single-use email invitations &amp; server-side permission checks
                </div>
              </div>
            }
          />
        </div>
      </div>
    </section>
  );
};
