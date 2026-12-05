import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, CheckCircle2, Eye, EyeOff, Lock } from 'lucide-react';
import { authService } from '../services/authService';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';

export const ResetPasswordPage: React.FC = () => {
  const navigate = useNavigate();
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    setLoading(true);
    try {
      await authService.updatePassword(password);
      setDone(true);
      setTimeout(() => navigate('/login'), 1800);
    } catch (err: any) {
      setError(
        err?.message ||
          'Unable to update password. Ensure you opened this page from a valid Supabase recovery link.'
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#FAF6F0] px-4 text-[#242821]">
      <div className="w-full max-w-[430px] bg-white rounded-[18px] border border-[#E6DED1] p-8 shadow-(--shadow-card)">
        <div className="mb-5 flex items-center justify-between gap-3">
          <Link to="/" aria-label="CodeSync home">
            <CodeSyncLogo size={34} />
          </Link>
          <Link
            to="/login"
            className="inline-flex items-center gap-1 text-[12.5px] font-medium text-[#6F7169] hover:text-[#242821]"
          >
            <ArrowLeft size={13} />
            <span>Back to Login</span>
          </Link>
        </div>
        <h1 className="font-serif-editorial text-[26px] font-semibold text-[#242821]">
          Set a new password
        </h1>
        <p className="mt-1 text-[13px] text-[#6F7169]">
          Choose a strong password for your CodeSync workspace account.
        </p>

        {error && (
          <div className="mt-4 p-3 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#B33A34]">
            {error}
          </div>
        )}

        {done ? (
          <div className="mt-5 p-4 rounded-[12px] bg-[#E5F3E9] border border-[#CBEAD2] text-[#2F6340] text-[13px] flex items-start gap-2.5">
            <CheckCircle2 size={18} className="shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold">Password updated</div>
              <p className="mt-0.5 text-[12px]">
                Redirecting you back to the CodeSync sign-in page...
              </p>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label className="block text-[12px] font-medium mb-1.5">
                New Password
              </label>
              <div className="relative">
                <Lock
                  size={15}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087]"
                />
                <input
                  type={showPw ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter new password"
                  className="w-full pl-10 pr-10 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8E9087] cursor-pointer"
                >
                  {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-[12px] font-medium mb-1.5">
                Confirm New Password
              </label>
              <div className="relative">
                <Lock
                  size={15}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[#8E9087]"
                />
                <input
                  type={showPw ? 'text' : 'password'}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Confirm new password"
                  className="w-full pl-10 pr-3 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 px-4 rounded-[10px] bg-[#4A7C59] hover:bg-[#3D684A] text-white font-medium text-[13.5px] flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60"
            >
              <span>{loading ? 'Updating Password...' : 'Update Password'}</span>
              <ArrowRight size={15} />
            </button>
          </form>
        )}

        <p className="mt-5 text-center text-[12.5px] text-[#6F7169]">
          <Link to="/login" className="font-semibold text-[#4A7C59] hover:underline">
            Back to Sign In
          </Link>
        </p>
      </div>
    </div>
  );
};
