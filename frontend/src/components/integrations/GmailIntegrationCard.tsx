import React from 'react';
import type { EmailIntegrationAccount, EmailProviderAvailability } from '../../types';
import { ProviderIntegrationCard } from './ProviderIntegrationCard';

interface GmailIntegrationCardProps {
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

const GmailLogoSvg: React.FC = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
    <path
      fill="#EA4335"
      d="M20 18h-2V9.25L12 13.75 6 9.25V18H4V6h1.2l6.8 5.1L18.8 6H20v12z"
    />
    <path fill="#4285F4" d="M4 6h2v12H4z" opacity="0.25" />
    <path fill="#34A853" d="M18 6h2v12h-2z" opacity="0.25" />
  </svg>
);

export const GmailIntegrationCard: React.FC<GmailIntegrationCardProps> = (props) => (
  <ProviderIntegrationCard
    {...props}
    title="Gmail"
    description="Connect your Google account to send and receive emails through CodeSync."
    connectLabel="Connect Gmail"
    logo={<GmailLogoSvg />}
  />
);
