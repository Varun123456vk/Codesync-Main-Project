import React, { useCallback, useEffect, useState } from 'react';
import { ChevronRight, Inbox, Mail, Paperclip, RefreshCw } from 'lucide-react';
import { emailIntegrationsApi } from '../../services/api';
import type {
  EmailIntegrationAccount,
  EmailMessageDetail,
  EmailMessageSummary,
} from '../../types';
import { ButtonLoader, ErrorState, InlineLoader } from '../common/LoadingStates';
import { SearchInput, SecondaryButton } from '../common/TerraUI';
import { EmailMessageView } from './EmailMessageView';

interface InboxViewProps {
  accounts: EmailIntegrationAccount[];
  selectedAccountId?: string;
  onSelectAccount?: (id: string) => void;
}

export const InboxView: React.FC<InboxViewProps> = ({
  accounts,
  selectedAccountId: propAccountId,
  onSelectAccount,
}) => {
  const activeAccounts = accounts.filter((a) => a.connection_status !== 'disconnected');
  const [accountId, setAccountId] = useState(propAccountId || activeAccounts[0]?.id || '');
  const [searchQuery, setSearchQuery] = useState('');
  const [appliedQuery, setAppliedQuery] = useState('');
  const [messages, setMessages] = useState<EmailMessageSummary[]>([]);
  const [nextPageToken, setNextPageToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<EmailMessageDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    if (propAccountId && activeAccounts.some((a) => a.id === propAccountId)) {
      setAccountId(propAccountId);
    } else if (!activeAccounts.some((a) => a.id === accountId) && activeAccounts[0]) {
      setAccountId(activeAccounts[0].id);
    }
  }, [propAccountId, activeAccounts, accountId]);

  const loadInbox = useCallback(
    async (opts?: { pageToken?: string | null; queryText?: string }) => {
      if (!accountId) return;
      setLoading(true);
      setError(null);
      try {
        const res = await emailIntegrationsApi.listMessages(accountId, {
          limit: 15,
          page_token: opts?.pageToken || undefined,
          q: opts?.queryText !== undefined ? opts.queryText || undefined : appliedQuery || undefined,
        });
        setMessages(res.messages);
        setNextPageToken(res.next_page_token || null);
      } catch (err: any) {
        setError(err?.response?.data?.detail || 'Failed to load inbox messages.');
      } finally {
        setLoading(false);
      }
    },
    [accountId, appliedQuery]
  );

  useEffect(() => {
    setSelectedMessageId(null);
    setSelectedDetail(null);
    if (accountId) {
      void loadInbox({ pageToken: null });
    }
  }, [accountId, loadInbox]);

  const handleOpenMessage = async (msg: EmailMessageSummary) => {
    if (!accountId) return;
    setSelectedMessageId(msg.id);
    setDetailLoading(true);
    setError(null);
    try {
      const detail = await emailIntegrationsApi.getMessage(accountId, msg.id);
      setSelectedDetail(detail);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load message details.');
    } finally {
      setDetailLoading(false);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    setAppliedQuery(q);
    void loadInbox({ pageToken: null, queryText: q });
  };

  if (activeAccounts.length === 0) {
    return (
      <div className="rounded-[14px] bg-[#FAF6F0] border border-[#E6DED1] p-6 text-center text-[13px] text-[#6F7169]">
        Connect a Gmail or Outlook account above to browse read-only inbox messages inside CodeSync.
      </div>
    );
  }

  return (
    <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#EDE6DA]">
        <div className="flex items-center gap-2">
          <Inbox size={17} className="text-[#4A7C59]" />
          <h3 className="font-serif-editorial text-[20px] font-semibold text-[#242821]">
            Inbox Reader (Read-Only)
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={accountId}
            onChange={(e) => {
              setAccountId(e.target.value);
              onSelectAccount?.(e.target.value);
            }}
            className="px-3 py-1.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12.5px]"
          >
            {activeAccounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.email_address} ({a.provider === 'gmail' ? 'Gmail' : 'Outlook'})
              </option>
            ))}
          </select>

          <SecondaryButton
            type="button"
            disabled={loading}
            onClick={() => void loadInbox({ pageToken: null })}
            className="!py-1.5 !px-3 !text-[12px]"
          >
            <ButtonLoader
              loading={loading}
              loadingText="Syncing..."
              icon={<RefreshCw size={12} />}
              spinnerSize={12}
            >
              Refresh Inbox
            </ButtonLoader>
          </SecondaryButton>
        </div>
      </div>

      <form onSubmit={handleSearchSubmit} className="flex items-center gap-2">
        <SearchInput
          value={searchQuery}
          onChange={setSearchQuery}
          placeholder="Search inbox subject or sender..."
          className="flex-1"
        />
        <SecondaryButton type="submit" className="!py-2 !px-3.5 !text-[12px]">
          Search
        </SecondaryButton>
      </form>

      {error && (
        <ErrorState
          message={error}
          onRetry={() => void loadInbox({ pageToken: null })}
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-4 items-start">
        <div className="rounded-[12px] border border-[#E6DED1] bg-[#FAF6F0]/60 overflow-hidden">
          {loading && messages.length === 0 ? (
            <div className="py-10 text-center">
              <InlineLoader text="Fetching inbox messages..." />
            </div>
          ) : messages.length === 0 ? (
            <div className="py-10 px-4 text-center text-[12.5px] text-[#6F7169] space-y-1.5">
              <Mail size={20} className="mx-auto text-[#8E9087]" />
              <p>No messages returned for this inbox query.</p>
            </div>
          ) : (
            <div className="divide-y divide-[#EDE6DA] max-h-[460px] overflow-y-auto">
              {messages.map((msg) => {
                const active = selectedMessageId === msg.id;
                return (
                  <button
                    key={msg.id}
                    type="button"
                    onClick={() => void handleOpenMessage(msg)}
                    className={`w-full text-left p-3 transition-colors cursor-pointer ${
                      active ? 'bg-[#E8F3EB]/75' : 'bg-white hover:bg-[#FAF6F0]'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-1.5 min-w-0">
                        {!msg.is_read && (
                          <span className="w-2 h-2 rounded-full bg-[#4A7C59] shrink-0" />
                        )}
                        <span className="text-[12.5px] font-semibold text-[#242821] truncate">
                          {msg.sender_name || msg.sender_email}
                        </span>
                      </div>
                      <span className="text-[10.5px] text-[#8E9087] whitespace-nowrap">
                        {msg.received_at
                          ? new Date(msg.received_at).toLocaleDateString()
                          : ''}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-2">
                      <span className="text-[12.5px] font-medium text-[#242821] truncate">
                        {msg.subject}
                      </span>
                      {msg.has_attachments && (
                        <Paperclip size={11} className="text-[#6F7169] shrink-0" />
                      )}
                    </div>
                    {msg.snippet && (
                      <p className="mt-0.5 text-[11.5px] text-[#6F7169] line-clamp-2">
                        {msg.snippet}
                      </p>
                    )}
                  </button>
                );
              })}
            </div>
          )}

          {(nextPageToken || appliedQuery) && (
            <div className="flex items-center justify-between gap-2 px-3 py-2 bg-[#FAF6F0] border-t border-[#EDE6DA] text-[11.5px]">
              <button
                type="button"
                onClick={() => {
                  setSearchQuery('');
                  setAppliedQuery('');
                  void loadInbox({ pageToken: null, queryText: '' });
                }}
                className="text-[#6F7169] hover:text-[#242821] cursor-pointer"
              >
                First Page
              </button>
              {nextPageToken && (
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => void loadInbox({ pageToken: nextPageToken })}
                  className="inline-flex items-center gap-1 font-semibold text-[#4A7C59] hover:underline cursor-pointer"
                >
                  <span>Next Page</span>
                  <ChevronRight size={13} />
                </button>
              )}
            </div>
          )}
        </div>

        <div className="rounded-[12px] border border-[#E6DED1] bg-white p-4 min-h-[320px]">
          <EmailMessageView
            message={selectedDetail}
            loading={detailLoading}
            onBack={
              selectedDetail
                ? () => {
                    setSelectedMessageId(null);
                    setSelectedDetail(null);
                  }
                : undefined
            }
          />
        </div>
      </div>
    </div>
  );
};
