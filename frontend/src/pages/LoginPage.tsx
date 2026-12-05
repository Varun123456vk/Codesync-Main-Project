import React, { useState } from 'react';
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
  Check,
  Code2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  RefreshCw,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { authService } from '../services/authService';
import { isSupabaseConfigured } from '../lib/supabase';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';
import {
  CODESYNC_LOADING_MESSAGES,
  CodeSyncLoader,
} from '../components/common/CodeSyncLoader';
import { GitHubIcon } from '../components/common/GitHubIcon';
import { GitHubConnectModal } from '../components/github/GitHubConnectModal';
import { ButtonLoader } from '../components/common/LoadingStates';
import { Modal, PrimaryButton, SecondaryButton } from '../components/common/TerraUI';

export const LoginPage: React.FC<{ openForgotByDefault?: boolean }> = ({
  openForgotByDefault = false,
}) => {
  const { signIn, signInWithGoogle, signInWithGitHub, authError } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [keepActive, setKeepActive] = useState(true);
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [githubLoading, setGithubLoading] = useState(false);
  const [githubModalOpen, setGithubModalOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  // Forgot Password modal state
  const [forgotOpen, setForgotOpen] = useState(openForgotByDefault);
  const [resetEmail, setResetEmail] = useState('');
  const [resetBusy, setResetBusy] = useState(false);
  const [resetFeedback, setResetFeedback] = useState<{
    type: 'success' | 'error';
    text: string;
  } | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    if (!email.trim() || !password) {
      setError('Please enter your email address and password.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Please enter a valid email address.');
      return;
    }
    setLoading(true);
    try {
      await signIn(email.trim(), password);
      navigate(consumePostAuthRedirect(location.search), { replace: true });
    } catch (err: any) {
      const msg = err?.message || '';
      if (msg.toLowerCase().includes('email not confirmed')) {
        setError(
          'Your email address is not confirmed yet. Please open the confirmation link sent to your inbox.'
        );
      } else if (msg.toLowerCase().includes('invalid login credentials')) {
        setError('Invalid email or password. Please verify your credentials.');
      } else {
        setError(msg || 'Unable to sign in. Please try again.');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleLogin = async () => {
    setError(null);
    setInfoMsg(null);
    if (!isSupabaseConfigured) {
      setError(
        'Google OAuth is unavailable until VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY are configured.'
      );
      return;
    }
    setGoogleLoading(true);
    persistRedirectForOAuth(location.search);
    try {
      await signInWithGoogle();
    } catch (err: any) {
      setError(
        err?.message ||
          'Google OAuth sign-in is not enabled in this Supabase project.'
      );
      setGoogleLoading(false);
    }
  };

  const handleOpenGitHubModal = () => {
    setError(null);
    setInfoMsg(null);
    if (!isSupabaseConfigured) {
      setError(
        'GitHub OAuth is unavailable until VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY are configured.'
      );
      return;
    }
    setGithubModalOpen(true);
  };

  const handleGitHubLogin = async (includePrivateRepos: boolean) => {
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

  const handleSendReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetFeedback(null);
    const target = resetEmail.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(target)) {
      setResetFeedback({
        type: 'error',
        text: 'Please enter a valid registered email address.',
      });
      return;
    }
    setResetBusy(true);
    try {
      await authService.resetPassword(target);
      setResetFeedback({
        type: 'success',
        text: `Password recovery link sent to ${target}. Open the email link to set a new password.`,
      });
    } catch (err: any) {
      setResetFeedback({
        type: 'error',
        text: err?.message || 'Unable to send password recovery email.',
      });
    } finally {
      setResetBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-between bg-[#FAF6F0] text-[#242821]">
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

      <div className="flex-1 flex items-center justify-center px-4 sm:px-8 py-6">
        <div className="w-full max-w-[1160px] grid grid-cols-1 lg:grid-cols-[1.08fr_0.92fr] gap-10 lg:gap-14 items-center">
          {/* Left Branding Section */}
          <div className="flex flex-col justify-between space-y-7">
            <div className="flex items-center justify-between gap-4 flex-wrap">
              <Link to="/" aria-label="CodeSync Home" className="rounded-lg">
                <CodeSyncLogo size={36} subtitle="MESH PROTOCOL" />
              </Link>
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
                <Link to="/" aria-label="CodeSync Home" className="inline-block rounded-lg">
                  <CodeSyncLogo size={36} showWordmark={false} />
                </Link>
              </div>
              <h2 className="font-serif-editorial text-[28px] font-semibold text-[#242821] leading-tight">
                Welcome back
              </h2>
              <p className="mt-1 text-[13px] text-[#6F7169]">
                Sign in to continue to your collaborative workspace.
              </p>

              {!isSupabaseConfigured && (
                <div className="mt-4 p-3 rounded-[10px] bg-[#FCF4E1] border border-[#EAD7A7] text-[12px] text-[#8E6826]">
                  Supabase environment variables are not set yet. Configure{' '}
                  <code className="font-mono-code">VITE_SUPABASE_URL</code> and{' '}
                  <code className="font-mono-code">VITE_SUPABASE_PUBLISHABLE_KEY</code>{' '}
                  in <code className="font-mono-code">frontend/.env</code>.
                </div>
              )}

              {(error || authError) && (
                <div className="mt-4 p-3 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#B33A34]">
                  {error || authError}
                </div>
              )}

              {infoMsg && (
                <div className="mt-4 p-3 rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] text-[12.5px] text-[#2F6340]">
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
                      type="email"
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
                      onClick={() => {
                        setResetEmail(email);
                        setResetFeedback(null);
                        setForgotOpen(true);
                      }}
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
                    Supabase Auth
                  </span>
                </div>

                <button
                  type="submit"
                  disabled={loading || googleLoading || githubLoading}
                  aria-busy={loading || undefined}
                  className="w-full py-2.5 px-4 rounded-[10px] bg-[#4A7C59] hover:bg-[#3D684A] text-white font-medium text-[13.5px] flex items-center justify-center gap-2 terra-pressable disabled:opacity-60 disabled:cursor-not-allowed cursor-pointer"
                >
                  <ButtonLoader loading={loading} loadingText="Signing in...">
                    <span>Sign In</span>
                    <ArrowRight size={15} />
                  </ButtonLoader>
                </button>
              </form>

              <div className="my-5 flex items-center gap-3">
                <div className="flex-1 h-px bg-[#EDE6DA]" />
                <span className="text-[10.5px] font-medium uppercase tracking-wider text-[#8E9087]">
                  OR
                </span>
                <div className="flex-1 h-px bg-[#EDE6DA]" />
              </div>

              <div className="space-y-2.5">
                <button
                  type="button"
                  onClick={handleOpenGitHubModal}
                  disabled={loading || githubLoading || googleLoading}
                  aria-busy={githubLoading || undefined}
                  className="w-full py-2.5 px-4 rounded-[10px] bg-white border border-[#E6DED1] hover:bg-[#FAF6F0] text-[#242821] text-[13px] font-medium flex items-center justify-center gap-2.5 terra-pressable disabled:opacity-60 disabled:cursor-not-allowed cursor-pointer"
                >
                  <ButtonLoader
                    loading={githubLoading}
                    loadingText="Redirecting to GitHub..."
                    icon={<GitHubIcon size={16} />}
                  >
                    <span>Continue with GitHub</span>
                  </ButtonLoader>
                </button>

                <button
                  type="button"
                  onClick={handleGoogleLogin}
                  disabled={loading || googleLoading || githubLoading}
                  aria-busy={googleLoading || undefined}
                  className="w-full py-2.5 px-4 rounded-[10px] bg-white border border-[#E6DED1] hover:bg-[#FAF6F0] text-[#242821] text-[13px] font-medium flex items-center justify-center gap-2.5 terra-pressable disabled:opacity-60 disabled:cursor-not-allowed cursor-pointer"
                >
                  <ButtonLoader
                    loading={googleLoading}
                    loadingText="Redirecting to Google..."
                    icon={<span className="font-bold text-[#4285F4]">G</span>}
                  >
                    <span>Continue with Google</span>
                  </ButtonLoader>
                </button>
              </div>

              <p className="mt-5 text-center text-[12.5px] text-[#6F7169]">
                Don&apos;t have an organization workspace?{' '}
                <Link
                  to={buildAuthRouteWithRedirect('/register', location.search)}
                  className="font-semibold text-[#4A7C59] hover:underline terra-pressable inline-block"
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
            Auth: Supabase JWKS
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

      {/* Forgot Password Modal */}
      <Modal
        open={forgotOpen}
        onClose={() => setForgotOpen(false)}
        title="Reset your password"
        subtitle="Enter your registered email address to receive a Supabase password recovery link."
        maxWidthClass="max-w-[440px]"
      >
        <form onSubmit={handleSendReset} className="p-6 space-y-4">
          {resetFeedback && (
            <div
              className={`p-3 rounded-[10px] text-[12.5px] border ${
                resetFeedback.type === 'success'
                  ? 'bg-[#E5F3E9] border-[#CBEAD2] text-[#2F6340]'
                  : 'bg-[#FDECEB] border-[#F4C7C3] text-[#B33A34]'
              }`}
            >
              {resetFeedback.text}
            </div>
          )}
          <div>
            <label className="block text-[12.5px] font-medium mb-1.5">
              Registered Email Address
            </label>
            <input
              type="email"
              required
              value={resetEmail}
              onChange={(e) => setResetEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
            />
          </div>
          <div className="flex justify-end gap-2.5 pt-2">
            <SecondaryButton type="button" onClick={() => setForgotOpen(false)}>
              Close
            </SecondaryButton>
            <PrimaryButton
              type="submit"
              loading={resetBusy}
              loadingText="Sending reset link..."
            >
              Send Reset Link
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <GitHubConnectModal
        open={githubModalOpen}
        onClose={() => setGithubModalOpen(false)}
        onConfirm={handleGitHubLogin}
        busy={githubLoading}
        title="Continue with GitHub"
      />

      {(loading || googleLoading || githubLoading) && (
        <CodeSyncLoader
          overlay
          fullscreen
          message={CODESYNC_LOADING_MESSAGES.auth}
          subtitle="Signing into your CodeSync account..."
        />
      )}
    </div>
  );
};
