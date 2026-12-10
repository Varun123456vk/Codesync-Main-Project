import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  CheckCircle2,
  FolderGit2,
  Lock,
  RefreshCw,
  Unplug,
} from 'lucide-react';
import { githubApi } from '../../services/api';
import { supabase } from '../../lib/supabase';
import type { GitHubConnectionStatus } from '../../types';
import { GitHubIcon } from '../common/GitHubIcon';
import { GitHubConnectModal } from './GitHubConnectModal';
import { PrimaryButton, SecondaryButton, StatusBadge } from '../common/TerraUI';
import { ErrorState, InlineLoader } from '../common/LoadingStates';

export const GitHubIntegrationSettings: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const [statusData, setStatusData] = useState<GitHubConnectionStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await githubApi.status();
      setStatusData(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load GitHub connection status.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    const oauthResult = searchParams.get('github_oauth');
    const oauthErr = searchParams.get('github_error');
    if (oauthResult === 'connected') {
      setFeedback('GitHub account connected and repositories synchronized.');
      const next = new URLSearchParams(searchParams);
      next.delete('github_oauth');
      setSearchParams(next, { replace: true });
      void loadStatus();
    } else if (oauthErr) {
      setError(`GitHub authorization failed: ${oauthErr}`);
      const next = new URLSearchParams(searchParams);
      next.delete('github_error');
      setSearchParams(next, { replace: true });
    }
  }, [searchParams, setSearchParams, loadStatus]);

  const handleConnectConfirm = async (includePrivate: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const redirectTo = `${window.location.origin}/settings?tab=integrations`;
      const auth = await githubApi.oauthAuthorize(includePrivate, redirectTo);
      if (auth.configured && auth.authorize_url) {
        window.location.assign(auth.authorize_url);
        return;
      }
      // Fallback to Supabase GitHub OAuth when backend GITHUB_CLIENT_ID is unset
      if (supabase) {
        const scopes = includePrivate ? 'repo read:user user:email' : 'read:user user:email';
        const { error: supErr } = await supabase.auth.signInWithOAuth({
          provider: 'github',
          options: {
            scopes,
            redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent('/settings?tab=integrations')}`,
          },
        });
        if (supErr) throw supErr;
        return;
      }
      setError('GitHub OAuth is not configured on the server.');
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to start GitHub connection.');
    } finally {
      setBusy(false);
      setModalOpen(false);
    }
  };

  const handleDisconnect = async () => {
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const next = await githubApi.disconnect();
      setStatusData(next);
      setFeedback('GitHub account disconnected. Existing CodeSync projects remain intact.');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to disconnect GitHub account.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="bg-white rounded-[16px] border border-[#E6DED1] p-6 shadow-(--shadow-card) space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#EDE6DA]">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-[12px] bg-[#242821] text-white flex items-center justify-center shrink-0">
            <GitHubIcon size={20} />
          </div>
          <div>
            <h2 className="text-[16px] font-semibold text-[#242821]">
              GitHub Account &amp; Repository Sync
            </h2>
            <p className="text-[12.5px] text-[#6F7169]">
              Authorize GitHub via OAuth to commit, push, pull, and manage branches directly from CodeSync IDE.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <SecondaryButton type="button" onClick={() => void loadStatus()} disabled={loading || busy}>
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            <span>Refresh</span>
          </SecondaryButton>
          {statusData?.connected ? (
            <SecondaryButton
              type="button"
              onClick={() => void handleDisconnect()}
              disabled={busy}
              className="text-[#C84C45]! border-[#F4C7C3]! hover:bg-[#FDECEB]!"
            >
              <Unplug size={13} />
              <span>Disconnect GitHub</span>
            </SecondaryButton>
          ) : (
            <PrimaryButton type="button" onClick={() => setModalOpen(true)} disabled={busy}>
              <GitHubIcon size={14} />
              <span>Connect GitHub</span>
            </PrimaryButton>
          )}
        </div>
      </div>

      {feedback && (
        <div className="px-4 py-2.5 rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] text-[#2F6340] text-[13px] flex items-center gap-2">
          <CheckCircle2 size={15} />
          <span>{feedback}</span>
        </div>
      )}

      {error && <ErrorState message={error} />}

      {loading ? (
        <InlineLoader text="Checking GitHub connection..." />
      ) : statusData?.connected ? (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1]">
          <div className="flex items-center gap-3 min-w-0">
            {statusData.github_avatar_url ? (
              <img
                src={statusData.github_avatar_url}
                alt={statusData.github_login || 'GitHub'}
                className="w-11 h-11 rounded-full border border-[#E6DED1] shrink-0"
              />
            ) : (
              <div className="w-11 h-11 rounded-full bg-[#242821] text-white flex items-center justify-center">
                <GitHubIcon size={18} />
              </div>
            )}
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-semibold text-[14px] text-[#242821] truncate">
                  {statusData.github_name || statusData.github_login}
                </span>
                <span className="font-mono-code text-[12px] text-[#6F7169]">
                  @{statusData.github_login}
                </span>
                <StatusBadge tone="green">Connected</StatusBadge>
              </div>
              <div className="mt-1 flex items-center gap-3 text-[12px] text-[#6F7169] flex-wrap">
                <span className="inline-flex items-center gap-1">
                  <FolderGit2 size={12} className="text-[#4A7C59]" />
                  {statusData.repository_count} repositories synced
                </span>
                {statusData.private_repo_access && (
                  <span className="inline-flex items-center gap-1 text-[#8D6826]">
                    <Lock size={12} /> Private repo access enabled
                  </span>
                )}
              </div>
            </div>
          </div>

          <PrimaryButton type="button" onClick={() => setModalOpen(true)} disabled={busy}>
            <span>Update Permissions</span>
          </PrimaryButton>
        </div>
      ) : (
        <div className="p-4 rounded-[12px] bg-[#FAF6F0] border border-dashed border-[#D6CEC0] text-[13px] text-[#6F7169]">
          No GitHub account connected. Click <strong>Connect GitHub</strong> to authorize access using OAuth (credentials stay encrypted on the backend and are never exposed to the browser).
        </div>
      )}

      <GitHubConnectModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onConfirm={handleConnectConfirm}
        busy={busy}
      />
    </section>
  );
};
