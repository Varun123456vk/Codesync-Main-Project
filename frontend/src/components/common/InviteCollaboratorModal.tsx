import React, { useEffect, useState } from 'react';
import { Check, Copy, Link2, Mail, ShieldCheck } from 'lucide-react';
import { projectsApi } from '../../services/api';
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
  role: Exclude<MemberRole, 'owner'>;
  label: string;
  summary: string;
}> = [
  {
    role: 'admin',
    label: 'Admin',
    summary: 'Manage project members, invite collaborators, manage project settings, access files.',
  },
  {
    role: 'editor',
    label: 'Editor',
    summary: 'View & edit source code, collaborate in real time, run code, and debug.',
  },
  {
    role: 'viewer',
    label: 'Viewer',
    summary: 'Read-only access to view files, observe collaborators, and view debug status.',
  },
];

export const InviteCollaboratorModal: React.FC<InviteCollaboratorModalProps> = ({
  open,
  onClose,
  project = null,
  projects = [],
  onSent,
}) => {
  const [selectedProjectId, setSelectedProjectId] = useState<string>('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Exclude<MemberRole, 'owner'>>('editor');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdInv, setCreatedInv] = useState<Invitation | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    setEmail('');
    setRole('editor');
    setError(null);
    setCreatedInv(null);
    setCopied(false);
    if (project?.id) {
      setSelectedProjectId(project.id);
    } else if (projects.length > 0) {
      const ownFirst = projects.find(
        (p) => p.user_role === 'owner' || p.user_role === 'admin'
      );
      setSelectedProjectId((ownFirst || projects[0]).id);
    }
  }, [open, project?.id, projects]);

  const activeProject =
    project || projects.find((p) => p.id === selectedProjectId) || null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject || !email.trim()) return;
    setError(null);
    setSending(true);
    try {
      const inv = await projectsApi.invite(activeProject.id, email.trim(), role);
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
    if (!createdInv?.id || !activeProject?.id) return;
    setSending(true);
    setError(null);
    try {
      const updated = await projectsApi.resendInvitation(activeProject.id, createdInv.id);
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

  const deliveryStatus = createdInv?.email_delivery_status || (createdInv?.email_dispatched ? 'sent' : 'not_configured');

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Invite Collaborator"
      subtitle="Invite a collaborator to accept explicit project access with their own CodeSync account."
      maxWidthClass="max-w-[500px]"
    >
      {createdInv ? (
        <div className="p-6 space-y-4">
          <div
            className={`p-4 rounded-[12px] border space-y-1.5 ${
              deliveryStatus === 'sent' || deliveryStatus === 'delivered'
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
                  ? `Email Submitted (${(createdInv.email_provider || 'Email').toUpperCase()})`
                  : deliveryStatus === 'failed'
                  ? 'Invitation Saved — Email Delivery Failed'
                  : 'Invitation Created — Email Provider Not Configured'}
              </span>
            </div>
            <p className="text-[12.5px] leading-relaxed">
              Pending invitation created for <strong>{createdInv.invited_email}</strong> as{' '}
              <span className="capitalize font-semibold">{createdInv.assigned_role}</span> on{' '}
              <strong>{createdInv.project_name || activeProject?.name}</strong>.
              Access is granted only after the recipient explicitly accepts.
            </p>
            {createdInv.email_delivery_error && deliveryStatus !== 'sent' && deliveryStatus !== 'delivered' && (
              <p className="text-[11.5px] pt-1 font-medium">
                Delivery detail: {createdInv.email_delivery_error}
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
                  {copied ? <Check size={14} className="text-[#4A7C59]" /> : <Copy size={14} />}
                  <span>{copied ? 'Copied' : 'Copy Link'}</span>
                </SecondaryButton>
              </div>
              <p className="text-[11px] text-[#6F7169]">
                {deliveryStatus === 'sent' || deliveryStatus === 'delivered'
                  ? 'The invitation email has been accepted by the mail provider. You can also share this single-use link directly.'
                  : 'Use the copyable single-use invitation link above, or retry email delivery once backend mail credentials are configured.'}
              </p>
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
              Project Access
            </label>
            {project || projects.length <= 1 ? (
              <div className="px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] font-semibold text-[#242821] flex items-center justify-between">
                <span>{activeProject?.name || 'Selected Project'}</span>
                <span className="inline-flex items-center gap-1 text-[11px] font-normal text-[#4A7C59]">
                  <ShieldCheck size={13} /> Owner / Admin Controlled
                </span>
              </div>
            ) : (
              <select
                value={selectedProjectId}
                onChange={(e) => setSelectedProjectId(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
              >
                {projects
                  .filter((p) => !p.user_role || p.user_role === 'owner' || p.user_role === 'admin')
                  .map((p) => (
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
              placeholder="Enter collaborator's email address"
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
            />
          </div>

          <div>
            <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
              Project Role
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
              disabled={!activeProject}
              loading={sending}
              loadingText="Sending invitations..."
            >
              Send Invitation
            </PrimaryButton>
          </div>
        </form>
      )}
    </Modal>
  );
};
