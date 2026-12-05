import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Inbox, Mail, Send, ShieldCheck } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { emailIntegrationsApi } from '../../services/api';
import type {
  EmailIntegrationAccount,
  EmailProviderAvailability,
  EmailProviderName,
} from '../../types';
import { ErrorState, InlineLoader } from '../common/LoadingStates';
import { DisconnectAccountDialog } from './DisconnectAccountDialog';
import { EmailComposer } from './EmailComposer';
import { GmailIntegrationCard } from './GmailIntegrationCard';
import { InboxView } from './InboxView';
import { OutlookIntegrationCard } from './OutlookIntegrationCard';
import { SmtpStatusCard } from './SmtpStatusCard';

export const EmailIntegrationSettings: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const [accounts, setAccounts] = useState<EmailIntegrationAccount[]>([]);
  const [providers, setProviders] = useState<EmailProviderAvailability[]>([]);
  const [encryptionConfigured, setEncryptionConfigured] = useState(true);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [connectingProvider, setConnectingProvider] = useState<EmailProviderName | null>(null);
  const [connectErrors, setConnectErrors] = useState<Partial<Record<EmailProviderName, string>>>({});
  const [refreshingId, setRefreshingId] = useState<string | null>(null);
  const [disconnectTarget, setDisconnectTarget] = useState<EmailIntegrationAccount | null>(null);
  const [disconnectingId, setDisconnectingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [oauthErrorBanner, setOauthErrorBanner] = useState<string | null>(null);

  const [workspaceView, setWorkspaceView] = useState<'accounts' | 'inbox' | 'compose'>('accounts');
  const [activeAccountId, setActiveAccountId] = useState<string | undefined>(undefined);
  const [showSkippedOutlook, setShowSkippedOutlook] = useState(false);

  const fetchIntegrations = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await emailIntegrationsApi.list();
      setAccounts(res.accounts);
      setProviders(res.providers);
      setEncryptionConfigured(res.encryption_configured);
      if (res.accounts.length > 0 && !activeAccountId) {
        setActiveAccountId(res.accounts[0].id);
      }
    } catch (err: any) {
      setLoadError(
        err?.response?.data?.detail || 'Unable to load connected email integrations.'
      );
    } finally {
      setLoading(false);
    }
  }, [activeAccountId]);

  useEffect(() => {
    void fetchIntegrations();
  }, []);

  // Process OAuth 2.0 callback result params cleanly on redirect back to Settings -> Integrations
  useEffect(() => {
    const status = searchParams.get('email_oauth');
    if (!status) return;
    const provider = searchParams.get('email_provider') || 'email';
    const acct = searchParams.get('email_account');
    const errText = searchParams.get('email_error');

    if (status === 'connected') {
      setFeedback(
        `Connected ${provider === 'gmail' ? 'Gmail' : 'Outlook'} account${
          acct ? ` (${acct})` : ''
        } successfully.`
      );
      setOauthErrorBanner(null);
      void fetchIntegrations();
    } else if (status === 'error') {
      setOauthErrorBanner(
        errText || `Failed to connect ${provider} account.`
      );
    }

    const next = new URLSearchParams(searchParams);
    next.delete('email_oauth');
    next.delete('email_provider');
    next.delete('email_account');
    next.delete('email_error');
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams, fetchIntegrations]);

  const handleConnect = async (provider: EmailProviderName) => {
    setConnectingProvider(provider);
    setConnectErrors((prev) => ({ ...prev, [provider]: undefined }));
    setFeedback(null);
    setOauthErrorBanner(null);
    try {
      const redirectAfter = `${window.location.origin}/settings?tab=integrations`;
      const started = await emailIntegrationsApi.startConnect(provider, redirectAfter);
      window.location.assign(started.authorization_url);
    } catch (err: any) {
      setConnectErrors((prev) => ({
        ...prev,
        [provider]:
          err?.response?.data?.detail ||
          `Unable to start ${provider === 'gmail' ? 'Gmail' : 'Outlook'} OAuth connection.`,
      }));
      setConnectingProvider(null);
    }
  };

  const handleRefresh = async (account: EmailIntegrationAccount) => {
    setRefreshingId(account.id);
    setFeedback(null);
    setOauthErrorBanner(null);
    try {
      const updated = await emailIntegrationsApi.refresh(account.id);
      setAccounts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      setFeedback(`Verified & refreshed OAuth token for ${updated.email_address}.`);
    } catch (err: any) {
      setOauthErrorBanner(
        err?.response?.data?.detail ||
          `Failed to refresh ${account.email_address}. Reconnect if authorization was revoked.`
      );
      void fetchIntegrations();
    } finally {
      setRefreshingId(null);
    }
  };

  const handleConfirmDisconnect = async (account: EmailIntegrationAccount) => {
    setDisconnectingId(account.id);
    setFeedback(null);
    setOauthErrorBanner(null);
    try {
      await emailIntegrationsApi.disconnect(account.id);
      setAccounts((prev) => prev.filter((a) => a.id !== account.id));
      setDisconnectTarget(null);
      setFeedback(`Disconnected ${account.email_address} cleanly.`);
    } catch (err: any) {
      setOauthErrorBanner(
        err?.response?.data?.detail || `Failed to disconnect ${account.email_address}.`
      );
    } finally {
      setDisconnectingId(null);
    }
  };

  const gmailAccounts = accounts.filter((a) => a.provider === 'gmail');
  const outlookAccounts = accounts.filter((a) => a.provider === 'outlook');
  const gmailAvail = providers.find((p) => p.provider === 'gmail');
  const outlookAvail = providers.find((p) => p.provider === 'outlook');
  const outlookSkippedOnly =
    Boolean(gmailAvail?.configured) &&
    encryptionConfigured &&
    outlookAvail?.configured === false &&
    outlookAccounts.length === 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="font-mono-code text-[11px] uppercase tracking-wider text-[#6F7169]">
            INTEGRATIONS / EMAIL ACCOUNTS
          </div>
          <h2 className="mt-0.5 font-serif-editorial text-[24px] font-semibold text-[#242821]">
            Email Accounts (Gmail &amp; Outlook OAuth 2.0)
          </h2>
          <p className="text-[13px] text-[#6F7169]">
            Connect your personal Gmail or Outlook accounts to send workspace invitations, compose messages, and read your inbox inside CodeSync.
          </p>
        </div>

        <div className="inline-flex rounded-[10px] border border-[#E6DED1] bg-[#F5F1EA] p-1 text-[12.5px]">
          <button
            type="button"
            onClick={() => setWorkspaceView('accounts')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[8px] font-medium cursor-pointer ${
              workspaceView === 'accounts'
                ? 'bg-white text-[#242821] shadow-xs'
                : 'text-[#6F7169] hover:text-[#242821]'
            }`}
          >
            <Mail size={13} /> Accounts ({accounts.length})
          </button>
          <button
            type="button"
            onClick={() => setWorkspaceView('inbox')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[8px] font-medium cursor-pointer ${
              workspaceView === 'inbox'
                ? 'bg-white text-[#242821] shadow-xs'
                : 'text-[#6F7169] hover:text-[#242821]'
            }`}
          >
            <Inbox size={13} /> Inbox
          </button>
          <button
            type="button"
            onClick={() => setWorkspaceView('compose')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[8px] font-medium cursor-pointer ${
              workspaceView === 'compose'
                ? 'bg-white text-[#242821] shadow-xs'
                : 'text-[#6F7169] hover:text-[#242821]'
            }`}
          >
            <Send size={13} /> Compose Email
          </button>
        </div>
      </div>

      {feedback && (
        <div className="px-4 py-2.5 rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] text-[#2F6340] text-[13px] flex items-center gap-2">
          <CheckCircle2 size={15} className="shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      {(oauthErrorBanner || loadError) && (
        <ErrorState
          message={oauthErrorBanner || loadError || ''}
          onRetry={loadError ? () => void fetchIntegrations() : undefined}
        />
      )}

      {loading && accounts.length === 0 ? (
        <div className="py-6">
          <InlineLoader text="Loading email account integrations..." />
        </div>
      ) : (
        <>
          <SmtpStatusCard />

          <div
            className={`grid grid-cols-1 ${
              !outlookSkippedOnly || showSkippedOutlook ? 'lg:grid-cols-2' : ''
            } gap-5`}
          >
            <GmailIntegrationCard
              accounts={gmailAccounts}
              availability={gmailAvail}
              encryptionConfigured={encryptionConfigured}
              connecting={connectingProvider === 'gmail'}
              connectError={connectErrors.gmail}
              refreshingId={refreshingId}
              disconnectingId={disconnectingId}
              onConnect={() => void handleConnect('gmail')}
              onRefresh={(acc) => void handleRefresh(acc)}
              onDisconnectClick={(acc) => setDisconnectTarget(acc)}
              onOpenInbox={(acc) => {
                setActiveAccountId(acc.id);
                setWorkspaceView('inbox');
              }}
              onCompose={(acc) => {
                setActiveAccountId(acc.id);
                setWorkspaceView('compose');
              }}
            />

            {(!outlookSkippedOnly || showSkippedOutlook) && (
              <OutlookIntegrationCard
                accounts={outlookAccounts}
                availability={outlookAvail}
                encryptionConfigured={encryptionConfigured}
                connecting={connectingProvider === 'outlook'}
                connectError={connectErrors.outlook}
                refreshingId={refreshingId}
                disconnectingId={disconnectingId}
                onConnect={() => void handleConnect('outlook')}
                onRefresh={(acc) => void handleRefresh(acc)}
                onDisconnectClick={(acc) => setDisconnectTarget(acc)}
                onOpenInbox={(acc) => {
                  setActiveAccountId(acc.id);
                  setWorkspaceView('inbox');
                }}
                onCompose={(acc) => {
                  setActiveAccountId(acc.id);
                  setWorkspaceView('compose');
                }}
              />
            )}
          </div>

          {outlookSkippedOnly && (
            <div className="flex items-center justify-between gap-3 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] px-4 py-2.5 text-[12px] text-[#6F7169]">
              <span>
                Microsoft Outlook integration is skipped (optional — only Google Gmail OAuth is active).
              </span>
              <button
                type="button"
                onClick={() => setShowSkippedOutlook((v) => !v)}
                className="font-medium text-[#4A7C59] hover:underline whitespace-nowrap cursor-pointer"
              >
                {showSkippedOutlook ? 'Hide Outlook Card' : 'Configure Outlook Later'}
              </button>
            </div>
          )}

          {workspaceView === 'inbox' && (
            <InboxView
              accounts={accounts}
              selectedAccountId={activeAccountId}
              onSelectAccount={setActiveAccountId}
            />
          )}

          {workspaceView === 'compose' && (
            <EmailComposer
              accounts={accounts}
              defaultAccountId={activeAccountId}
            />
          )}

          <div className="rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] px-4 py-3 text-[12px] text-[#5C5E56] flex items-center gap-2">
            <ShieldCheck size={15} className="text-[#4A7C59] shrink-0" />
            <span>
              OAuth 2.0 tokens are encrypted symmetrically at rest on the backend and never exposed to frontend JavaScript. Supabase Authentication continues to handle registration and password resets independently.
            </span>
          </div>
        </>
      )}

      <DisconnectAccountDialog
        account={disconnectTarget}
        busy={Boolean(disconnectingId)}
        onCancel={() => setDisconnectTarget(null)}
        onConfirm={(acc) => void handleConfirmDisconnect(acc)}
      />
    </div>
  );
};
