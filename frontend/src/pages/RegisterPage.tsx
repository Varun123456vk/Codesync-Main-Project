import React, { useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  buildAuthRouteWithRedirect,
  consumePostAuthRedirect,
  persistRedirectForOAuth,
} from '../utils/authRedirect';
import {
  ArrowLeft,
  ArrowRight,
  Bug,
  CheckCircle2,
  Code2,
  Eye,
  EyeOff,
  FolderGit2,
  Lock,
  Mail,
  Network,
  User as UserIcon,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { isSupabaseConfigured } from '../lib/supabase';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';
import {
  CODESYNC_LOADING_MESSAGES,
  CodeSyncLoader,
} from '../components/common/CodeSyncLoader';
import { GitHubIcon } from '../components/common/GitHubIcon';
import { GitHubConnectModal } from '../components/github/GitHubConnectModal';
import { ButtonLoader } from '../components/common/LoadingStates';

function getPasswordStrength(pw: string): { score: number; label: string } {
  if (!pw) return { score: 0, label: 'Requirement check' };
  let score = 0;
  if (pw.length >= 6) score += 1;
  if (pw.length >= 10) score += 1;
  if (/[A-Z]/.test(pw) && /[0-9]/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw)) score += 1;
  const labels = ['Too short', 'Weak', 'Fair', 'Good', 'Strong'];
  return { score, label: labels[score] };
}

