import React from 'react';
import { Calendar, Inbox, RefreshCw, Send, ShieldCheck, Unplug } from 'lucide-react';
import type { EmailIntegrationAccount } from '../../types';
import { ButtonLoader } from '../common/LoadingStates';
import { EmailConnectionStatus } from './EmailConnectionStatus';

interface ConnectedEmailAccountProps {
  account: EmailIntegrationAccount;
  refreshing?: boolean;
  disconnecting?: boolean;
  onRefresh: (account: EmailIntegrationAccount) => void;
  onDisconnectClick: (account: EmailIntegrationAccount) => void;
  onOpenInbox: (account: EmailIntegrationAccount) => void;
  onCompose: (account: EmailIntegrationAccount) => void;
}

function formatStamp(iso?: string | null): string {
  if (!iso) return 'Not yet synced';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const ConnectedEmailAccount: React.FC<ConnectedEmailAccountProps> = ({
  account,
  refreshing = false,
  disconnecting = false,
  onRefresh,
  onDisconnectClick,
  onOpenInbox,
  onCompose,
}) => {
  const providerLabel = account.provider === 'gmail' ? 'Google Gmail' : 'Microsoft Outlook';
  const effectiveStatus = disconnecting ? 'disconnecting' : account.connection_status;
  const scopeLabels = account.scopes.filter(
    (s) => s.includes('gmail') || s.includes('Mail.') || s === 'User.Read' || s === 'offline_access'
  );

  return (
    <div className="rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] p-3.5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[13px] font-semibold text-[#242821] truncate">
              {account.email_address}
            </span>
            <EmailConnectionStatus status={effectiveStatus} />
          </div>
          <div className="text-[11.5px] text-[#6F7169] mt-0.5">
            {providerLabel}
            {account.display_name ? ` • ${account.display_name}` : ''}
          </div>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          <button
            type="button"
            onClick={() => onOpenInbox(account)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[8px] border border-[#E6DED1] bg-white hover:bg-[#F5F1EA] text-[11.5px] font-medium text-[#242821] cursor-pointer"
          >
            <Inbox size={12} /> Inbox
          </button>
          <button
            type="button"
            onClick={() => onCompose(account)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[8px] bg-[#4A7C59] hover:bg-[#3B6648] text-[11.5px] font-medium text-white cursor-pointer"
          >
            <Send size={12} /> Compose
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-2 border-t border-[#E6DED1]/80 text-[11px] text-[#5C5E56]">
        <div className="inline-flex items-center gap-1.5">
          <Calendar size={12} className="text-[#6F7169] shrink-0" />
          <span>Connected: {formatStamp(account.connected_at || account.created_at)}</span>
        </div>
        <div className="inline-flex items-center gap-1.5">
          <ShieldCheck size={12} className="text-[#4A7C59] shrink-0" />
          <span className="truncate" title={account.scopes.join(', ')}>
            Permissions:{' '}
            {scopeLabels.length > 0
              ? `${scopeLabels.length} mail scopes`
              : 'Send & Read granted'}
          </span>
        </div>
        <div className="inline-flex items-center gap-1.5">
          <RefreshCw size={12} className="text-[#6F7169] shrink-0" />
          <span>Last sync: {formatStamp(account.last_synced_at)}</span>
        </div>
      </div>

      {account.last_error && (
        <div className="rounded-[8px] bg-[#FDECEB] border border-[#F5C6C3] px-2.5 py-1.5 text-[11.5px] text-[#9E3530]">
          {account.last_error}
        </div>
      )}

      <div className="flex items-center justify-end gap-2 pt-1">
        <button
          type="button"
          disabled={refreshing || disconnecting}
          onClick={() => onRefresh(account)}
          className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#4A7C59] hover:underline disabled:opacity-50 cursor-pointer"
        >
          <ButtonLoader
            loading={refreshing}
            loadingText="Refreshing..."
            icon={<RefreshCw size={11} />}
            spinnerSize={11}
          >
            Refresh Token
          </ButtonLoader>
        </button>
        <button
          type="button"
          disabled={disconnecting}
          onClick={() => onDisconnectClick(account)}
          className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#C84C45] hover:underline disabled:opacity-50 cursor-pointer"
        >
          <Unplug size={11} /> Disconnect
        </button>
      </div>
    </div>
  );
};
