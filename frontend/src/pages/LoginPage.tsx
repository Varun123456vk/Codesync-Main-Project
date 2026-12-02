import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Bug,
  Check,
  Code2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  RefreshCw,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('varun@example.com');
  const [password, setPassword] = useState('CodeSync123!');
  const [showPassword, setShowPassword] = useState(false);
  const [keepActive, setKeepActive] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    if (!email.trim() || !password) {
      setError('Please enter your email or username and password.');
      return;
    }
    setLoading(true);
    try {
      await login(email.trim(), password, keepActive);
      navigate('/dashboard');
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(
        typeof detail === 'string'
          ? detail
          : 'Invalid credentials. Verify your email and password.'
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-between bg-[#FAF6F0] text-[#242821]">
      <div className="flex-1 flex items-center justify-center px-4 sm:px-8 py-8">
        <div className="w-full max-w-[1160px] grid grid-cols-1 lg:grid-cols-[1.08fr_0.92fr] gap-10 lg:gap-14 items-center">
          {/* Left Branding Section */}
          <div className="flex flex-col justify-between space-y-7">
            <div className="flex items-center justify-between gap-4 flex-wrap">
              <CodeSyncLogo size={36} subtitle="MESH PROTOCOL" />
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white border border-[#E6DED1] text-[11.5px] font-medium text-[#4E5149] shadow-2xs">
                <span className="w-2 h-2 rounded-full bg-[#4A7C59]" />
                v1.0 Workspace Ready
              </span>
            </div>

            <div>
              <span className="inline-block px-2.5 py-1 rounded-[6px] bg-[#E3F0E6] text-[#356348] text-[10.5px] font-semibold tracking-[0.07em] uppercase">
                PEER-TO-PEER CONCURRENCY
              </span>
              <h1 className="mt-4 font-serif-editorial text-[40px] sm:text-[48px] font-semibold leading-[1.08] tracking-[-0.02em] text-[#242821]">
                Build Together.
                <br />
                Debug Together.
              </h1>
              <p className="mt-4 text-[15px] leading-relaxed text-[#6F7169] max-w-[500px]">
                A collaborative development workspace where distributed engineering
                teams write, synchronize, and debug code concurrently in real time.
              </p>
            </div>

            {/* 3 Feature Cards with subtle topology connector */}
            <div className="relative space-y-3.5">
              <div className="hidden sm:block absolute left-7 top-6 bottom-6 w-px border-l border-dashed border-[#D8CFC1]" />

              {[
                {
                  icon: <Code2 size={16} />,
                  title: 'Real-Time Collaboration',
                  desc: 'Edit shared source code simultaneously with conflict-free CRDT resolution.',
                },
                {
                  icon: <RefreshCw size={16} />,
                  title: 'Synchronized Workspace',
                  desc: 'Keep team members unified across shared project files, revisions, and execution output.',
                },
                {
                  icon: <Bug size={16} />,
                  title: 'Collaborative Debugging',
                  desc: 'Coordinate step-through debugging, variable evaluation, and stack trace inspection live.',
                },
              ].map((card) => (
                <div
                  key={card.title}
                  className="relative z-10 flex items-start gap-3.5 p-4 rounded-[14px] bg-white border border-[#E6DED1] shadow-(--shadow-card)"
                >
                  <div className="w-8 h-8 rounded-[8px] bg-[#E5F3E9] text-[#4A7C59] flex items-center justify-center shrink-0 mt-0.5">
                    {card.icon}
                  </div>
                  <div>
                    <div className="text-[14px] font-semibold text-[#242821]">
                      {card.title}
                    </div>
                    <p className="mt-0.5 text-[12.5px] text-[#6F7169] leading-relaxed">
                      {card.desc}
                    </p>
                  </div>
                </div>
              ))}
            </div>

            <div className="flex items-center justify-between flex-wrap gap-3 pt-1 text-[12px] text-[#6F7169]">
              <span>Designed for developers, built for collaboration.</span>
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#E6DED1] text-[#242821] font-medium">
                <span className="w-2 h-2 rounded-full bg-[#4A7C59]" />
                Sync engine operational
              </span>
            </div>
          </div>

          {/* Right Login Card */}
          <div className="flex flex-col items-center">
            <div className="w-full max-w-[430px] bg-white rounded-[18px] border border-[#E6DED1] p-7 sm:p-8 shadow-(--shadow-card)">
              <div className="mb-5">
                <CodeSyncLogo size={36} showWordmark={false} />
              </div>
              <h2 className="font-serif-editorial text-[28px] font-semibold text-[#242821] leading-tight">
                Welcome back
              </h2>
              <p className="mt-1 text-[13px] text-[#6F7169]">
                Sign in to continue to your collaborative workspace.
              </p>

              {error && (
                <div className="mt-4 p-3 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#B33A34]">
                  {error}
                </div>
              )}

              {infoMsg && (
                <div className="mt-4 p-3 rounded-[10px] bg-[#FCF4E1] border border-[#EAD7A7] text-[12.5px] text-[#8E6826]">
                  {infoMsg}
                </div>
              )}

              <form onSubmit={handleSubmit} className="mt-5 space-y-4">
                <div>
                  <label className="block text-[12px] font-medium text-[#242821] mb-1.5">
                    Email address
                  </label>
                  <div className="relative">
                    <Mail
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087]"
                    />
                    <input
                      type="text"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      className="w-full pl-10 pr-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] text-[#242821] focus:outline-none focus:border-[#4A7C59] focus:bg-white transition-colors"
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-[12px] font-medium text-[#242821]">
                      Password
                    </label>
                    <button
                      type="button"
                      onClick={() =>
                        setInfoMsg(
                          'Password recovery email is disabled in local development. Seeded demo accounts use password: CodeSync123!'
                        )
                      }
                      className="text-[11.5px] text-[#6F7169] hover:text-[#4A7C59] cursor-pointer"
                    >
                      Forgot password?
                    </button>
                  </div>
                  <div className="relative">
                    <Lock
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087]"
                    />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      className="w-full pl-10 pr-10 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] text-[#242821] focus:outline-none focus:border-[#4A7C59] focus:bg-white transition-colors"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label="Toggle password visibility"
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8E9087] hover:text-[#242821] cursor-pointer"
                    >
                      {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </div>

                <div className="flex items-center justify-between text-[12px]">
                  <label className="inline-flex items-center gap-2 cursor-pointer select-none text-[#4E5149]">
                    <button
                      type="button"
                      role="checkbox"
                      aria-checked={keepActive}
                      onClick={() => setKeepActive((v) => !v)}
                      className={`w-4 h-4 rounded-full flex items-center justify-center border transition-colors cursor-pointer ${
                        keepActive
                          ? 'bg-[#4A7C59] border-[#4A7C59] text-white'
                          : 'bg-white border-[#D4CBB9]'
                      }`}
                    >
                      {keepActive && <Check size={10} strokeWidth={3} />}
                    </button>
                    <span>Keep workspace session active</span>
                  </label>
                  <span className="font-mono-code text-[11px] text-[#8E9087]">
                    JWT Auth
                  </span>
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-2.5 px-4 rounded-[10px] bg-[#4A7C59] hover:bg-[#3D684A] text-white font-medium text-[13.5px] flex items-center justify-center gap-2 transition-colors disabled:opacity-60 cursor-pointer"
                >
                  <span>{loading ? 'Signing In...' : 'Sign In'}</span>
                  <ArrowRight size={15} />
                </button>
              </form>

              <div className="my-5 flex items-center gap-3">
                <div className="flex-1 h-px bg-[#EDE6DA]" />
                <span className="text-[10.5px] font-medium uppercase tracking-wider text-[#8E9087]">
                  OR
                </span>
                <div className="flex-1 h-px bg-[#EDE6DA]" />
              </div>

              <button
                type="button"
                disabled
                title="Google OAuth is not configured in local environment"
                className="w-full py-2.5 px-4 rounded-[10px] bg-white border border-[#E6DED1] text-[#6F7169] text-[13px] font-medium flex items-center justify-center gap-2.5 opacity-70 cursor-not-allowed"
              >
                <span className="font-bold text-[#4285F4]">G</span>
                <span>Continue with Google (OAuth Unconfigured)</span>
              </button>

              <p className="mt-5 text-center text-[12.5px] text-[#6F7169]">
                Don&apos;t have an organization workspace?{' '}
                <Link
                  to="/register"
                  className="font-semibold text-[#4A7C59] hover:underline"
                >
                  Create account
                </Link>
              </p>
            </div>

            <p className="mt-4 text-[11px] text-[#8E9087] text-center">
              © 2026 CodeSync. Collaborative Cloud IDE &amp; Synchronized Debugging.
            </p>
          </div>
        </div>
      </div>

      {/* Bottom Status Footer */}
      <footer className="px-6 py-3 border-t border-[#EDE6DA] bg-[#F5F1EA]/70 flex flex-wrap items-center justify-between gap-3 text-[11.5px] text-[#6F7169] font-mono-code">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#4A7C59]" />
            Environment: Local Workspace
          </span>
          <span>•</span>
          <span>Protocol: WebSockets (Yjs CRDT)</span>
        </div>
        <div className="flex items-center gap-4 font-sans">
          <span>Privacy Policy</span>
          <span>/</span>
          <span>Documentation</span>
          <span>/</span>
          <span>Status</span>
        </div>
      </footer>
    </div>
  );
};