export const RegisterPage: React.FC = () => {
  const { signUp, signInWithGoogle, signInWithGitHub } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [loading, setLoading] = useState(false);
  const [githubLoading, setGithubLoading] = useState(false);
  const [githubModalOpen, setGithubModalOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmationMsg, setConfirmationMsg] = useState<string | null>(null);

  const strength = useMemo(() => getPasswordStrength(password), [password]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setConfirmationMsg(null);
    if (fullName.trim().length < 2) {
      setError('Please enter your full name.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Please enter a valid email address.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    if (!acceptedTerms) {
      setError('Please accept the Terms of Service and Privacy Policy.');
      return;
    }

    setLoading(true);
    try {
      const { needsEmailConfirmation } = await signUp(
        fullName.trim(),
        email.trim(),
        password
      );
      if (needsEmailConfirmation) {
        persistRedirectForOAuth(location.search);
        setConfirmationMsg(
          `Account created! We sent a verification link to ${email.trim()}. Please confirm your email before signing in.`
        );
      } else {
        navigate(consumePostAuthRedirect(location.search), { replace: true });
      }
    } catch (err: any) {
      setError(
        err?.message || 'Could not create account. Please verify your details.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSignUp = async () => {
    setError(null);
    if (!isSupabaseConfigured) {
      setError(
        'Google OAuth is unavailable until VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY are configured.'
      );
      return;
    }
    persistRedirectForOAuth(location.search);
    try {
      await signInWithGoogle();
    } catch (err: any) {
      setError(
        err?.message ||
          'Google OAuth sign-in is not enabled in this Supabase project.'
      );
    }
  };

  const handleOpenGitHubModal = () => {
    setError(null);
    if (!isSupabaseConfigured) {
      setError(
        'GitHub OAuth is unavailable until VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY are configured.'
      );
      return;
    }
    setGithubModalOpen(true);
  };

  const handleGitHubSignUp = async (includePrivateRepos: boolean) => {
    setGithubLoading(true);
    persistRedirectForOAuth(location.search);
    try {
      await signInWithGitHub(includePrivateRepos);
    } catch (err: any) {
      setError(
        err?.message ||
          'GitHub OAuth sign-in is not enabled in this Supabase project.'
      );
      setGithubLoading(false);
      setGithubModalOpen(false);
    }
  };

  return (
    <div className="min-h-screen w-full overflow-x-hidden flex flex-col bg-[#FAF6F0] text-[#242821]">
      <header className="w-full max-w-[1160px] mx-auto px-4 sm:px-8 pt-6 flex items-center justify-between gap-4">
        <Link
          to="/"
          aria-label="CodeSync Home"
          className="focus:outline-none focus-visible:ring-2 focus-visible:ring-[#4A7C59] rounded-lg"
        >
          <CodeSyncLogo size={34} />
        </Link>
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-[10px] bg-white hover:bg-[#F0ECE4] border border-[#E6DED1] text-[13px] font-medium text-[#242821] transition-colors shadow-2xs"
        >
          <ArrowLeft size={14} />
          <span>Back to Home</span>
        </Link>
      </header>

      <div className="flex-1 flex items-center justify-center px-4 sm:px-8 py-6 lg:py-8">
        <div className="w-full max-w-[1160px] grid grid-cols-1 lg:grid-cols-[1.08fr_0.92fr] gap-10 lg:gap-12 items-center">
          {/* Left Branding & Mesh Architecture Section */}
          <div className="space-y-6">
            <div>
              <Link to="/" aria-label="CodeSync Home" className="inline-block rounded-lg">
                <CodeSyncLogo size={36} subtitle="MESH PROTOCOL" />
              </Link>
            <p className="mt-1.5 text-[12px] text-[#6F7169] font-mono-code">
              CRDT Concurrency &amp; Synchronized Debugging
            </p>
          </div>

            <div>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[6px] bg-[#EFEAE0] border border-[#E6DED1] text-[#5C5E56] text-[10.5px] font-semibold tracking-[0.07em] uppercase">
                PEER-TO-PEER CONCURRENCY
              </span>
              <h1 className="mt-4 font-serif-editorial text-[40px] sm:text-[46px] font-semibold leading-[1.08] tracking-[-0.02em] text-[#242821]">
                Build Together.
                <br />
                Debug Together.
              </h1>
              <p className="mt-3.5 text-[14.5px] leading-relaxed text-[#6F7169] max-w-[520px]">
                Create your workspace and collaborate with developers in real time.
                Write code together, share changes instantly, and debug with
                synchronized revision awareness.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              {[
                {
                  num: '01',
                  icon: <Code2 size={15} />,
                  title: 'Real-Time Sync',
                  desc: 'Collaborate simultaneously with live CRDT document merging.',
                  foot: 'Conflict-free CRDT',
                },
                {
                  num: '02',
                  icon: <FolderGit2 size={15} />,
                  title: 'Shared Workspace',
                  desc: 'Organized multi-file explorer with shared project permissions.',
                  foot: 'Role-Based Access',
                },
                {
                  num: '03',
                  icon: <Bug size={15} />,
                  title: 'Collaborative Debug',
                  desc: 'Step-through Python execution, variables, and call stacks.',
                  foot: 'Isolated Runner',
                },
              ].map((c) => (
                <div
                  key={c.num}
                  className="bg-white rounded-[14px] border border-[#E6DED1] p-4 flex flex-col justify-between shadow-(--shadow-card)"
                >
                  <div>
                    <div className="flex items-center justify-between mb-3">
                      <span className="w-7 h-7 rounded-[7px] bg-[#E5F3E9] text-[#4A7C59] flex items-center justify-center">
                        {c.icon}
                      </span>
                      <span className="font-mono-code text-[11px] text-[#8E9087]">
                        {c.num}
                      </span>
                    </div>
                    <div className="text-[13.5px] font-semibold text-[#242821]">
                      {c.title}
                    </div>
                    <p className="mt-1 text-[11.5px] text-[#6F7169] leading-relaxed">
                      {c.desc}
                    </p>
                  </div>
                  <div className="mt-3 pt-2.5 border-t border-[#EDE6DA] text-[11px] font-medium text-[#4A7C59]">
                    • {c.foot}
                  </div>
                </div>
              ))}
            </div>

            <div className="rounded-[14px] bg-[#F5F1EA] border border-[#E6DED1] p-4">
              <div className="flex items-center justify-between text-[10.5px] font-mono-code text-[#6F7169] uppercase tracking-wider mb-3">
                <span className="inline-flex items-center gap-1.5">
                  <Network size={13} className="text-[#4A7C59]" />
                  TOPOLOGY SNAPSHOT: COLLABORATIVE MESH
                </span>
                <span>WebSocket Transport</span>
              </div>
              <div className="bg-white rounded-[10px] border border-[#EDE6DA] py-4 px-6 flex items-center justify-between gap-2">
                <div className="flex flex-col items-center gap-1.5">
                  <span className="w-7 h-7 rounded-full bg-[#CBEAD2] flex items-center justify-center">
                    <span className="w-2 h-2 rounded-full bg-[#356348]" />
                  </span>
                  <span className="font-mono-code text-[10px] text-[#5C5E56]">
                    PEER_CLIENT_A
                  </span>
                </div>
                <div className="flex-1 border-t border-dashed border-[#C9C1B2]" />
                <div className="flex flex-col items-center gap-1.5">
                  <span className="w-9 h-9 rounded-full bg-[#4A7C59] text-white flex items-center justify-center font-mono-code text-[11px] font-semibold">
                    Yjs
                  </span>
                  <span className="font-mono-code text-[10px] font-semibold text-[#242821]">
                    SYNC_GATEWAY
                  </span>
                </div>
                <div className="flex-1 border-t border-dashed border-[#C9C1B2]" />
                <div className="flex flex-col items-center gap-1.5">
                  <span className="w-7 h-7 rounded-full bg-[#F5DFB5] flex items-center justify-center">
                    <span className="w-2 h-2 rounded-full bg-[#B58C49]" />
                  </span>
                  <span className="font-mono-code text-[10px] text-[#5C5E56]">
                    PEER_CLIENT_B
                  </span>
                </div>
              </div>
            </div>

            <p className="text-[12px] text-[#6F7169]">
              Designed for developers, built for collaborative debugging.
            </p>
          </div>

          {/* Right Registration Card */}
          <div className="w-full flex flex-col items-center justify-center">
            <div className="w-full max-w-[440px] bg-white rounded-[18px] border border-[#E6DED1] px-6 py-7 sm:px-8 sm:py-8 shadow-(--shadow-card)">
              <div className="flex items-center gap-2.5 mb-4">
                <CodeSyncLogo size={30} showWordmark={false} />
                <span className="px-2.5 py-0.5 rounded-md bg-[#F5F1EA] border border-[#E6DED1] font-mono-code text-[10.5px] font-semibold tracking-wide text-[#5C5E56]">
                  CODESYNC WORKSPACE
                </span>
              </div>

              <h2 className="font-serif-editorial text-[26px] font-semibold text-[#242821] leading-tight">
                Create your account
              </h2>
              <p className="mt-1 text-[13px] text-[#6F7169]">
                Get started with collaborative coding in seconds.
              </p>

              {!isSupabaseConfigured && (
                <div className="mt-4 p-3 rounded-[10px] bg-[#FCF4E1] border border-[#EAD7A7] text-[12px] text-[#8E6826]">
                  Configure <code className="font-mono-code">VITE_SUPABASE_URL</code>{' '}
                  and <code className="font-mono-code">VITE_SUPABASE_PUBLISHABLE_KEY</code>{' '}
                  in <code className="font-mono-code">frontend/.env</code> to register.
                </div>
              )}

              {error && (
                <div className="mt-4 p-3 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#B33A34]">
                  {error}
                </div>
              )}

              {confirmationMsg && (
                <div className="mt-4 p-3.5 rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] text-[12.5px] text-[#2F6340] flex items-start gap-2">
                  <CheckCircle2 size={16} className="shrink-0 mt-0.5" />
                  <span>{confirmationMsg}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="mt-5 space-y-4">
                <div>
                  <label className="block text-[12px] font-medium text-[#242821] mb-1.5">
                    Full Name
                  </label>
                  <div className="relative">
                    <UserIcon
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087] pointer-events-none"
                    />
                    <input
                      type="text"
                      autoComplete="name"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Enter your full name"
                      className="w-full h-[42px] pl-10 pr-3.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59] focus:bg-white transition-colors"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-[12px] font-medium text-[#242821] mb-1.5">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087] pointer-events-none"
                    />
                    <input
                      type="email"
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="Enter your email address"
                      className="w-full h-[42px] pl-10 pr-3.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59] focus:bg-white transition-colors"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-[12px] font-medium text-[#242821] mb-1.5">
                    Password
                  </label>
                  <div className="relative">
                    <Lock
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087] pointer-events-none"
                    />
                    <input
                      type={showPw ? 'text' : 'password'}
                      autoComplete="new-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Create a password"
                      className="w-full h-[42px] pl-10 pr-10 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59] focus:bg-white transition-colors"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPw((v) => !v)}
                      aria-label="Toggle password visibility"
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8E9087] hover:text-[#242821] cursor-pointer"
                    >
                      {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                  <div className="mt-2">
                    <div className="flex items-center justify-between gap-2 text-[11px] text-[#6F7169] mb-1.5">
                      <span className="whitespace-nowrap">Password strength:</span>
                      <span className="font-medium text-[#4A7C59] whitespace-nowrap">
                        {strength.label}
                      </span>
                    </div>
                    <div className="grid grid-cols-4 gap-1.5">
                      {[1, 2, 3, 4].map((seg) => (
                        <div
                          key={seg}
                          className={`h-1.5 rounded-full transition-colors ${
                            strength.score >= seg
                              ? strength.score <= 1
                                ? 'bg-[#C84C45]'
                                : strength.score === 2
                                ? 'bg-[#B58C49]'
                                : 'bg-[#4A7C59]'
                              : 'bg-[#EDE6DA]'
                          }`}
                        />
                      ))}
                    </div>
                  </div>
                </div>

                <div>
                  <label className="block text-[12px] font-medium text-[#242821] mb-1.5">
                    Confirm Password
                  </label>
                  <div className="relative">
                    <Lock
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087] pointer-events-none"
                    />
                    <input
                      type={showConfirm ? 'text' : 'password'}
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Confirm your password"
                      className="w-full h-[42px] pl-10 pr-10 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59] focus:bg-white transition-colors"
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirm((v) => !v)}
                      aria-label="Toggle confirm password visibility"
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8E9087] hover:text-[#242821] cursor-pointer"
                    >
                      {showConfirm ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </div>

                <label className="flex items-start gap-2.5 text-[12px] leading-relaxed text-[#4E5149] cursor-pointer select-none pt-0.5">
                  <input
                    type="checkbox"
                    checked={acceptedTerms}
                    onChange={(e) => setAcceptedTerms(e.target.checked)}
                    className="mt-1 accent-[#4A7C59] rounded shrink-0"
                  />
                  <span>
                    I agree to the{' '}
                    <span className="font-medium text-[#242821] underline">
                      Terms of Service
                    </span>{' '}
                    and acknowledge the{' '}
                    <span className="font-medium text-[#242821] underline">
                      Privacy Policy
                    </span>
                    .
                  </span>
                </label>

                <button
                  type="submit"
                  disabled={loading || githubLoading}
                  aria-busy={loading || undefined}
                  className="w-full h-[42px] px-4 rounded-[10px] bg-[#4A7C59] hover:bg-[#3D684A] text-white font-medium text-[13.5px] flex items-center justify-center gap-2 terra-pressable disabled:opacity-60 disabled:cursor-not-allowed cursor-pointer"
                >
                  <ButtonLoader loading={loading} loadingText="Creating account...">
                    <span>Create Account</span>
                    <ArrowRight size={15} />
                  </ButtonLoader>
                </button>
              </form>

              <div className="my-4 flex items-center gap-3">
                <div className="flex-1 h-px bg-[#EDE6DA]" />
                <span className="text-[10.5px] font-medium uppercase tracking-wider text-[#8E9087]">
                  OR
                </span>
                <div className="flex-1 h-px bg-[#EDE6DA]" />
              </div>

              <div className="space-y-2.5">
                <button
                  type="button"
                  onClick={handleGoogleSignUp}
                  disabled={loading || githubLoading}
                  className="w-full h-[42px] px-4 rounded-[10px] bg-white border border-[#E6DED1] hover:bg-[#FAF6F0] text-[#242821] text-[13px] font-medium flex items-center justify-center gap-2.5 terra-pressable disabled:opacity-60 cursor-pointer"
                >
                  <span className="font-bold text-[#4285F4]">G</span>
                  <span>Continue with Google</span>
                </button>

                <button
                  type="button"
                  onClick={handleOpenGitHubModal}
                  disabled={loading || githubLoading}
                  aria-busy={githubLoading || undefined}
                  className="w-full h-[42px] px-4 rounded-[10px] bg-white border border-[#E6DED1] hover:bg-[#FAF6F0] text-[#242821] text-[13px] font-medium flex items-center justify-center gap-2.5 terra-pressable disabled:opacity-60 disabled:cursor-not-allowed cursor-pointer"
                >
                  <ButtonLoader
                    loading={githubLoading}
                    loadingText="Redirecting to GitHub..."
                    icon={<GitHubIcon size={16} />}
                  >
                    <span>Continue with GitHub</span>
                  </ButtonLoader>
                </button>
              </div>

              <p className="mt-5 text-center text-[12.5px] text-[#6F7169]">
                Already have an account?{' '}
                <Link
                  to={buildAuthRouteWithRedirect('/login', location.search)}
                  className="font-semibold text-[#4A7C59] hover:underline terra-pressable inline-block"
                >
                  Sign in
                </Link>
              </p>
            </div>

            <p className="mt-4 text-[11px] text-[#8E9087] text-center">
              © 2026 CodeSync. Collaborative Cloud IDE &amp; Synchronized Debugging.
            </p>
          </div>
        </div>
      </div>

      <GitHubConnectModal
        open={githubModalOpen}
        onClose={() => setGithubModalOpen(false)}
        onConfirm={handleGitHubSignUp}
        busy={githubLoading}
        title="Continue with GitHub"
      />

      {(loading || githubLoading) && (
        <CodeSyncLoader
          overlay
          fullscreen
          message={CODESYNC_LOADING_MESSAGES.auth}
          subtitle="Creating your CodeSync workspace account..."
        />
      )}
    </div>
  );
};
