import React from 'react';
import type { EmailIntegrationAccount, EmailProviderAvailability } from '../../types';
import { ProviderIntegrationCard } from './ProviderIntegrationCard';

interface OutlookIntegrationCardProps {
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

const OutlookLogoSvg: React.FC = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
    <rect x="3" y="4" width="11" height="16" rx="2" fill="#0A59A3" />
    <path
      fill="#FFFFFF"
      d="M8.5 8.5c-1.7 0-3 1.5-3 3.5s1.3 3.5 3 3.5 3-1.5 3-3.5-1.3-3.5-3-3.5zm0 5.4c-.9 0-1.5-.8-1.5-1.9s.6-1.9 1.5-1.9 1.5.8 1.5 1.9-.6 1.9-1.5 1.9z"
    />
    <path
      fill="#28A8EA"
      d="M14 7.5h6.2c.45 0 .8.35.8.8v7.4c0 .45-.35.8-.8.8H14v-9z"
    />
    <path
      fill="#1464B8"
      d="M14 8.8l3.6 2.6 3.4-2.4V15.7c0 .45-.35.8-.8.8H14V8.8z"
      opacity="0.85"
    />
  </svg>
);

export const OutlookIntegrationCard: React.FC<OutlookIntegrationCardProps> = (props) => (
  <ProviderIntegrationCard
    {...props}
    title="Outlook"
    description="Connect your Microsoft account to send and receive emails through CodeSync."
    connectLabel="Connect Outlook"
    logo={<OutlookLogoSvg />}
  />
);
