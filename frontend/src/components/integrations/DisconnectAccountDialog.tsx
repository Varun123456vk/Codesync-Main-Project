import React from 'react';
import { AlertTriangle } from 'lucide-react';
import type { EmailIntegrationAccount } from '../../types';
import { Modal, PrimaryButton, SecondaryButton } from '../common/TerraUI';

interface DisconnectAccountDialogProps {
  account: EmailIntegrationAccount | null;
  busy: boolean;
  onCancel: () => void;
  onConfirm: (account: EmailIntegrationAccount) => Promise<void> | void;
}

export const DisconnectAccountDialog: React.FC<DisconnectAccountDialogProps> = ({
  account,
  busy,
  onCancel,
  onConfirm,
}) => {
  if (!account) return null;
  const providerLabel = account.provider === 'gmail' ? 'Gmail' : 'Outlook';

  return (
    <Modal
      open={Boolean(account)}
      onClose={() => {
        if (!busy) onCancel();
      }}
      title={`Disconnect ${providerLabel} Account`}
      subtitle="Revoke OAuth tokens and stop CodeSync access to this mailbox"
      maxWidthClass="max-w-[460px]"
    >
      <div className="space-y-4">
        <div className="flex items-start gap-3 rounded-[12px] bg-[#FCF4E1] border border-[#EAD7A7] p-3.5 text-[12.5px] text-[#6B4E1B]">
          <AlertTriangle size={18} className="shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold text-[#242821]">
              Are you sure you want to disconnect{' '}
              <span className="font-mono-code">{account.email_address}</span>?
            </p>
            <p className="mt-1 leading-relaxed">
              CodeSync will revoke stored {providerLabel} OAuth tokens and remove send/inbox access
              until you authorize again.
            </p>
          </div>
        </div>

        <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-[#EDE6DA]">
          <SecondaryButton type="button" disabled={busy} onClick={onCancel}>
            Cancel
          </SecondaryButton>
          <PrimaryButton
            type="button"
            loading={busy}
            loadingText="Disconnecting..."
            onClick={() => void onConfirm(account)}
            className="!bg-[#C84C45] hover:!bg-[#AE3E38]"
          >
            Disconnect Account
          </PrimaryButton>
        </div>
      </div>
    </Modal>
  );
};
