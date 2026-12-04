import React from 'react';
import { AlertCircle, Link2 } from 'lucide-react';
import type { EmailIntegrationAccount, EmailProviderAvailability } from '../../types';
import { PrimaryButton } from '../common/TerraUI';
import { ConnectedEmailAccount } from './ConnectedEmailAccount';
import { EmailConnectionStatus } from './EmailConnectionStatus';

interface ProviderIntegrationCardProps {
  title: string;
  description: string;
  connectLabel: string;
  logo: React.ReactNode;
  accounts: EmailIntegrationAccount[];
  availability?: EmailProviderAvailability;
  encryptionConfigured: boolean;
  connecting: boolean;
  connectError?: string | null;
  refreshingId: string | null;
  disconnectingId: string | null;
  onConnect: () => void;
  onRefresh: (account: EmailIntegrationAccount) => void;
  onDisconnectClick: (account: EmailIntegrationAccount) => void;
  onOpenInbox: (account: EmailIntegrationAccount) => void;
  onCompose: (account: EmailIntegrationAccount) => void;
}

export const ProviderIntegrationCard: React.FC<ProviderIntegrationCardProps> = ({
  title,
  description,
  connectLabel,
  logo,
  accounts,
  availability,
  encryptionConfigured,
  connecting,
  connectError,
  refreshingId,
  disconnectingId,
  onConnect,
  onRefresh,
  onDisconnectClick,
  onOpenInbox,
  onCompose,
}) => {
  const configured = availability?.configured !== false && encryptionConfigured;
  const missingVars = [
    ...(availability?.missing_env_vars || []),
    ...(!encryptionConfigured ? ['EMAIL_TOKEN_ENCRYPTION_KEY'] : []),
  ];

  const cardStatus = connecting
    ? 'connecting'
    : accounts.length === 0
    ? connectError
      ? 'auth_failed'
      : 'not_connected'
    : accounts.some((a) => a.connection_status === 'connected')
    ? 'connected'
    : accounts[0].connection_status;

  return (
    <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) flex flex-col justify-between gap-4">
      <div className="space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="w-11 h-11 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] flex items-center justify-center shrink-0">
              {logo}
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="font-serif-editorial text-[19px] font-semibold text-[#242821] leading-tight">
                  {title}
                </h3>
                <EmailConnectionStatus status={cardStatus} />
              </div>
              <p className="text-[12.5px] text-[#6F7169] mt-1 leading-relaxed">
                {description}
              </p>
            </div>
          </div>
        </div>

        {!configured && (
          <div className="rounded-[10px] bg-[#FCF4E1] border border-[#EAD7A7] px-3 py-2.5 text-[12px] text-[#7D5B20] flex items-start gap-2">
            <AlertCircle size={15} className="shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold">Backend configuration required:</span>{' '}
              Configure{' '}
              <span className="font-mono-code text-[11px]">
                {missingVars.join(', ')}
              </span>{' '}
              in your backend <span className="font-mono-code">.env</span> before
              connecting {title}.
            </div>
          </div>
        )}

        {connectError && (
          <div className="rounded-[10px] bg-[#FDECEB] border border-[#F5C6C3] px-3 py-2 text-[12px] text-[#9E3530]">
            {connectError}
          </div>
        )}

        {accounts.length > 0 && (
          <div className="space-y-2.5">
            {accounts.map((acc) => (
              <ConnectedEmailAccount
                key={acc.id}
                account={acc}
                refreshing={refreshingId === acc.id}
                disconnecting={disconnectingId === acc.id}
                onRefresh={onRefresh}
                onDisconnectClick={onDisconnectClick}
                onOpenInbox={onOpenInbox}
                onCompose={onCompose}
              />
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between pt-3 border-t border-[#EDE6DA]">
        <span className="text-[11.5px] text-[#6F7169]">
          {accounts.length === 0
            ? 'OAuth 2.0 • Read & Send scopes'
            : `${accounts.length} ${accounts.length === 1 ? 'account' : 'accounts'} connected`}
        </span>
        <PrimaryButton
          type="button"
          loading={connecting}
          loadingText="Redirecting..."
          disabled={!configured}
          onClick={onConnect}
          className="!py-2 !px-4 !text-[12.5px]"
        >
          <Link2 size={13} />
          <span>{accounts.length > 0 ? `Add Another ${title}` : connectLabel}</span>
        </PrimaryButton>
      </div>
    </div>
  );
};
