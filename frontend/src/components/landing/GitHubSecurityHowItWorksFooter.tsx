import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  FolderGit2,
  GitBranch,
  KeyRound,
  Lock,
  MailCheck,
  Shield,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { CodeSyncLogo } from '../common/CodeSyncLogo';
import { StatusBadge } from '../common/TerraUI';

interface GitHubSecurityHowItWorksFooterProps {
  isAuthenticated: boolean;
}

const CURRENT_YEAR = new Date().getFullYear();

export const GitHubSecurityHowItWorksFooter: React.FC<GitHubSecurityHowItWorksFooterProps> = ({
  isAuthenticated,
}) => {
  const scrollTo = (id: string) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <>
      {/* Section 11 — GitHub Integration */}
      <section className="py-16 sm:py-24 bg-[#FAF6F0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-5">
            <StatusBadge tone="green">GitHub OAuth &amp; Zipball Import</StatusBadge>
            <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
              Bring Your Existing Projects Into CodeSync.
            </h2>
            <p className="text-[15.5px] text-[#6F7169] leading-relaxed">
              Connect your GitHub repositories and continue development inside a real-time
              collaborative IDE.
            </p>
            <div className="grid grid-cols-2 gap-2.5 text-[13px] text-[#242821]">
              {[
                'Folder hierarchy',
                'File contents',
                'Configuration files',
                'Dependencies',
                'Branch information',
                'Commit information',
              ].map((item) => (
                <div key={item} className="flex items-center gap-2">
                  <CheckCircle2 size={14} className="text-[#4A7C59] shrink-0" />
                  <span>{item}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-6 bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-4">
            <div className="flex items-center justify-between border-b border-[#E6DED1] pb-3">
              <div className="flex items-center gap-2 font-semibold text-[#242821] text-[14px]">
                <FolderGit2 size={16} className="text-[#4A7C59]" />
                <span>Import GitHub Repository</span>
              </div>
              <span className="inline-flex items-center gap-1 text-[11.5px] font-mono-code px-2 py-0.5 rounded bg-[#FAF6F0] border border-[#E6DED1] text-[#4D5048]">
                <GitBranch size={11} /> main
              </span>
            </div>

            <div className="space-y-2 text-[12px]">
              <div className="flex items-center justify-between text-[#4D5048]">
                <span>Extracting repository archive &amp; indexing files...</span>
                <span className="font-semibold text-[#4A7C59]">100%</span>
              </div>
              <div className="h-2 rounded-full bg-[#EFEAE0] overflow-hidden">
                <div className="h-full w-full bg-[#4A7C59] rounded-full" />
              </div>
            </div>

            <div className="rounded-[11px] bg-[#111714] border border-[#26332C] p-3.5 font-mono-code text-[11.5px] text-[#D4DFD8] space-y-1">
              <div className="text-[#8CC9A2]">acme/fullstack-portal @ main (a94f2c1)</div>
              <div className="pl-3">├── src/app.py</div>
              <div className="pl-3">├── src/components/Dashboard.tsx</div>
              <div className="pl-3">├── package.json</div>
              <div className="pl-3 text-[#8FA195]">└── requirements.txt</div>
            </div>
          </div>
        </div>
      </section>

      {/* Section 12 — Security Section */}
      <section id="security" className="py-16 sm:py-24 bg-[#F5F1EA] border-y border-[#E6DED1]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mx-auto text-center">
            <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
              Your Projects. Your Permissions. Your Control.
            </h2>
            <p className="mt-3.5 text-[15.5px] text-[#6F7169] leading-relaxed">
              Collaboration should be powerful without compromising project security. Every route,
              WebSocket room, and execution environment enforces server-side authorization.
            </p>
          </div>

          <div className="mt-12 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {[
              {
                icon: KeyRound,
                title: 'Secure Authentication',
                desc: 'Supabase Auth with JWKS/JWT verification and supported OAuth providers (Google & GitHub).',
              },
              {
                icon: MailCheck,
                title: 'Controlled Invitations',
                desc: 'Email-bound invitation links, cryptographic token hashing, expiry checks, and explicit acceptance.',
              },
              {
                icon: Users,
                title: 'Role-Based Access',
                desc: 'Owner, Editor, and Viewer permissions enforced on REST endpoints, WebSockets, and IDE actions.',
              },
              {
                icon: Shield,
                title: 'Protected Execution',
                desc: 'Isolated execution directories, stripped environment variables, and session-level access controls.',
              },
            ].map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="bg-white rounded-[15px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-3"
              >
                <div className="w-9 h-9 rounded-[10px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center">
                  <Icon size={18} />
                </div>
                <h3 className="text-[16px] font-semibold text-[#242821]">{title}</h3>
                <p className="text-[13px] text-[#6F7169] leading-relaxed">{desc}</p>
              </div>
            ))}
          </div>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-4 text-[12.5px] text-[#4D5048]">
            <span className="inline-flex items-center gap-1.5">
              <Lock size={13} className="text-[#4A7C59]" /> Private project access
            </span>
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck size={13} className="text-[#4A7C59]" /> Server-side authorization
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 size={13} className="text-[#4A7C59]" /> Authenticated WebSocket channels
            </span>
          </div>
        </div>
      </section>

      {/* Section 13 — How It Works */}
      <section id="how-it-works" className="py-16 sm:py-24 bg-[#FAF6F0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mx-auto text-center">
            <h2 className="font-serif-editorial text-[30px] sm:text-[40px] font-semibold text-[#242821] tracking-tight leading-tight">
              Start Building Together in Minutes.
            </h2>
          </div>

          <div className="mt-12 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {[
              {
                step: '01',
                title: 'Create or import a project.',
                desc: 'Start from a clean workspace or import an existing GitHub repository with branches and file tree intact.',
              },
              {
                step: '02',
                title: 'Invite your developers.',
                desc: 'Send secure email invitations with Owner, Editor, or Viewer permissions for controlled collaboration.',
              },
              {
                step: '03',
                title: 'Describe requirements or start coding.',
                desc: 'Write code together in Monaco + Yjs CRDT buffers with live cursors, diagnostics, and file synchronization.',
              },
              {
                step: '04',
                title: 'Build, debug and run together.',
                desc: 'Execute in isolated Cloud sandboxes or via your paired Local Agent, inspect variables, and preview web apps.',
              },
            ].map((item) => (
              <div
                key={item.step}
                className="bg-white rounded-[15px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-2.5"
              >
                <span className="inline-block font-mono-code text-[12px] font-bold px-2 py-0.5 rounded bg-[#E8F3EB] text-[#2F6340]">
                  Step {item.step}
                </span>
                <h3 className="text-[16px] font-semibold text-[#242821]">{item.title}</h3>
                <p className="text-[13px] text-[#6F7169] leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Section 14 — Call-To-Action */}
      <section className="py-16 sm:py-20 bg-[#18201C] text-white border-t border-[#26332C]">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <h2 className="font-serif-editorial text-[32px] sm:text-[44px] font-semibold tracking-tight leading-tight">
            Your Next Project Starts With CodeSync.
          </h2>
          <p className="mt-4 text-[16px] text-[#B7C5BC] max-w-2xl mx-auto leading-relaxed">
            Bring your ideas, your developers and your development workflow together in one
            intelligent workspace.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
            <Link
              to={isAuthenticated ? '/dashboard' : '/register'}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-[11px] bg-[#4A7C59] hover:bg-[#3D684A] text-white text-[14px] font-medium transition-colors"
            >
              <span>{isAuthenticated ? 'Go to Dashboard' : 'Start Building for Free'}</span>
              <ArrowRight size={15} />
            </Link>
            <button
              type="button"
              onClick={() => scrollTo('product')}
              className="inline-flex items-center gap-2 px-5 py-3 rounded-[11px] bg-[#223029] hover:bg-[#2C3E35] border border-[#364A3F] text-[#E4EBE6] text-[14px] font-medium transition-colors cursor-pointer"
            >
              Explore the Platform
            </button>
          </div>
        </div>
      </section>

      {/* Section 15 — Footer */}
      <footer className="bg-[#FAF6F0] border-t border-[#E6DED1] py-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-2 md:grid-cols-5 gap-8">
            <div className="col-span-2">
              <CodeSyncLogo size={32} />
              <p className="mt-3 text-[13.5px] font-medium text-[#242821]">
                Build Together. Code Together. Ship Together.
              </p>
              <p className="mt-1.5 text-[12.5px] text-[#6F7169] max-w-xs leading-relaxed">
                AI-powered real-time collaborative IDE with concurrent debugging and Cloud/Local
                runtime execution.
              </p>
            </div>

            <div>
              <h3 className="text-[12px] font-semibold uppercase tracking-[0.07em] text-[#242821] mb-3">
                Product
              </h3>
              <ul className="space-y-2 text-[13px] text-[#6F7169]">
                <li>
                  <a href="#collaboration-showcase" onClick={(e) => { e.preventDefault(); scrollTo('collaboration-showcase'); }} className="hover:text-[#242821]">
                    Collaborative IDE
                  </a>
                </li>
                <li>
                  <a href="#features" onClick={(e) => { e.preventDefault(); scrollTo('features'); }} className="hover:text-[#242821]">
                    AI Development
                  </a>
                </li>
                <li>
                  <a href="#features" onClick={(e) => { e.preventDefault(); scrollTo('features'); }} className="hover:text-[#242821]">
                    Debugging
                  </a>
                </li>
                <li>
                  <a href="#developers" onClick={(e) => { e.preventDefault(); scrollTo('developers'); }} className="hover:text-[#242821]">
                    Cloud &amp; Local Execution
                  </a>
                </li>
              </ul>
            </div>

            <div>
              <h3 className="text-[12px] font-semibold uppercase tracking-[0.07em] text-[#242821] mb-3">
                Resources
              </h3>
              <ul className="space-y-2 text-[13px] text-[#6F7169]">
                <li>
                  <a href="#how-it-works" onClick={(e) => { e.preventDefault(); scrollTo('how-it-works'); }} className="hover:text-[#242821]">
                    Getting Started
                  </a>
                </li>
                <li>
                  <a href="#developers" onClick={(e) => { e.preventDefault(); scrollTo('developers'); }} className="hover:text-[#242821]">
                    Supported Languages
                  </a>
                </li>
                <li>
                  <Link to="/register" className="hover:text-[#242821]">
                    Create Account
                  </Link>
                </li>
                <li>
                  <Link to="/login" className="hover:text-[#242821]">
                    Sign In
                  </Link>
                </li>
              </ul>
            </div>

            <div>
              <h3 className="text-[12px] font-semibold uppercase tracking-[0.07em] text-[#242821] mb-3">
                Security
              </h3>
              <ul className="space-y-2 text-[13px] text-[#6F7169]">
                <li>
                  <a href="#security" onClick={(e) => { e.preventDefault(); scrollTo('security'); }} className="hover:text-[#242821]">
                    Access Control
                  </a>
                </li>
                <li>
                  <a href="#security" onClick={(e) => { e.preventDefault(); scrollTo('security'); }} className="hover:text-[#242821]">
                    Authentication
                  </a>
                </li>
                <li>
                  <a href="#security" onClick={(e) => { e.preventDefault(); scrollTo('security'); }} className="hover:text-[#242821]">
                    Execution Isolation
                  </a>
                </li>
              </ul>
            </div>
          </div>

          <div className="mt-10 pt-6 border-t border-[#E6DED1] flex flex-wrap items-center justify-between gap-3 text-[12px] text-[#8E9087]">
            <span>© {CURRENT_YEAR} CodeSync. Built for collaborative engineering.</span>
            <span>Real-Time IDE • Concurrent Debugging • Cloud &amp; Local Runtimes</span>
          </div>
        </div>
      </footer>
    </>
  );
};
