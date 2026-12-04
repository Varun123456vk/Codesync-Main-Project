import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeftRight,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  FolderOpen,
  Mail,
  MoreVertical,
  ShieldCheck,
  UserPlus,
  Users,
  Radio,
  RefreshCw,
  Trash2,
  Eye,
  Edit3,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLoading } from '../context/LoadingContext';
import { projectsApi, teamApi } from '../services/api';
import type {
  ActivityEventItem,
  Invitation,
  MemberRole,
  Project,
  TeamMemberAggregate,
} from '../types';
import { WorkspaceShell } from '../components/layout/WorkspaceShell';
import { ConfirmDialog } from '../components/common/ConfirmDialog';
import { InviteCollaboratorModal } from '../components/common/InviteCollaboratorModal';
import {
  Avatar,
  Modal,
  PrimaryButton,
  SearchInput,
  SecondaryButton,
  StatisticsCard,
  StatusBadge,
} from '../components/common/TerraUI';
import {
  ButtonLoader,
  ErrorState,
  InlineLoader,
  SkeletonAvatar,
  SkeletonTable,
} from '../components/common/LoadingStates';

function formatShortDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

function formatEventTime(iso?: string | null): string {
  if (!iso) return 'Just now';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  const diffMs = Math.max(0, Date.now() - d.getTime());
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return 'Just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const TeamWorkspacePage: React.FC = () => {
  const { user } = useAuth();
  const { finishNavigation } = useLoading();
  const navigate = useNavigate();

  const [members, setMembers] = useState<TeamMemberAggregate[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [incomingInvites, setIncomingInvites] = useState<Invitation[]>([]);
  const [activityEvents, setActivityEvents] = useState<ActivityEventItem[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [sharedCount, setSharedCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<'all' | MemberRole>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'Online' | 'Away' | 'Offline'>('all');
  const [selectedMember, setSelectedMember] = useState<TeamMemberAggregate | null>(null);
  const [openActionUserId, setOpenActionUserId] = useState<string | null>(null);

  // Member management modals & invite state
  const [roleModalMember, setRoleModalMember] = useState<TeamMemberAggregate | null>(null);
  const [roleDraft, setRoleDraft] = useState<Exclude<MemberRole, 'owner'>>('editor');
  const [roleBusy, setRoleBusy] = useState(false);

  const [accessModalMember, setAccessModalMember] = useState<TeamMemberAggregate | null>(null);
  const [accessBusyKey, setAccessBusyKey] = useState<string | null>(null);

  const [activityModalOpen, setActivityModalOpen] = useState(false);
  const [fullActivity, setFullActivity] = useState<ActivityEventItem[]>([]);
  const [fullActivityLoading, setFullActivityLoading] = useState(false);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [resendInviteLink, setResendInviteLink] = useState<Invitation | null>(null);
  const [resendingId, setResendingId] = useState<string | null>(null);
  const [copiedLink, setCopiedLink] = useState(false);
  const [incomingBusyId, setIncomingBusyId] = useState<string | null>(null);
  const [confirmState, setConfirmState] = useState<{
    title: string;
    description: string;
    confirmLabel: string;
    danger: boolean;
    run: () => Promise<void>;
  } | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [teamRes, invRes, projRes, myInvRes, actRes] = await Promise.all([
        teamApi.workspace(),
        teamApi.invitations(),
        projectsApi.list(),
        teamApi.myInvitations().catch(() => [] as Invitation[]),
        teamApi.activity({ limit: 15 }).catch(() => [] as ActivityEventItem[]),
      ]);
      setMembers(teamRes.members);
      setSharedCount(teamRes.shared_projects_count);
      setInvitations(invRes);
      setIncomingInvites(myInvRes.filter((i) => i.status === 'pending'));
      setActivityEvents(actRes);
      setProjects(projRes);
      if (teamRes.members.length > 0) {
        setSelectedMember((prev) => {
          if (prev) {
            const refreshed = teamRes.members.find((m) => m.user_id === prev.user_id);
            if (refreshed) return refreshed;
          }
          return teamRes.members[0];
        });
      } else {
        setSelectedMember(null);
      }
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to load workspace members and invitations.');
    } finally {
      setLoading(false);
      finishNavigation();
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const filteredMembers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return members.filter((m) => {
      if (roleFilter !== 'all' && m.role !== roleFilter) return false;
      if (statusFilter !== 'all' && m.status !== statusFilter) return false;
      if (!q) return true;
      return (
        m.name.toLowerCase().includes(q) ||
        m.email.toLowerCase().includes(q) ||
        m.username.toLowerCase().includes(q)
      );
    });
  }, [members, searchQuery, roleFilter, statusFilter]);

  const pendingInvitations = invitations.filter((i) => i.status === 'pending');
  const acceptedInvitations = invitations.filter((i) => i.status === 'accepted');
  const rejectedInvitations = invitations.filter(
    (i) => i.status === 'rejected' || i.status === 'declined'
  );
  const inactiveInvitations = invitations.filter(
    (i) => i.status === 'expired' || i.status === 'revoked' || i.status === 'cancelled'
  );
  const onlineNowCount = members.filter((m) => m.status === 'Online').length;

  const manageableProjects = useMemo(
    () =>
      projects.filter(
        (p) =>
          p.user_role === 'owner' ||
          p.user_role === 'admin' ||
          p.owner_id === user?.id
      ),
    [projects, user?.id]
  );

  const canInviteCollaborator = useMemo(
    () =>
      manageableProjects.length > 0 ||
      projects.length === 0 ||
      members.some(
        (m) =>
          m.user_id === user?.id && (m.role === 'owner' || m.role === 'admin')
      ),
    [manageableProjects.length, projects.length, members, user?.id]
  );

  const ownedProjectsById = useMemo(() => {
    const map = new Map<string, Project>();
    projects.forEach((p) => {
      if (p.user_role === 'owner' || p.owner_id === user?.id) {
        map.set(p.id, p);
      }
    });
    return map;
  }, [projects, user?.id]);

  const handleAcceptIncoming = async (inv: Invitation) => {
    setIncomingBusyId(inv.id);
    try {
      await teamApi.acceptInvitation(inv.id);
      setFeedback(`Accepted invitation to ${inv.project_name || 'project'}.`);
      await loadAll();
      navigate(`/projects/${inv.project_id}/ide`);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to accept invitation.');
    } finally {
      setIncomingBusyId(null);
    }
  };

  const handleDeclineIncoming = async (inv: Invitation) => {
    setIncomingBusyId(inv.id);
    try {
      await teamApi.rejectInvitation(inv.id);
      setIncomingInvites((prev) => prev.filter((item) => item.id !== inv.id));
      setFeedback(`Rejected invitation to ${inv.project_name || 'project'}.`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to reject invitation.');
    } finally {
      setIncomingBusyId(null);
    }
  };

  const handleResend = async (inv: Invitation) => {
    setResendingId(inv.id);
    setErrorMsg(null);
    setFeedback(null);
    try {
      const updated = inv.project_id
        ? await projectsApi.resendInvitation(inv.project_id, inv.id)
        : await teamApi.resendInvitation(inv.id);
      setResendInviteLink(updated);
      setCopiedLink(false);
      if (updated.email_dispatched) {
        setFeedback(
          `Invitation email submitted via ${(updated.email_provider || 'email').toUpperCase()} to ${updated.invited_email || updated.email}.`
        );
      } else if (updated.email_delivery_status === 'failed') {
        setErrorMsg(
          updated.email_delivery_error ||
            `Failed to send email to ${updated.invited_email || updated.email}. Single-use link refreshed below.`
        );
      } else {
        setFeedback(
          `Fresh single-use invitation link generated for ${updated.invited_email || updated.email} (email provider not configured).`
        );
      }
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to resend invitation.');
    } finally {
      setResendingId(null);
    }
  };

  const handleRequestRevoke = (inv: Invitation) => {
    const recipient = inv.invited_email || inv.email;
    setConfirmState({
      title: 'Revoke Pending Invitation',
      description: `Revoking the invitation for ${recipient} immediately invalidates its single-use invitation token so they can no longer join ${inv.project_name || 'the project'}.`,
      confirmLabel: 'Revoke Invitation',
      danger: true,
      run: async () => {
        if (inv.project_id) {
          await projectsApi.revokeInvitation(inv.project_id, inv.id);
        } else {
          await teamApi.cancelInvitation(inv.id);
        }
        setFeedback(`Invitation for ${recipient} revoked.`);
        await loadAll();
      },
    });
  };

  const getManageableMemberProjects = (member: TeamMemberAggregate) => {
    const manageableIds = new Set(manageableProjects.map((p) => p.id));
    return member.projects.filter(
      (p) => manageableIds.has(p.project_id) && p.role !== 'owner'
    );
  };

  const applyRoleChange = async (member: TeamMemberAggregate, nextRole: MemberRole) => {
    const targets = getManageableMemberProjects(member);
    if (!targets.length) {
      throw new Error('You do not have Admin/Owner permission on this member’s projects.');
    }
    await Promise.all(
      targets.map((p) =>
        projectsApi.updateMemberRole(p.project_id, member.user_id, nextRole)
      )
    );
    setFeedback(`Updated role for ${member.name} to ${nextRole}.`);
    await loadAll();
  };

  const handleOpenRoleModal = (member: TeamMemberAggregate) => {
    setOpenActionUserId(null);
    setSelectedMember(member);
    setRoleDraft(
      member.role === 'admin' || member.role === 'viewer' ? member.role : 'editor'
    );
    setRoleModalMember(member);
  };

  const handleSaveRoleModal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!roleModalMember) return;
    setRoleBusy(true);
    try {
      await applyRoleChange(roleModalMember, roleDraft);
      setRoleModalMember(null);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || err?.message || 'Failed to change member role.');
    } finally {
      setRoleBusy(false);
    }
  };

  const handleUpdateProjectAccessRole = async (
    projectId: string,
    member: TeamMemberAggregate,
    nextRole: MemberRole
  ) => {
    const key = `${projectId}:${member.user_id}`;
    setAccessBusyKey(key);
    try {
      await projectsApi.updateMemberRole(projectId, member.user_id, nextRole);
      setFeedback(`Updated ${member.name}'s role on project.`);
      await loadAll();
      setAccessModalMember((prev) =>
        prev ? members.find((x) => x.user_id === prev.user_id) || prev : null
      );
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to update project role.');
    } finally {
      setAccessBusyKey(null);
    }
  };

  const handleRevokeProjectAccess = (
    projectId: string,
    projectName: string,
    member: TeamMemberAggregate
  ) => {
    setAccessModalMember(null);
    setConfirmState({
      title: 'Revoke Project Access',
      description: `Remove ${member.name}'s collaborator access from "${projectName}" and close their active WebSocket session for that project?`,
      confirmLabel: 'Remove Access',
      danger: true,
      run: async () => {
        await projectsApi.removeMember(projectId, member.user_id);
        setFeedback(`Removed ${member.name} from "${projectName}".`);
        await loadAll();
      },
    });
  };

  const handleOpenViewAllActivity = async () => {
    setActivityModalOpen(true);
    setFullActivityLoading(true);
    try {
      const items = await teamApi.activity({ limit: 100 });
      setFullActivity(items);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to load full activity log.');
    } finally {
      setFullActivityLoading(false);
    }
  };

  const handleChangeMemberRole = async (
    member: TeamMemberAggregate,
    nextRole: MemberRole
  ) => {
    if (!getManageableMemberProjects(member).length || member.role === nextRole) return;
    const isImportantChange = nextRole === 'admin' || member.role === 'admin';
    if (isImportantChange) {
      setConfirmState({
        title: `Change Role to ${nextRole.toUpperCase()}`,
        description: `Changing ${member.name}'s role from ${member.role} to ${nextRole} updates member & invitation management privileges across shared projects.`,
        confirmLabel: 'Confirm Role Change',
        danger: false,
        run: async () => {
          await applyRoleChange(member, nextRole);
        },
      });
      return;
    }
    try {
      await applyRoleChange(member, nextRole);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || err?.message || `Failed to update role for ${member.name}.`);
    }
  };

  const handleRequestRemoveMember = (member: TeamMemberAggregate) => {
    setOpenActionUserId(null);
    const targets = getManageableMemberProjects(member);
    setConfirmState({
      title: 'Remove Project Collaborator',
      description: `Removing ${member.name} (${member.email}) immediately revokes their project access and closes any live WebSocket collaboration rooms.`,
      confirmLabel: 'Remove Member',
      danger: true,
      run: async () => {
        await Promise.all(
          targets.map((p) =>
            projectsApi.removeMember(p.project_id, member.user_id)
          )
        );
        setSelectedMember(null);
        setFeedback(`Removed ${member.name} from shared projects.`);
        await loadAll();
      },
    });
  };

  const handleRequestTransferOwnership = (
    projectId: string,
    projectName: string,
    member: TeamMemberAggregate
  ) => {
    setConfirmState({
      title: 'Transfer Project Ownership',
      description: `Transfer ownership of "${projectName}" to ${member.name} (${member.email})? Your own role on that project will change to Admin, and only the new owner can delete or transfer it again.`,
      confirmLabel: 'Transfer Ownership',
      danger: true,
      run: async () => {
        await projectsApi.transferOwnership(projectId, member.user_id);
        setFeedback(`Transferred ownership of "${projectName}" to ${member.name}.`);
        await loadAll();
      },
    });
  };

  const executeConfirmAction = async () => {
    if (!confirmState) return;
    setConfirmBusy(true);
    try {
      await confirmState.run();
      setConfirmState(null);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Requested action could not be completed.');
      setConfirmState(null);
    } finally {
      setConfirmBusy(false);
    }
  };

  return (
    <WorkspaceShell
      searchQuery={searchQuery}
      onSearchChange={setSearchQuery}
      activeNav="team"
      onNotificationEvent={() => {
        void loadAll();
      }}
    >
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="font-mono-code text-[11px] uppercase tracking-wider text-[#6F7169]">
            WORKSPACE / TEAM MEMBERS
          </div>
          <h1 className="mt-1 font-serif-editorial text-[32px] font-semibold text-[#242821] leading-tight">
            Collaboration Workspace
          </h1>
          <p className="mt-1 text-[13.5px] text-[#6F7169]">
            Manage your team members, allocate project permissions, and monitor sync status.
          </p>
        </div>

        <PrimaryButton
          type="button"
          disabled={!canInviteCollaborator}
          onClick={() => setInviteOpen(true)}
        >
          <UserPlus size={15} />
          <span>Invite Collaborator</span>
        </PrimaryButton>
      </div>

      {resendInviteLink?.invite_url && (
        <div className="mt-4 px-4 py-3 rounded-[12px] bg-[#FAF6F0] border border-[#DFD6C5] text-[12.5px] flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-0.5 min-w-0 flex-1">
            <div className="font-semibold text-[#242821]">
              Fresh Single-Use Link for {resendInviteLink.invited_email || resendInviteLink.email}
            </div>
            <div className="font-mono-code text-[11px] text-[#5C5E56] truncate">
              {resendInviteLink.invite_url}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => {
                navigator.clipboard?.writeText(resendInviteLink.invite_url || '');
                setCopiedLink(true);
                setTimeout(() => setCopiedLink(false), 2000);
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-[8px] bg-[#4A7C59] text-white text-[12px] font-medium cursor-pointer"
            >
              <Copy size={12} /> {copiedLink ? 'Copied' : 'Copy Link'}
            </button>
            <button
              type="button"
              onClick={() => setResendInviteLink(null)}
              className="px-2 py-1 text-[12px] text-[#6F7169] hover:text-[#242821] cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {incomingInvites.length > 0 && (
        <div className="mt-4 rounded-[14px] bg-[#FAF6F0] border border-[#DFD6C5] p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-semibold text-[#242821] inline-flex items-center gap-2">
              <Mail size={15} className="text-[#4A7C59]" />
              My Incoming Project Invitations ({incomingInvites.length})
            </span>
          </div>
          <div className="space-y-2">
            {incomingInvites.map((inv) => (
              <div
                key={inv.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] bg-white border border-[#E6DED1] px-3.5 py-2.5"
              >
                <div className="text-[12.5px] space-y-0.5">
                  <div>
                    <span className="font-semibold text-[#242821]">
                      {inv.project_name || 'CodeSync Project'}
                    </span>{' '}
                    <span className="text-[#6F7169]">
                      • Assigned role: <strong className="capitalize">{inv.assigned_role || inv.role}</strong>
                      {inv.owner_name ? ` • Owner: ${inv.owner_name}` : ''}
                      {inv.owner_email ? ` (${inv.owner_email})` : ''}
                    </span>
                  </div>
                  {(inv.project_description || inv.created_at) && (
                    <div className="text-[11px] text-[#6F7169]">
                      {inv.project_description ? `${inv.project_description} • ` : ''}
                      Invited {formatShortDate(inv.created_at)}
                    </div>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={incomingBusyId === inv.id}
                    onClick={() => handleDeclineIncoming(inv)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-[8px] border border-[#E6B8B5] bg-white hover:bg-[#FDECEB] text-[12px] font-medium text-[#9E3530] cursor-pointer"
                  >
                    <X size={13} /> Reject Invitation
                  </button>
                  <button
                    type="button"
                    disabled={incomingBusyId === inv.id}
                    onClick={() => handleAcceptIncoming(inv)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-[8px] bg-[#4A7C59] hover:bg-[#3E6A4B] text-[12px] font-medium text-white cursor-pointer"
                  >
                    <Check size={13} /> Accept Invitation
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {feedback && (
        <div className="mt-4 px-4 py-2.5 rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] text-[#2F6340] text-[13px] flex items-center justify-between">
          <span>{feedback}</span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="text-xs font-semibold cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Error Banner */}
      {errorMsg && (
        <ErrorState
          message={errorMsg}
          onRetry={loadAll}
          className="mt-4"
        />
      )}

      {/* Statistics Row */}
      <section className="mt-5 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatisticsCard
          label="TOTAL MEMBERS"
          value={String(members.length).padStart(2, '0')}
          sublabel="All workspace members"
          icon={<Users size={17} />}
        />
        <StatisticsCard
          label="ONLINE NOW"
          value={String(onlineNowCount).padStart(2, '0')}
          sublabel="Currently active"
          icon={<Radio size={17} />}
        />
        <StatisticsCard
          label="PENDING INVITATIONS"
          value={String(pendingInvitations.length).padStart(2, '0')}
          sublabel="Awaiting acceptance"
          icon={<Mail size={17} />}
        />
        <StatisticsCard
          label="SHARED PROJECTS"
          value={String(sharedCount).padStart(2, '0')}
          sublabel="Projects shared with members"
          icon={<FolderOpen size={17} />}
        />
      </section>

      {/* Main Content + Right Drawer */}
      <div className="mt-6 grid grid-cols-1 xl:grid-cols-[1fr_320px] gap-6 items-start">
        <div className="space-y-6">
          {/* Team Directory */}
          <section
            aria-busy={loading || undefined}
            className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)"
          >
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div className="flex items-center gap-2.5">
                <h2 className="font-serif-editorial text-[20px] font-semibold text-[#242821]">
                  Team Directory
                </h2>
                <StatusBadge tone="neutral">
                  {filteredMembers.length} Loaded
                </StatusBadge>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 mb-4">
              <SearchInput
                value={searchQuery}
                onChange={setSearchQuery}
                placeholder="Search members by name or email..."
                className="flex-1 min-w-[200px]"
              />
              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value as any)}
                className="px-3 py-1.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12.5px]"
              >
                <option value="all">All Roles</option>
                <option value="owner">Owner</option>
                <option value="admin">Admin</option>
                <option value="editor">Editor</option>
                <option value="viewer">Viewer</option>
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as any)}
                className="px-3 py-1.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12.5px]"
              >
                <option value="all">All Status</option>
                <option value="Online">Online</option>
                <option value="Away">Away</option>
                <option value="Offline">Offline</option>
              </select>
            </div>

            {loading ? (
              <SkeletonTable rows={4} columns={5} />
            ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-[#EDE6DA] text-[10.5px] font-mono-code uppercase tracking-wider text-[#6F7169]">
                    <th className="py-2.5 pr-3">Member</th>
                    <th className="py-2.5 px-3">Role</th>
                    <th className="py-2.5 px-3">Assigned Projects</th>
                    <th className="py-2.5 px-3">Status</th>
                    <th className="py-2.5 px-3">Last Active</th>
                    <th className="py-2.5 pl-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F0ECE4] text-[13px]">
                  {filteredMembers.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-[#6F7169]">
                        No team members match your current filter.
                      </td>
                    </tr>
                  ) : (
                    filteredMembers.map((m) => {
                      const isSelected = selectedMember?.user_id === m.user_id;
                      return (
                        <tr
                          key={m.user_id}
                          onClick={() => setSelectedMember(m)}
                          className={`cursor-pointer transition-colors ${
                            isSelected ? 'bg-[#E8F3EB]/60' : 'hover:bg-[#FAF6F0]'
                          }`}
                        >
                          <td className="py-3 pr-3">
                            <div className="flex items-center gap-2.5">
                              <Avatar name={m.name} size="sm" status={m.status} />
                              <div>
                                <div className="font-semibold text-[#242821]">
                                  {m.name}
                                </div>
                                <div className="text-[11.5px] text-[#6F7169]">
                                  {m.email}
                                </div>
                              </div>
                            </div>
                          </td>
                          <td className="py-3 px-3">
                            <StatusBadge
                              tone={m.role === 'owner' ? 'green' : 'neutral'}
                            >
                              <span className="inline-flex items-center gap-1 capitalize">
                                {m.role === 'owner' && <ShieldCheck size={12} />}
                                {m.role === 'owner' ? 'Project Owner' : m.role}
                              </span>
                            </StatusBadge>
                          </td>
                          <td className="py-3 px-3 text-[#4E5149]">
                            {m.projects.length}{' '}
                            {m.projects.length === 1 ? 'Project' : 'Projects'}
                          </td>
                          <td className="py-3 px-3">
                            <span
                              className={`inline-flex items-center gap-1.5 text-[12px] font-medium ${
                                m.status === 'Online'
                                  ? 'text-[#356348]'
                                  : m.status === 'Away'
                                  ? 'text-[#B58C49]'
                                  : 'text-[#8E9087]'
                              }`}
                            >
                              <span
                                className={`w-1.5 h-1.5 rounded-full ${
                                  m.status === 'Online'
                                    ? 'bg-[#3E8E5A]'
                                    : m.status === 'Away'
                                    ? 'bg-[#B58C49]'
                                    : 'bg-[#A1A39B]'
                                }`}
                              />
                              {m.status}
                            </span>
                          </td>
                          <td className="py-3 px-3 text-[#6F7169] text-[12px]">
                            {m.status === 'Online'
                              ? 'Active now'
                              : m.last_active
                              ? formatEventTime(m.last_active)
                              : 'Offline'}
                          </td>
                          <td className="py-3 pl-3 text-right relative" onClick={(e) => e.stopPropagation()}>
                            <button
                              type="button"
                              onClick={() =>
                                setOpenActionUserId(
                                  openActionUserId === m.user_id ? null : m.user_id
                                )
                              }
                              aria-label={`Actions for ${m.name}`}
                              className="p-1.5 rounded-lg text-[#6F7169] hover:bg-[#EFEAE0] cursor-pointer"
                            >
                              <MoreVertical size={15} />
                            </button>

                            {openActionUserId === m.user_id && (
                              <div className="absolute right-0 mt-1 w-48 bg-white rounded-[12px] border border-[#E6DED1] shadow-lg p-1.5 z-30 text-left">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenActionUserId(null);
                                    setSelectedMember(m);
                                  }}
                                  className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] text-[#242821] hover:bg-[#F5F1EA] cursor-pointer"
                                >
                                  <Eye size={14} /> View Profile
                                </button>
                                <button
                                  type="button"
                                  disabled={m.role === 'owner' || getManageableMemberProjects(m).length === 0}
                                  onClick={() => handleOpenRoleModal(m)}
                                  className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] text-[#242821] hover:bg-[#F5F1EA] disabled:opacity-45 cursor-pointer"
                                >
                                  <Edit3 size={14} /> Change Role
                                </button>
                                <button
                                  type="button"
                                  disabled={manageableProjects.length === 0}
                                  onClick={() => {
                                    setOpenActionUserId(null);
                                    setSelectedMember(m);
                                    setAccessModalMember(m);
                                  }}
                                  className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] text-[#242821] hover:bg-[#F5F1EA] disabled:opacity-45 cursor-pointer"
                                >
                                  <FolderOpen size={14} /> Manage Project Access
                                </button>
                                {m.role !== 'owner' &&
                                  m.user_id !== user?.id &&
                                  getManageableMemberProjects(m).length > 0 && (
                                    <button
                                      type="button"
                                      onClick={() => handleRequestRemoveMember(m)}
                                      className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] text-[#C84C45] hover:bg-[#FDECEB] cursor-pointer"
                                    >
                                      <Trash2 size={14} /> Remove Member
                                    </button>
                                  )}
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
            )}
          </section>

          {/* Pending & Accepted Invitations */}
          <section
            aria-busy={loading || undefined}
            className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-6"
          >
            <div>
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2.5">
                  <h2 className="font-serif-editorial text-[20px] font-semibold text-[#242821]">
                    Pending Invitations
                  </h2>
                  <StatusBadge tone="amber">
                    {pendingInvitations.length} Pending
                  </StatusBadge>
                </div>
                {canInviteCollaborator && (
                  <button
                    type="button"
                    onClick={() => setInviteOpen(true)}
                    className="text-[12.5px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
                  >
                    Invite Collaborator →
                  </button>
                )}
              </div>

              {loading ? (
                <SkeletonTable rows={3} columns={5} />
              ) : pendingInvitations.length === 0 ? (
                <div className="py-5 text-center text-[13px] text-[#6F7169]">
                  No pending invitations.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-[#EDE6DA] text-[10.5px] font-mono-code uppercase tracking-wider text-[#6F7169]">
                        <th className="py-2 pr-3">Email Address</th>
                        <th className="py-2 px-3">Project</th>
                        <th className="py-2 px-3">Role</th>
                        <th className="py-2 px-3">Delivery</th>
                        <th className="py-2 px-3">Expires</th>
                        <th className="py-2 pl-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F0ECE4] text-[13px]">
                      {pendingInvitations.map((inv) => {
                        const dStatus = inv.email_delivery_status || 'not_configured';
                        return (
                          <tr key={inv.id}>
                            <td className="py-3 pr-3 font-medium text-[#242821]">
                              <span className="inline-flex items-center gap-2">
                                <Mail size={14} className="text-[#6F7169]" />
                                {inv.invited_email || inv.email}
                              </span>
                            </td>
                            <td className="py-3 px-3 text-[#4E5149]">
                              {inv.project_name || 'Project'}
                            </td>
                            <td className="py-3 px-3">
                              <StatusBadge tone="neutral">
                                <span className="capitalize">{inv.assigned_role || inv.role}</span>
                              </StatusBadge>
                            </td>
                            <td className="py-3 px-3" title={inv.email_delivery_error || undefined}>
                              <StatusBadge
                                tone={
                                  dStatus === 'sent' || dStatus === 'delivered'
                                    ? 'green'
                                    : dStatus === 'failed' || dStatus === 'bounced'
                                    ? 'amber'
                                    : 'neutral'
                                }
                              >
                                <span className="capitalize">{dStatus.replace('_', ' ')}</span>
                              </StatusBadge>
                            </td>
                            <td className="py-3 px-3 text-[12px] text-[#6F7169]">
                              {formatShortDate(inv.expires_at)}
                            </td>
                            <td className="py-3 pl-3 text-right space-x-3 whitespace-nowrap">
                              <button
                                type="button"
                                disabled={resendingId === inv.id}
                                aria-busy={resendingId === inv.id || undefined}
                                onClick={() => handleResend(inv)}
                                className="inline-flex items-center gap-1 text-[12px] font-medium text-[#4A7C59] hover:underline disabled:opacity-50 cursor-pointer terra-pressable"
                              >
                                <ButtonLoader
                                  loading={resendingId === inv.id}
                                  loadingText="Sending..."
                                  icon={<RefreshCw size={12} />}
                                  spinnerSize={12}
                                >
                                  Resend
                                </ButtonLoader>
                              </button>
                              <button
                                type="button"
                                onClick={() => handleRequestRevoke(inv)}
                                className="text-[12px] font-medium text-[#C84C45] hover:underline cursor-pointer"
                              >
                                Cancel
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="pt-4 border-t border-[#EDE6DA]">
              <div className="flex items-center gap-2.5 mb-3">
                <h3 className="font-serif-editorial text-[17px] font-semibold text-[#242821]">
                  Accepted Invitations
                </h3>
                <StatusBadge tone="green">
                  {acceptedInvitations.length} Accepted
                </StatusBadge>
              </div>
              {acceptedInvitations.length === 0 ? (
                <div className="py-3 text-[12.5px] text-[#6F7169]">
                  Accepted collaborator invitations will appear here.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-[#EDE6DA] text-[10.5px] font-mono-code uppercase tracking-wider text-[#6F7169]">
                        <th className="py-2 pr-3">Email Address</th>
                        <th className="py-2 px-3">Project</th>
                        <th className="py-2 px-3">Role</th>
                        <th className="py-2 px-3">Accepted</th>
                        <th className="py-2 pl-3 text-right">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F0ECE4] text-[12.5px]">
                      {acceptedInvitations.map((inv) => (
                        <tr key={inv.id}>
                          <td className="py-2.5 pr-3 font-medium text-[#242821]">
                            {inv.invited_email || inv.email}
                          </td>
                          <td className="py-2.5 px-3 text-[#4E5149]">
                            {inv.project_name || 'Project'}
                          </td>
                          <td className="py-2.5 px-3 capitalize text-[#4E5149]">
                            {inv.assigned_role || inv.role}
                          </td>
                          <td className="py-2.5 px-3 text-[#6F7169]">
                            {formatShortDate(inv.accepted_at)}
                          </td>
                          <td className="py-2.5 pl-3 text-right">
                            <StatusBadge tone="green">Accepted</StatusBadge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {(rejectedInvitations.length > 0 || inactiveInvitations.length > 0) && (
              <div className="pt-4 border-t border-[#EDE6DA]">
                <div className="flex items-center gap-2.5 mb-3">
                  <h3 className="font-serif-editorial text-[17px] font-semibold text-[#242821]">
                    Rejected &amp; Closed Invitations
                  </h3>
                  {rejectedInvitations.length > 0 && (
                    <StatusBadge tone="amber">
                      {rejectedInvitations.length} Rejected
                    </StatusBadge>
                  )}
                  {inactiveInvitations.length > 0 && (
                    <StatusBadge tone="neutral">
                      {inactiveInvitations.length} Expired / Revoked
                    </StatusBadge>
                  )}
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-[#EDE6DA] text-[10.5px] font-mono-code uppercase tracking-wider text-[#6F7169]">
                        <th className="py-2 pr-3">Email Address</th>
                        <th className="py-2 px-3">Project</th>
                        <th className="py-2 px-3">Role</th>
                        <th className="py-2 px-3">Updated</th>
                        <th className="py-2 pl-3 text-right">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F0ECE4] text-[12.5px]">
                      {[...rejectedInvitations, ...inactiveInvitations].map((inv) => {
                        const isRejected =
                          inv.status === 'rejected' || inv.status === 'declined';
                        const statusLabel = isRejected
                          ? 'Rejected'
                          : inv.status === 'expired'
                          ? 'Expired'
                          : 'Revoked';
                        return (
                          <tr key={inv.id}>
                            <td className="py-2.5 pr-3 font-medium text-[#242821]">
                              {inv.invited_email || inv.email}
                            </td>
                            <td className="py-2.5 px-3 text-[#4E5149]">
                              {inv.project_name || 'Project'}
                            </td>
                            <td className="py-2.5 px-3 capitalize text-[#4E5149]">
                              {inv.assigned_role || inv.role}
                            </td>
                            <td className="py-2.5 px-3 text-[#6F7169]">
                              {formatShortDate(inv.responded_at || inv.created_at)}
                            </td>
                            <td className="py-2.5 pl-3 text-right">
                              <StatusBadge tone={isRejected ? 'amber' : 'neutral'}>
                                {statusLabel}
                              </StatusBadge>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </section>

          {/* Roles & Permissions Matrix */}
          <section className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)">
            <h2 className="font-serif-editorial text-[20px] font-semibold text-[#242821]">
              Roles &amp; Permissions Matrix
            </h2>
            <p className="mt-1 text-[12.5px] text-[#6F7169]">
              Member permissions apply according to workspace and project access policies.
            </p>

            <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-4">
              {[
                {
                  role: 'Owner',
                  title: 'Full Workspace Control',
                  tone: 'green' as const,
                  icon: <ShieldCheck size={15} />,
                  perms: [
                    'Manage workspace settings and invitations',
                    'Add, modify, and remove project members',
                    'Create, archive, and permanently delete projects',
                  ],
                  count: members.filter((m) => m.role === 'owner').length,
                },
                {
                  role: 'Editor',
                  title: 'Active Development',
                  tone: 'neutral' as const,
                  icon: <Edit3 size={15} />,
                  perms: [
                    'Edit project source files and trees',
                    'Participate in real-time Yjs collaborative sync',
                    'Run and stop permitted Python debugging sessions',
                  ],
                  count: members.filter((m) => m.role === 'editor').length,
                },
                {
                  role: 'Viewer',
                  title: 'Read-Only Observer',
                  tone: 'neutral' as const,
                  icon: <Eye size={15} />,
                  perms: [
                    'View permitted project files and codebases',
                    'Observe real-time collaboration activity',
                    'Inspect execution output and revision diffs',
                  ],
                  count: members.filter((m) => m.role === 'viewer').length,
                },
              ].map((card) => (
                <div
                  key={card.role}
                  className="rounded-[14px] bg-[#FAF6F0] border border-[#E6DED1] p-4 flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between mb-3">
                      <StatusBadge tone={card.tone}>{card.role}</StatusBadge>
                      <span className="text-[#4A7C59]">{card.icon}</span>
                    </div>
                    <div className="text-[14.5px] font-semibold text-[#242821] mb-2.5">
                      {card.title}
                    </div>
                    <ul className="space-y-2 text-[12px] text-[#4E5149]">
                      {card.perms.map((p) => (
                        <li key={p} className="flex items-start gap-2">
                          <CheckCircle2
                            size={14}
                            className="text-[#4A7C59] shrink-0 mt-0.5"
                          />
                          <span>{p}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="mt-4 pt-3 border-t border-[#E6DED1] font-mono-code text-[10.5px] uppercase tracking-wider text-[#6F7169]">
                    {card.count} {card.count === 1 ? 'MEMBER' : 'MEMBERS'} ASSIGNED
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>

        {/* Right Member Profile Drawer & Team Activity */}
        <aside className="space-y-5">
          {selectedMember && (
            <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)">
              <div className="flex items-center justify-between mb-4">
                <span className="text-[13px] font-semibold text-[#242821] inline-flex items-center gap-2">
                  <Users size={15} className="text-[#4A7C59]" />
                  Member Profile
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedMember(null)}
                  className="text-xs text-[#6F7169] hover:text-[#242821] cursor-pointer"
                >
                  ✕
                </button>
              </div>

              <div className="flex flex-col items-center text-center pb-4 border-b border-[#EDE6DA]">
                <Avatar
                  name={selectedMember.name}
                  size="lg"
                  status={selectedMember.status}
                />
                <div className="mt-3 font-serif-editorial text-[20px] font-semibold text-[#242821]">
                  {selectedMember.name}
                </div>
                <div className="text-[12.5px] text-[#6F7169]">
                  {selectedMember.email}
                </div>
                <div className="mt-2.5 flex items-center gap-2">
                  <StatusBadge tone="neutral">
                    <span className="capitalize">{selectedMember.role}</span>
                  </StatusBadge>
                  <StatusBadge
                    tone={selectedMember.status === 'Online' ? 'green' : 'amber'}
                  >
                    {selectedMember.status}
                  </StatusBadge>
                </div>
              </div>

              <div className="py-3.5 space-y-2 text-[12.5px] border-b border-[#EDE6DA]">
                <div className="flex justify-between">
                  <span className="text-[#6F7169]">Role Permissions</span>
                  <span className="font-medium text-[#4A7C59] capitalize">
                    Workspace {selectedMember.role}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#6F7169]">Assigned Projects</span>
                  <span className="font-semibold text-[#242821]">
                    {selectedMember.projects.length} Active
                  </span>
                </div>
              </div>

              <div className="py-3.5 space-y-2">
                <div className="text-[10.5px] font-mono-code uppercase tracking-wider text-[#6F7169]">
                  ASSIGNED PROJECTS
                </div>
                {selectedMember.projects.map((p) => (
                  <div
                    key={p.project_id}
                    className="flex items-center justify-between px-3 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#EDE6DA] text-[12px] gap-2"
                  >
                    <span className="font-medium text-[#242821] truncate">
                      {p.name}
                    </span>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-[#6F7169] capitalize">
                        {p.role === 'owner'
                          ? 'Owner'
                          : p.role === 'viewer'
                          ? 'Read Only'
                          : 'Read/Write'}
                      </span>
                      {ownedProjectsById.has(p.project_id) &&
                        selectedMember.user_id !== user?.id && (
                          <button
                            type="button"
                            onClick={() =>
                              handleRequestTransferOwnership(
                                p.project_id,
                                p.name,
                                selectedMember
                              )
                            }
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white border border-[#DFD6C5] hover:border-[#B58C49] text-[11px] font-medium text-[#7D5B20] cursor-pointer"
                            title="Transfer project ownership to this member"
                          >
                            <ArrowLeftRight size={11} /> Transfer
                          </button>
                        )}
                    </div>
                  </div>
                ))}
              </div>

              <div className="pt-2 space-y-2">
                <div className="flex items-center gap-2">
                  <select
                    value={selectedMember.role}
                    disabled={selectedMember.role === 'owner'}
                    onChange={(e) =>
                      handleChangeMemberRole(
                        selectedMember,
                        e.target.value as MemberRole
                      )
                    }
                    aria-label="Change member role"
                    className="flex-1 px-3 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12.5px] font-medium disabled:opacity-60"
                  >
                    {selectedMember.role === 'owner' && (
                      <option value="owner">Role: Owner</option>
                    )}
                    <option value="admin">Role: Admin</option>
                    <option value="editor">Role: Editor</option>
                    <option value="viewer">Role: Viewer</option>
                  </select>
                </div>
                {selectedMember.role !== 'owner' &&
                  selectedMember.user_id !== user?.id && (
                    <button
                      type="button"
                      onClick={() => handleRequestRemoveMember(selectedMember)}
                      className="w-full py-2 px-3 rounded-[10px] text-[12.5px] font-medium text-[#C84C45] hover:bg-[#FDECEB] flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
                    >
                      <Trash2 size={14} /> Remove Member
                    </button>
                  )}
              </div>
            </div>
          )}

          {/* Team Activity (Real Persisted Events) */}
          <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)">
            <div className="flex items-center justify-between mb-3.5">
              <span className="text-[14px] font-semibold text-[#242821] inline-flex items-center gap-2">
                <Clock size={15} className="text-[#4A7C59]" />
                Team Activity
              </span>
              {activityEvents.length > 0 && (
                <button
                  type="button"
                  onClick={() => void handleOpenViewAllActivity()}
                  className="text-[12px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
                >
                  View All →
                </button>
              )}
            </div>
            {loading && activityEvents.length === 0 ? (
              <div className="space-y-3" aria-busy="true">
                {[1, 2, 3].map((n) => (
                  <SkeletonAvatar key={n} />
                ))}
              </div>
            ) : activityEvents.length === 0 ? (
              <div className="py-5 text-center text-[12.5px] text-[#6F7169]">
                No team activity yet. Activity will appear here when members start collaborating.
              </div>
            ) : (
              <div className="space-y-3">
                {activityEvents.slice(0, 6).map((ev) => (
                  <div key={ev.id} className="flex items-start gap-2.5">
                    <Avatar name={ev.actor_name} size="xs" />
                    <div className="text-[12px] min-w-0">
                      <span className="font-semibold text-[#242821]">{ev.actor_name}</span>{' '}
                      <span className="text-[#6F7169]">{ev.description}</span>
                      <div className="text-[11px] text-[#8E9087] mt-0.5">
                        {ev.project_name} • {formatEventTime(ev.created_at)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Change Role Modal */}
      <Modal
        open={Boolean(roleModalMember)}
        onClose={() => {
          if (!roleBusy) setRoleModalMember(null);
        }}
        title="Change Collaborator Role"
        subtitle={`Update role for ${roleModalMember?.name || ''} across your managed shared projects.`}
        maxWidthClass="max-w-[440px]"
      >
        <form onSubmit={handleSaveRoleModal} className="p-6 space-y-4">
          <div className="space-y-2">
            {(['admin', 'editor', 'viewer'] as const).map((r) => (
              <label
                key={r}
                className={`flex items-start gap-3 p-3 rounded-[10px] border cursor-pointer ${
                  roleDraft === r
                    ? 'bg-[#E8F3EB]/70 border-[#4A7C59]'
                    : 'bg-[#FAF6F0] border-[#E6DED1]'
                }`}
              >
                <input
                  type="radio"
                  name="modal-role"
                  checked={roleDraft === r}
                  onChange={() => setRoleDraft(r)}
                  className="mt-1 accent-[#4A7C59]"
                />
                <div className="text-[12.5px]">
                  <div className="font-semibold capitalize text-[#242821]">{r}</div>
                  <div className="text-[11.5px] text-[#6F7169]">
                    {r === 'admin'
                      ? 'Can manage project members, invitations, and project settings.'
                      : r === 'editor'
                      ? 'Can edit source files, collaborate live, run code, and debug.'
                      : 'Read-only access to inspect files and observe sessions.'}
                  </div>
                </div>
              </label>
            ))}
          </div>
          <div className="flex justify-end gap-2.5 pt-2">
            <SecondaryButton
              type="button"
              onClick={() => setRoleModalMember(null)}
              disabled={roleBusy}
            >
              Cancel
            </SecondaryButton>
            <PrimaryButton type="submit" loading={roleBusy} loadingText="Saving role...">
              Save Role
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      {/* Manage Project Access Modal */}
      <Modal
        open={Boolean(accessModalMember)}
        onClose={() => setAccessModalMember(null)}
        title="Manage Project Access"
        subtitle={`Per-project permissions for ${accessModalMember?.name || ''}.`}
        maxWidthClass="max-w-[520px]"
      >
        <div className="p-6 space-y-3 max-h-[65vh] overflow-y-auto">
          {accessModalMember && getManageableMemberProjects(accessModalMember).length === 0 ? (
            <div className="py-4 text-center text-[13px] text-[#6F7169]">
              No manageable shared projects found for this collaborator.
            </div>
          ) : (
            accessModalMember &&
            getManageableMemberProjects(accessModalMember).map((p) => {
              const busy = accessBusyKey === `${p.project_id}:${accessModalMember.user_id}`;
              return (
                <div
                  key={p.project_id}
                  className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1]"
                >
                  <div className="min-w-0">
                    <div className="text-[13px] font-semibold text-[#242821] truncate">
                      {p.name}
                    </div>
                    <div className="text-[11px] text-[#6F7169] capitalize">
                      Current role: {p.role}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <select
                      disabled={busy}
                      value={p.role}
                      onChange={(e) =>
                        void handleUpdateProjectAccessRole(
                          p.project_id,
                          accessModalMember,
                          e.target.value as MemberRole
                        )
                      }
                      className="px-2.5 py-1.5 rounded-[8px] bg-white border border-[#E6DED1] text-[12px]"
                    >
                      <option value="admin">Admin</option>
                      <option value="editor">Editor</option>
                      <option value="viewer">Viewer</option>
                    </select>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        handleRevokeProjectAccess(p.project_id, p.name, accessModalMember)
                      }
                      className="px-2.5 py-1.5 rounded-[8px] border border-[#F4C7C3] bg-white text-[#C84C45] text-[12px] font-medium hover:bg-[#FDECEB] cursor-pointer"
                    >
                      Revoke
                    </button>
                  </div>
                </div>
              );
            })
          )}
          <div className="flex justify-end pt-2">
            <SecondaryButton type="button" onClick={() => setAccessModalMember(null)}>
              Close
            </SecondaryButton>
          </div>
        </div>
      </Modal>

      {/* Full Activity History Modal */}
      <Modal
        open={activityModalOpen}
        onClose={() => setActivityModalOpen(false)}
        title="Workspace Activity History"
        subtitle="Chronological log of real collaboration and access events."
        maxWidthClass="max-w-[560px]"
      >
        <div className="p-6 max-h-[65vh] overflow-y-auto space-y-3">
          {fullActivityLoading ? (
            <div className="space-y-3 py-2" aria-busy="true">
              <InlineLoader text="Loading full activity history..." />
              {[1, 2, 3, 4].map((n) => (
                <SkeletonAvatar key={n} />
              ))}
            </div>
          ) : fullActivity.length === 0 ? (
            <div className="py-6 text-center text-[13px] text-[#6F7169]">
              No team activity yet. Activity will appear here when members start collaborating.
            </div>
          ) : (
            fullActivity.map((ev) => (
              <div
                key={ev.id}
                className="flex items-start gap-3 p-3 rounded-[10px] bg-[#FAF6F0] border border-[#EDE6DA]"
              >
                <Avatar name={ev.actor_name} size="xs" />
                <div className="text-[12.5px] min-w-0 flex-1">
                  <div>
                    <span className="font-semibold text-[#242821]">{ev.actor_name}</span>{' '}
                    <span className="text-[#4E5149]">{ev.description}</span>
                  </div>
                  <div className="text-[11px] text-[#8E9087] mt-0.5">
                    {ev.project_name} • {formatEventTime(ev.created_at)}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </Modal>

      <InviteCollaboratorModal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        projects={manageableProjects}
        onSent={() => {
          loadAll();
        }}
      />

      <ConfirmDialog
        open={Boolean(confirmState)}
        onClose={() => {
          if (!confirmBusy) setConfirmState(null);
        }}
        onConfirm={executeConfirmAction}
        title={confirmState?.title || ''}
        description={confirmState?.description || ''}
        confirmLabel={confirmState?.confirmLabel || 'Confirm'}
        danger={confirmState?.danger ?? true}
        busy={confirmBusy}
      />
    </WorkspaceShell>
  );
};
