import React, { useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  Clock,
  FolderOpen,
  Mail,
  MoreVertical,
  ShieldCheck,
  UserPlus,
  Users,
  Radio,
  Trash2,
  Eye,
  Edit3,
} from 'lucide-react';
import { projectsApi, teamApi } from '../services/api';
import type {
  Invitation,
  MemberRole,
  Project,
  TeamMemberAggregate,
} from '../types';
import { WorkspaceShell } from '../components/layout/WorkspaceShell';
import {
  Avatar,
  Modal,
  PrimaryButton,
  SearchInput,
  SecondaryButton,
  StatisticsCard,
  StatusBadge,
} from '../components/common/TerraUI';

export const TeamWorkspacePage: React.FC = () => {
  const [members, setMembers] = useState<TeamMemberAggregate[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [sharedCount, setSharedCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<'all' | MemberRole>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'Online' | 'Away' | 'Offline'>('all');
  const [selectedMember, setSelectedMember] = useState<TeamMemberAggregate | null>(null);

  // Invite modal state
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<MemberRole>('editor');
  const [inviteProjectId, setInviteProjectId] = useState<string>('');
  const [inviteBusy, setInviteBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [teamRes, invRes, projRes] = await Promise.all([
        teamApi.workspace(),
        teamApi.invitations(),
        projectsApi.list(),
      ]);
      setMembers(teamRes.members);
      setSharedCount(teamRes.shared_projects_count);
      setInvitations(invRes);
      setProjects(projRes);
      if (projRes.length > 0 && !inviteProjectId) {
        setInviteProjectId(projRes[0].id);
      }
      if (teamRes.members.length > 0 && !selectedMember) {
        const sarah = teamRes.members.find((m) =>
          m.name.toLowerCase().includes('sarah')
        );
        setSelectedMember(sarah || teamRes.members[0]);
      }
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to load workspace members and invitations.');
    } finally {
      setLoading(false);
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
  const onlineNowCount = members.filter((m) => m.status === 'Online').length;

  const handleSendInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    setInviteBusy(true);
    try {
      await teamApi.createInvitation(
        inviteEmail.trim(),
        inviteRole,
        inviteProjectId || null
      );
      setInviteEmail('');
      setInviteOpen(false);
      setFeedback(`Invitation sent to ${inviteEmail.trim()}.`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to send collaborator invitation.');
    } finally {
      setInviteBusy(false);
    }
  };

  const handleResend = async (id: string) => {
    try {
      await teamApi.resendInvitation(id);
      setFeedback('Invitation resent.');
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to resend invitation.');
    }
  };

  const handleCancel = async (id: string) => {
    try {
      await teamApi.cancelInvitation(id);
      setFeedback('Invitation cancelled.');
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to cancel invitation.');
    }
  };

  const handleChangeMemberRole = async (
    member: TeamMemberAggregate,
    nextRole: MemberRole
  ) => {
    if (!member.projects.length) return;
    try {
      await Promise.all(
        member.projects.map((p) =>
          projectsApi.updateMemberRole(p.project_id, member.user_id, nextRole)
        )
      );
      setFeedback(`Updated role for ${member.name} to ${nextRole}.`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || `Failed to update role for ${member.name}.`);
    }
  };

  const handleRemoveMember = async (member: TeamMemberAggregate) => {
    try {
      await Promise.all(
        member.projects.map((p) =>
          projectsApi.removeMember(p.project_id, member.user_id)
        )
      );
      setSelectedMember(null);
      setFeedback(`Removed ${member.name} from shared projects.`);
      await loadAll();
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || `Failed to remove ${member.name}.`);
    }
  };

  return (
    <WorkspaceShell
      searchQuery={searchQuery}
      onSearchChange={setSearchQuery}
      activeNav="team"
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

        <PrimaryButton type="button" onClick={() => setInviteOpen(true)}>
          <UserPlus size={15} />
          <span>Invite Members</span>
        </PrimaryButton>
      </div>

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
        <div className="mt-4 px-4 py-2.5 rounded-[12px] bg-[#FDECEB] border border-[#F4C7C3] text-[13px] text-[#9E3530] flex items-center justify-between gap-3">
          <span>{errorMsg}</span>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={loadAll}
              className="px-2.5 py-1 rounded bg-white border border-[#F4C7C3] text-[12px] font-medium cursor-pointer"
            >
              Retry
            </button>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="text-[12px] underline cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        </div>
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
          <section className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)">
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
                  {loading ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-[#6F7169]">
                        Loading team directory...
                      </td>
                    </tr>
                  ) : filteredMembers.length === 0 ? (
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
                              <span className="capitalize">{m.role}</span>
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
                            {m.status === 'Online' ? 'Active now' : m.status}
                          </td>
                          <td className="py-3 pl-3 text-right">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedMember(m);
                              }}
                              aria-label={`Inspect ${m.name}`}
                              className="p-1.5 rounded-lg text-[#6F7169] hover:bg-[#EFEAE0] cursor-pointer"
                            >
                              <MoreVertical size={15} />
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Pending Invitations */}
          <section className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2.5">
                <h2 className="font-serif-editorial text-[20px] font-semibold text-[#242821]">
                  Pending Invitations
                </h2>
                <StatusBadge tone="amber">
                  {pendingInvitations.length} Active
                </StatusBadge>
              </div>
              <button
                type="button"
                onClick={() => setInviteOpen(true)}
                className="text-[12.5px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
              >
                Send New →
              </button>
            </div>

            {pendingInvitations.length === 0 ? (
              <div className="py-5 text-center text-[13px] text-[#6F7169]">
                No pending invitations.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-[#EDE6DA] text-[10.5px] font-mono-code uppercase tracking-wider text-[#6F7169]">
                      <th className="py-2 pr-3">Email Address</th>
                      <th className="py-2 px-3">Invited By</th>
                      <th className="py-2 px-3">Assigned Role</th>
                      <th className="py-2 px-3">Status</th>
                      <th className="py-2 pl-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F0ECE4] text-[13px]">
                    {pendingInvitations.map((inv) => (
                      <tr key={inv.id}>
                        <td className="py-3 pr-3 font-medium text-[#242821]">
                          <span className="inline-flex items-center gap-2">
                            <Mail size={14} className="text-[#6F7169]" />
                            {inv.email}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-[#6F7169]">
                          {inv.invited_by_name || 'Workspace Owner'}
                        </td>
                        <td className="py-3 px-3">
                          <StatusBadge tone="neutral">
                            <span className="capitalize">{inv.role}</span>
                          </StatusBadge>
                        </td>
                        <td className="py-3 px-3">
                          <StatusBadge tone="amber">Pending</StatusBadge>
                        </td>
                        <td className="py-3 pl-3 text-right space-x-3">
                          <button
                            type="button"
                            onClick={() => handleResend(inv.id)}
                            className="text-[12px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
                          >
                            Resend
                          </button>
                          <button
                            type="button"
                            onClick={() => handleCancel(inv.id)}
                            className="text-[12px] font-medium text-[#C84C45] hover:underline cursor-pointer"
                          >
                            Cancel
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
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
                    className="flex items-center justify-between px-3 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#EDE6DA] text-[12px]"
                  >
                    <span className="font-medium text-[#242821] truncate">
                      {p.name}
                    </span>
                    <span className="text-[#6F7169] capitalize shrink-0 ml-2">
                      {p.role === 'viewer' ? 'Read Only' : 'Read/Write'}
                    </span>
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
                <button
                  type="button"
                  onClick={() => handleRemoveMember(selectedMember)}
                  className="w-full py-2 px-3 rounded-[10px] text-[12.5px] font-medium text-[#C84C45] hover:bg-[#FDECEB] flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
                >
                  <Trash2 size={14} /> Remove Member
                </button>
              </div>
            </div>
          )}

          {/* Team Activity */}
          <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)">
            <div className="flex items-center justify-between mb-3.5">
              <span className="text-[14px] font-semibold text-[#242821] inline-flex items-center gap-2">
                <Clock size={15} className="text-[#4A7C59]" />
                Team Activity
              </span>
            </div>
            <div className="space-y-3">
              {members.slice(0, 5).map((m) => (
                <div key={m.user_id} className="flex items-start gap-2.5">
                  <Avatar name={m.name} size="xs" />
                  <div className="text-[12px]">
                    <span className="font-semibold text-[#242821]">{m.name}</span>{' '}
                    <span className="text-[#6F7169]">
                      collaborates on {m.projects[0]?.name || 'workspace'}
                    </span>
                    <div className="text-[11px] text-[#8E9087] mt-0.5 capitalize">
                      {m.role} • {m.status}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </aside>
      </div>

      {/* Invite Member Modal */}
      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite Team Member"
        subtitle="Send a workspace or project invitation by email."
        maxWidthClass="max-w-[460px]"
      >
        <form onSubmit={handleSendInvite} className="p-6 space-y-4">
          <div>
            <label className="block text-[12.5px] font-medium mb-1.5">
              Email Address
            </label>
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="developer@example.com"
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
            />
          </div>
          <div>
            <label className="block text-[12.5px] font-medium mb-1.5">
              Project
            </label>
            <select
              value={inviteProjectId}
              onChange={(e) => setInviteProjectId(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[12.5px] font-medium mb-1.5">
              Assigned Role
            </label>
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as MemberRole)}
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
            >
              <option value="editor">Editor (Read/Write &amp; Debug)</option>
              <option value="admin">Admin (Manage Members)</option>
              <option value="viewer">Viewer (Read-Only)</option>
            </select>
          </div>
          <div className="flex justify-end gap-2.5 pt-2">
            <SecondaryButton type="button" onClick={() => setInviteOpen(false)}>
              Cancel
            </SecondaryButton>
            <PrimaryButton type="submit" disabled={inviteBusy}>
              {inviteBusy ? 'Sending...' : 'Send Invitation'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>
    </WorkspaceShell>
  );
};
