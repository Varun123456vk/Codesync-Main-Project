import React, { useState } from 'react';
import {
  Calendar,
  CheckCircle2,
  FolderGit2,
  Mail,
  ShieldCheck,
  UserCheck,
  XCircle,
} from 'lucide-react';
import type { Invitation } from '../../types';
import { Modal, PrimaryButton, SecondaryButton, StatusBadge } from './TerraUI';

interface InvitationNotificationModalProps {
  open: boolean;
  invitations: Invitation[];
  onClose: () => void;
  onAccept: (inv: Invitation) => Promise<void>;
  onReject: (inv: Invitation) => Promise<void>;
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export const InvitationNotificationModal: React.FC<
  InvitationNotificationModalProps
> = ({ open, invitations, onClose, onAccept, onReject }) => {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [actionType, setActionType] = useState<'accept' | 'reject' | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!open || invitations.length === 0) return null;

  const currentInv = invitations[0];
  const projectName = currentInv.project_name || 'CodeSync Workspace';
  const ownerDisplay = currentInv.owner_name || currentInv.invited_by_name || 'Project Owner';
  const ownerEmail = currentInv.owner_email || '';

  const handleAcceptClick = async () => {
    setBusyId(currentInv.id);
    setActionType('accept');
    setErrorMsg(null);
    try {
      await onAccept(currentInv);
    } catch (err: any) {
      setErrorMsg(
        err?.response?.data?.detail || err?.message || 'Unable to accept invitation.'
      );
    } finally {
      setBusyId(null);
      setActionType(null);
    }
  };

  const handleRejectClick = async () => {
    setBusyId(currentInv.id);
    setActionType('reject');
    setErrorMsg(null);
    try {
      await onReject(currentInv);
    } catch (err: any) {
      setErrorMsg(
        err?.response?.data?.detail || err?.message || 'Unable to reject invitation.'
      );
    } finally {
      setBusyId(null);
      setActionType(null);
    }
  };

  const isBusy = busyId === currentInv.id;

  return (
    <Modal
      open={open}
      onClose={() => {
        if (!isBusy) onClose();
      }}
      title="Project Collaboration Invitation"
      subtitle={
        invitations.length > 1
          ? `1 of ${invitations.length} pending invitations requiring your confirmation`
          : 'Explicit confirmation is required before workspace access is granted'
      }
      maxWidthClass="max-w-[540px]"
    >
      <div className="space-y-4">
        <div className="flex items-start gap-3.5 rounded-[14px] bg-[#E8F3EB]/60 border border-[#CBEAD2] p-4">
          <div className="w-10 h-10 rounded-xl bg-[#4A7C59] text-white flex items-center justify-center shrink-0">
            <Mail size={19} />
          </div>
          <div className="min-w-0">
            <h3 className="font-serif-editorial text-[19px] font-semibold text-[#242821] leading-snug">
              You have been invited to collaborate on {projectName}.
            </h3>
            <p className="text-[12.5px] text-[#4E5149] mt-1">
              Invited by <strong>{ownerDisplay}</strong>
              {ownerEmail ? ` (${ownerEmail})` : ''}
            </p>
          </div>
        </div>

        <div className="rounded-[14px] bg-[#FAF6F0] border border-[#E6DED1] p-4 space-y-3 text-[13px]">
          <div className="flex items-start justify-between gap-3">
            <span className="inline-flex items-center gap-1.5 text-[#6F7169] shrink-0">
              <FolderGit2 size={14} /> Project
            </span>
            <span className="font-semibold text-[#242821] text-right">{projectName}</span>
          </div>

          <div className="flex items-start justify-between gap-3">
            <span className="inline-flex items-center gap-1.5 text-[#6F7169] shrink-0">
              <UserCheck size={14} /> Project Owner
            </span>
            <div className="text-right">
              <div className="font-medium text-[#242821]">{ownerDisplay}</div>
              {ownerEmail && (
                <div className="font-mono-code text-[11.5px] text-[#6F7169]">
                  {ownerEmail}
                </div>
              )}
            </div>
          </div>

          <div className="pt-1 border-t border-[#EAE2D6]">
            <div className="text-[11.5px] text-[#6F7169] mb-1">Project Description</div>
            <p className="text-[12.5px] text-[#3F423B] leading-relaxed">
              {currentInv.project_description?.trim()
                ? currentInv.project_description
                : 'Collaborative CodeSync cloud workspace for real-time code editing and debugging.'}
            </p>
          </div>

          <div className="pt-2 border-t border-[#EAE2D6] grid grid-cols-2 gap-3">
            <div>
              <div className="text-[11px] text-[#6F7169] mb-1">Your Role</div>
              <StatusBadge tone="green">
                <span className="capitalize inline-flex items-center gap-1">
                  <ShieldCheck size={12} /> {currentInv.assigned_role || currentInv.role}
                </span>
              </StatusBadge>
            </div>
            <div className="text-right">
              <div className="text-[11px] text-[#6F7169] mb-1 inline-flex items-center gap-1">
                <Calendar size={11} /> Invitation Date
              </div>
              <div className="text-[12.5px] font-medium text-[#242821]">
                {formatDateTime(currentInv.created_at)}
              </div>
            </div>
          </div>
        </div>

        {errorMsg && (
          <div className="rounded-[10px] bg-[#FDECEB] border border-[#F5C6C3] px-3.5 py-2.5 text-[12.5px] text-[#9E3530]">
            {errorMsg}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2.5 pt-2 border-t border-[#EDE6DA]">
          <button
            type="button"
            disabled={isBusy}
            onClick={onClose}
            className="text-[12px] font-medium text-[#6F7169] hover:text-[#242821] cursor-pointer"
          >
            Review Later
          </button>

          <div className="flex items-center gap-2.5">
            <SecondaryButton
              type="button"
              disabled={isBusy}
              onClick={handleRejectClick}
              className="!border-[#E6B8B5] !text-[#9E3530] hover:!bg-[#FDECEB]"
            >
              <XCircle size={14} />
              <span>{isBusy && actionType === 'reject' ? 'Rejecting...' : 'Reject Invitation'}</span>
            </SecondaryButton>

            <PrimaryButton
              type="button"
              loading={isBusy && actionType === 'accept'}
              loadingText="Accepting..."
              disabled={isBusy}
              onClick={handleAcceptClick}
            >
              <CheckCircle2 size={14} />
              <span>Accept Invitation</span>
            </PrimaryButton>
          </div>
        </div>
      </div>
    </Modal>
  );
};
