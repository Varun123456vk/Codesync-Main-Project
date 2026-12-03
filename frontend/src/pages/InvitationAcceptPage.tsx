import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Mail, ShieldCheck, XCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { teamApi } from '../services/api';
import type { InvitationPreview } from '../types';
import { CodeSyncLogo } from '../components/common/CodeSyncLogo';
import { PrimaryButton, SecondaryButton, StatusBadge } from '../components/common/TerraUI';

export const InvitationAcceptPage: React.FC = () => {
  const { invitationId } = useParams<{ invitationId?: string }>();
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || undefined;
  const location = useLocation();
  const navigate = useNavigate();
  const { isAuthenticated, loading: authLoading, user } = useAuth();

  const [preview, setPreview] = useState<InvitationPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const currentFullPath = `${location.pathname}${location.search}`;

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated) {
      navigate(`/login?redirect=${encodeURIComponent(currentFullPath)}`, { replace: true });
      return;
    }

    const fetchPreview = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await teamApi.previewInvitation({
          token,
          invitation_id: invitationId,
        });
        setPreview(res);
      } catch (err: any) {
        setError(
          err?.response?.data?.detail ||
            'This invitation link is invalid, expired, or has already been used.'
        );
      } finally {
        setLoading(false);
      }
    };

    void fetchPreview();
  }, [authLoading, isAuthenticated, token, invitationId, currentFullPath, navigate]);

  const handleAccept = async () => {
    if (!preview) return;
    setBusy(true);
    setError(null);
    try {
      const accepted = await teamApi.acceptInvitation(preview.id, token);
      if (accepted.project_id) {
        navigate(`/projects/${accepted.project_id}/ide`, { replace: true });
      } else {
        navigate('/dashboard', { replace: true });
      }
    } catch (err: any) {
      setError(
        err?.response?.data?.detail || 'Unable to accept this invitation.'
      );
      setBusy(false);
    }
  };

  const handleDecline = async () => {
    if (!preview) return;
    setBusy(true);
    setError(null);
    try {
      await teamApi.declineInvitation(preview.id);
      navigate('/dashboard', { replace: true });
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Unable to decline invitation.');
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-[#FAF6F0] px-4 py-10 text-[#242821]">
      <div className="mb-6">
        <CodeSyncLogo size={38} subtitle="PROJECT COLLABORATION" />
      </div>

      <div className="w-full max-w-[490px] bg-white rounded-[18px] border border-[#E6DED1] p-7 shadow-(--shadow-card) space-y-5">
        {loading || authLoading ? (
          <div className="py-8 text-center text-[13.5px] text-[#6F7169]">
            Verifying your CodeSync invitation...
          </div>
        ) : error && !preview ? (
          <div className="space-y-4 text-center py-3">
            <div className="mx-auto w-12 h-12 rounded-2xl bg-[#FDECEB] text-[#C84C45] flex items-center justify-center">
              <XCircle size={24} />
            </div>
            <h1 className="font-serif-editorial text-[24px] font-semibold">
              Invitation Unavailable
            </h1>
            <p className="text-[13.5px] text-[#6F7169] leading-relaxed">{error}</p>
            <Link to="/dashboard">
              <PrimaryButton type="button">Return to Dashboard</PrimaryButton>
            </Link>
          </div>
        ) : preview ? (
          <>
            <div className="flex items-start gap-3">
              <div className="w-11 h-11 rounded-xl bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center shrink-0">
                <Mail size={20} />
              </div>
              <div>
                <h1 className="font-serif-editorial text-[23px] font-semibold text-[#242821] leading-snug">
                  You have been invited to collaborate on {preview.project_name}.
                </h1>
                <p className="text-[12.5px] text-[#6F7169] mt-1">
                  Signed in as <strong>{user?.email}</strong>
                </p>
              </div>
            </div>

            <div className="rounded-[14px] bg-[#FAF6F0] border border-[#E6DED1] p-4 space-y-2.5 text-[13px]">
              <div className="flex items-center justify-between">
                <span className="text-[#6F7169]">Project Name</span>
                <span className="font-semibold text-[#242821]">{preview.project_name}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[#6F7169]">Project Owner</span>
                <span className="font-medium text-[#242821]">{preview.owner_name}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[#6F7169]">Assigned Role</span>
                <StatusBadge tone="green">
                  <span className="capitalize inline-flex items-center gap-1">
                    <ShieldCheck size={12} /> {preview.assigned_role}
                  </span>
                </StatusBadge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[#6F7169]">Invited Email</span>
                <span className="font-mono-code text-[12px] text-[#4E5149]">
                  {preview.invited_email}
                </span>
              </div>
            </div>

            {(error || preview.reason) && (
              <div className="flex items-start gap-2.5 px-3.5 py-2.5 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#9E3530]">
                <AlertTriangle size={15} className="shrink-0 mt-0.5" />
                <span>{error || preview.reason}</span>
              </div>
            )}

            <div className="flex items-center justify-end gap-2.5 pt-1">
              <SecondaryButton
                type="button"
                disabled={busy || !preview.can_accept}
                onClick={handleDecline}
              >
                Decline Invitation
              </SecondaryButton>
              <PrimaryButton
                type="button"
                disabled={busy || !preview.can_accept}
                onClick={handleAccept}
              >
                <CheckCircle2 size={14} />
                <span>{busy ? 'Joining...' : 'Accept Invitation'}</span>
              </PrimaryButton>
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
};
