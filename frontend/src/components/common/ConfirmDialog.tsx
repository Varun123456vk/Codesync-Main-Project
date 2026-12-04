import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { Modal, SecondaryButton } from './TerraUI';
import { ButtonLoader } from './LoadingStates';

interface ConfirmDialogProps {
  open: boolean;
  onClose: () => void;
  onConfirm: () => Promise<void> | void;
  title: string;
  description: string;
  confirmLabel?: string;
  danger?: boolean;
  busy?: boolean;
}

export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  open,
  onClose,
  onConfirm,
  title,
  description,
  confirmLabel = 'Confirm',
  danger = true,
  busy = false,
}) => {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      subtitle="Please review carefully before confirming this action."
      maxWidthClass="max-w-[440px]"
    >
      <div className="p-6 space-y-5">
        <div
          className={`flex items-start gap-3 p-3.5 rounded-[12px] border text-[13px] leading-relaxed ${
            danger
              ? 'bg-[#FDECEB] border-[#F4C7C3] text-[#8A2F2A]'
              : 'bg-[#FCF4E1] border-[#EAD7A7] text-[#7D5B20]'
          }`}
        >
          <AlertTriangle size={17} className="shrink-0 mt-0.5" />
          <span>{description}</span>
        </div>

        <div className="flex items-center justify-end gap-2.5">
          <SecondaryButton type="button" onClick={onClose} disabled={busy}>
            Cancel
          </SecondaryButton>
          <button
            type="button"
            disabled={busy}
            aria-busy={busy || undefined}
            onClick={() => void onConfirm()}
            className={`px-4 py-2 rounded-[10px] text-[13px] font-semibold text-white disabled:opacity-55 cursor-pointer transition-colors terra-pressable ${
              danger
                ? 'bg-[#C84C45] hover:bg-[#B23D36]'
                : 'bg-[#4A7C59] hover:bg-[#3B6648]'
            }`}
          >
            <ButtonLoader loading={busy} loadingText="Applying...">
              {confirmLabel}
            </ButtonLoader>
          </button>
        </div>
      </div>
    </Modal>
  );
};
