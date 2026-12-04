import React, { useEffect, useState } from 'react';
import { Check, Copy, Link2, Mail, ShieldCheck } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { projectsApi, teamApi } from '../../services/api';
import type { Invitation, MemberRole, Project } from '../../types';
import { Modal, PrimaryButton, SecondaryButton } from './TerraUI';

interface InviteCollaboratorModalProps {
  open: boolean;
  onClose: () => void;
  project?: Project | null;
  projects?: Project[];
  onSent?: (invitation: Invitation) => void;
}

const ROLE_OPTIONS: Array<{
  role: Extract<MemberRole, 'editor' | 'viewer'>;
  label: string;
  summary: string;
}> = [
  {
    role: 'editor',
    label: 'Editor',
    summary: 'Edit permitted project files, collaborate in real time, run code, and debug.',
  },
  {
    role: 'viewer',
    label: 'Viewer',
    summary: 'Read-only access to inspect permitted projects and observe sessions.',
  },
];

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const InviteCollaboratorModal: React.FC<InviteCollaboratorModalProps> = ({
  open,
  onClose,
  project = null,
  projects = [],
  onSent,
}) => {
  const { user } = useAuth();
  const [selectedProjectId, setSelectedProjectId] = useState<string>('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Extract<MemberRole, 'editor' | 'viewer'>>('editor');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdInv, setCreatedInv] = useState<Invitation | null>(null);
  const [copied, setCopied] = useState(false);

  const manageableProjects = projects.filter(
    (p) => !p.user_role || p.user_role === 'owner' || p.user_role === 'admin'
  );

  useEffect(() => {
    if (!open) return;
    setEmail('');
    setRole('editor');
    setError(null);
    setCreatedInv(null);
    setCopied(false);
    if (project?.id) {
      setSelectedProjectId(project.id);
    } else if (manageableProjects.length > 0) {
      setSelectedProjectId(manageableProjects[0].id);
    } else {
      setSelectedProjectId('');
    }
  }, [open, project?.id]);

  const activeProject =
    project ||
    (selectedProjectId
      ? manageableProjects.find((p) => p.id === selectedProjectId) || null
      : null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail) {
      setError('Email address is required.');
      return;
    }
    if (!EMAIL_RE.test(cleanEmail)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (user?.email && cleanEmail === user.email.toLowerCase()) {
      setError('You cannot invite yourself to your own workspace.');
      return;
    }

    setError(null);
    setSending(true);
    try {
      const inv = activeProject
        ? await projectsApi.invite(activeProject.id, cleanEmail, role)
        : await teamApi.createInvitation(cleanEmail, role, null);
      setCreatedInv(inv);
      onSent?.(inv);
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
          'Unable to send invitation. Please verify the email address and permissions.'
      );
    } finally {
      setSending(false);
    }
  };

  const handleRetryEmail = async () => {
    if (!createdInv?.id) return;
    setSending(true);
    setError(null);
    try {
      const updated = createdInv.project_id
        ? await projectsApi.resendInvitation(createdInv.project_id, createdInv.id)
        : await teamApi.resendInvitation(createdInv.id);
      setCreatedInv(updated);
      onSent?.(updated);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Retry failed.');
    } finally {
      setSending(false);
    }
  };

  const handleCopyLink = () => {
    if (!createdInv?.invite_url) return;
    navigator.clipboard?.writeText(createdInv.invite_url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2200);
  };

  const deliveryStatus =
    createdInv?.email_delivery_status ||
    (createdInv?.email_dispatched ? 'sent' : 'not_configured');

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Invite Collaborator"
      subtitle="Invite a developer via Supabase Auth to collaborate in your CodeSync workspace."
      maxWidthClass="max-w-[500px]"
    >
      {createdInv ? (
        <div className="p-6 space-y-4">
          <div
            className={`p-4 rounded-[12px] border space-y-1.5 ${
              deliveryStatus === 'sent' ||
              deliveryStatus === 'delivered' ||
              deliveryStatus === 'existing_user'
                ? 'bg-[#E8F3EB] border-[#CBEAD2] text-[#24422E]'
                : deliveryStatus === 'failed'
                ? 'bg-[#FDECEB] border-[#F4C7C3] text-[#8E2E29]'
                : 'bg-[#FCF4E1] border-[#EAD7A7] text-[#7D5B20]'
            }`}
          >
            <div className="flex items-center gap-2 font-semibold text-[14px]">
              <Mail size={16} />
              <span>
                {deliveryStatus === 'sent' || deliveryStatus === 'delivered'
                  ? 'Supabase Invitation Email Sent'
                  : deliveryStatus === 'existing_user'
                  ? 'Pending Invitation Created (Registered User)'
                  : deliveryStatus === 'failed'
                  ? 'Invitation Saved — Supabase Email Failed'
                  : 'Invitation Created — Configure SUPABASE_SERVICE_ROLE_KEY'}
              </span>
            </div>
            <p className="text-[12.5px] leading-relaxed">
              Pending invitation created for <strong>{createdInv.invited_email}</strong> as{' '}
              <span className="capitalize font-semibold">{createdInv.assigned_role}</span>
              {createdInv.project_name && createdInv.project_id ? (
                <>
                  {' '}
                  on <strong>{createdInv.project_name}</strong>
                </>
              ) : (
                ' for your workspace'
              )}
              . Membership is granted only after explicit acceptance.
            </p>
            {createdInv.email_delivery_error &&
              deliveryStatus !== 'sent' &&
              deliveryStatus !== 'delivered' && (
                <p className="text-[11.5px] pt-1 font-medium">
                  Detail: {createdInv.email_delivery_error}
                </p>
              )}
          </div>

          {createdInv.invite_url && (
            <div className="space-y-1.5">
              <label className="text-[12px] font-medium text-[#4E5149] inline-flex items-center gap-1.5">
                <Link2 size={13} /> Single-Use Invitation Link
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  readOnly
                  value={createdInv.invite_url}
                  className="flex-1 px-3 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] font-mono-code text-[11.5px] text-[#242821]"
                />
                <SecondaryButton type="button" onClick={handleCopyLink}>
                  {copied ? (
                    <Check size={14} className="text-[#4A7C59]" />
                  ) : (
                    <Copy size={14} />
                  )}
                  <span>{copied ? 'Copied' : 'Copy Link'}</span>
                </SecondaryButton>
              </div>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2">
            {(deliveryStatus === 'failed' || deliveryStatus === 'not_configured') && (
              <SecondaryButton
                type="button"
                onClick={handleRetryEmail}
                loading={sending}
                loadingText="Retrying..."
              >
                Retry Email
              </SecondaryButton>
            )}
            <SecondaryButton
              type="button"
              onClick={() => {
                setCreatedInv(null);
                setEmail('');
              }}
            >
              Invite Another
            </SecondaryButton>
            <PrimaryButton type="button" onClick={onClose}>
              Done
            </PrimaryButton>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="px-3.5 py-2.5 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#9E3530]">
              {error}
            </div>
          )}

          <div>
            <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
              Project Assignment (Optional)
            </label>
            {project ? (
              <div className="px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] font-semibold text-[#242821] flex items-center justify-between">
                <span>{project.name}</span>
                <span className="inline-flex items-center gap-1 text-[11px] font-normal text-[#4A7C59]">
                  <ShieldCheck size={13} /> Owner / Admin Controlled
                </span>
              </div>
            ) : (
              <select
                aria-label="Project assignment"
                value={selectedProjectId}
                onChange={(e) => setSelectedProjectId(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
              >
                <option value="">Workspace access only (No specific project)</option>
                {manageableProjects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div>
            <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
              Email Address
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="collaborator@gmail.com"
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
            />
          </div>

          <div>
            <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
              Role
            </label>
            <div className="space-y-2">
              {ROLE_OPTIONS.map((opt) => {
                const selected = role === opt.role;
                return (
                  <label
                    key={opt.role}
                    className={`flex items-start gap-3 p-3 rounded-[10px] border cursor-pointer transition-colors ${
                      selected
                        ? 'bg-[#E8F3EB]/70 border-[#4A7C59]'
                        : 'bg-[#FAF6F0] border-[#E6DED1] hover:border-[#C9BEA9]'
                    }`}
                  >
                    <input
                      type="radio"
                      name="invite-project-role"
                      checked={selected}
                      onChange={() => setRole(opt.role)}
                      className="mt-1 accent-[#4A7C59]"
                    />
                    <div className="text-[12.5px]">
                      <div className="font-semibold text-[#242821]">{opt.label}</div>
                      <div className="text-[#6F7169] text-[11.5px] leading-snug mt-0.5">
                        {opt.summary}
                      </div>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <SecondaryButton type="button" onClick={onClose} disabled={sending}>
              Cancel
            </SecondaryButton>
            <PrimaryButton
              type="submit"
              loading={sending}
              loadingText="Sending invitation..."
            >
              Send Invitation
            </PrimaryButton>
          </div>
        </form>
      )}
    </Modal>
  );
};
