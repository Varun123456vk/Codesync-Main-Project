import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertTriangle } from 'lucide-react';
import { authService } from '../services/authService';
import { githubApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';
import {
  CODESYNC_LOADING_MESSAGES,
  CodeSyncLoader,
} from '../components/common/CodeSyncLoader';
import {
  buildAuthRouteWithRedirect,
  consumePostAuthRedirect,
} from '../utils/authRedirect';

export const AuthCallbackPage: React.FC = () => {
  const navigate = useNavigate();
  const { refreshUser } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string>(
    CODESYNC_LOADING_MESSAGES.auth
  );

  useEffect(() => {
    const completeSession = async (session: Awaited<ReturnType<typeof authService.getCurrentSession>>) => {
      await refreshUser();
      if (session?.provider_token) {
        setStatusNote(CODESYNC_LOADING_MESSAGES.github);
        try {
          await githubApi.sync(session.provider_token);
        } catch {
          // Dashboard displays sync status or reconnect prompt if GitHub sync failed
        }
      }
      navigate(consumePostAuthRedirect(window.location.search), { replace: true });
    };

    const finalizeAuth = async () => {
      const params = new URLSearchParams(window.location.search);
      const hashParams = new URLSearchParams(
        window.location.hash.replace(/^#/, '')
      );
      const errDesc =
        params.get('error_description') || hashParams.get('error_description');
      if (errDesc) {
        setError(errDesc);
        return;
      }

      const session = await authService.getCurrentSession();
      if (session) {
        await completeSession(session);
        return;
      }

      setTimeout(async () => {
        const retrySession = await authService.getCurrentSession();
        if (retrySession) {
          await completeSession(retrySession);
        } else {
          setError('Email confirmed or callback received. Please sign in to continue.');
        }
      }, 600);
    };

    finalizeAuth();
  }, []);

  if (!error) {
    return (
      <CodeSyncLoader
        fullscreen
        message={statusNote}
        subtitle="Completing your verified Supabase authentication."
      />
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#FAF6F0] px-4 text-[#242821]">
      <div className="w-full max-w-[420px] bg-white rounded-[18px] border border-[#E6DED1] p-8 text-center shadow-(--shadow-card) space-y-4">
        <div className="flex justify-center">
          <CodeSyncLogo size={38} />
        </div>

        <div className="mx-auto w-11 h-11 rounded-full bg-[#FCF4E1] text-[#B58C49] flex items-center justify-center">
          <AlertTriangle size={20} />
        </div>
        <h1 className="font-serif-editorial text-[24px] font-semibold">
          Authentication Redirect
        </h1>
        <p className="text-[13px] text-[#6F7169]">{error}</p>
        <Link
          to={buildAuthRouteWithRedirect('/login', window.location.search)}
          className="inline-flex items-center justify-center px-5 py-2.5 rounded-[10px] bg-[#4A7C59] text-white text-[13px] font-medium hover:bg-[#3D684A]"
        >
          Return to Sign In
        </Link>
      </div>
    </div>
  );
};
