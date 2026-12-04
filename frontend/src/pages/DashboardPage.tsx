import React, { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Clock,
  Code2,
  Database,
  FolderCode,
  Globe,
  GraduationCap,
  LayoutGrid,
  Lightbulb,
  List as ListIcon,
  Lock,
  Monitor,
  MoreVertical,
  Plus,
  Radio,
  Share2,
  ShoppingBag,
  Terminal,
  Trash2,
  Users,
  Bug,
  Check,
  Mail,
  UserPlus,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLoading } from '../context/LoadingContext';
import { githubApi, projectsApi, teamApi } from '../services/api';
import { isSupabaseConfigured } from '../lib/supabase';
import type {
  ActivityEventItem,
  GitHubConnectionStatus,
  GitHubImportProgressResponse,
  GitHubRepository,
  Invitation,
  Project,
} from '../types';
import { ConfirmDialog } from '../components/common/ConfirmDialog';
import { InviteCollaboratorModal } from '../components/common/InviteCollaboratorModal';
import { WorkspaceShell } from '../components/layout/WorkspaceShell';
import { GitHubIcon } from '../components/common/GitHubIcon';
import { GitHubConnectModal } from '../components/github/GitHubConnectModal';
import { GitHubRepositoriesSection } from '../components/github/GitHubRepositoriesSection';
import {
  Avatar,
  AvatarGroup,
  Modal,
  PrimaryButton,
  SearchInput,
  SecondaryButton,
  StatisticsCard,
  StatusBadge,
} from '../components/common/TerraUI';
import {
  EmptyState,
  ErrorState,
  SkeletonAvatar,
  SkeletonCard,
} from '../components/common/LoadingStates';
import {
  CODESYNC_LOADING_MESSAGES,
  CodeSyncLoader,
} from '../components/common/CodeSyncLoader';
import { CreateProjectModal } from '../components/projects/CreateProjectModal';

function renderProjectIcon(iconKey: string) {
  switch (iconKey) {
    case 'bag':
      return <ShoppingBag size={18} />;
    case 'graduation':
      return <GraduationCap size={18} />;
    case 'monitor':
      return <Monitor size={18} />;
    case 'chart':
      return <BarChart3 size={18} />;
    case 'globe':
      return <Globe size={18} />;
    case 'database':
      return <Database size={18} />;
    case 'terminal':
      return <Terminal size={18} />;
    case 'folder':
      return <FolderCode size={18} />;
    default:
      return <Code2 size={18} />;
  }
}

function formatRelativeTime(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  const mins = Math.max(1, Math.floor(diffMs / 60000));
  if (mins < 60) return `Updated ${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `Updated ${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `Updated ${days}d ago`;
}

export const DashboardPage: React.FC<{ openCreateByDefault?: boolean }> = ({
  openCreateByDefault = false,
}) => {
  const {
    user,
    githubProviderToken,
    clearGitHubProviderToken,
    signInWithGitHub,
  } = useAuth();
  const { isNavigating, startNavigation, finishNavigation } = useLoading();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();

  const [projects, setProjects] = useState<Project[]>([]);
  const [collaboratorCount, setCollaboratorCount] = useState<number>(0);
  const [onlineCount, setOnlineCount] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [navFilter, setNavFilter] = useState<'all' | 'mine' | 'shared' | 'recent'>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'archived' | 'private' | 'shared'>('all');
  const [sortBy, setSortBy] = useState<'recent' | 'name'>('recent');
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid');
  const [createOpen, setCreateOpen] = useState<boolean>(openCreateByDefault);
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [editingProject, setEditingProject] = useState<Project | null>(null);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editVisibility, setEditVisibility] = useState<'private' | 'shared'>('private');
  const [editSaving, setEditSaving] = useState(false);
  const [inviteProject, setInviteProject] = useState<Project | null>(null);
  const [incomingInvites, setIncomingInvites] = useState<Invitation[]>([]);
  const [activityEvents, setActivityEvents] = useState<ActivityEventItem[]>([]);
  const [inviteActionId, setInviteActionId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

  // GitHub integration state
  const [ghConnection, setGhConnection] = useState<GitHubConnectionStatus>({
    connected: false,
    granted_scopes: [],
    private_repo_access: false,
    repository_count: 0,
  });
  const [ghRepos, setGhRepos] = useState<GitHubRepository[]>([]);
  const [ghLoading, setGhLoading] = useState<boolean>(true);
  const [ghSyncing, setGhSyncing] = useState<boolean>(false);
  const [ghConnecting, setGhConnecting] = useState<boolean>(false);
  const [ghModalOpen, setGhModalOpen] = useState<boolean>(false);
  const [importingRepoId, setImportingRepoId] = useState<string | null>(null);
  const [importProgress, setImportProgress] = useState<GitHubImportProgressResponse | null>(null);
  const [ghFeedback, setGhFeedback] = useState<{
    type: 'success' | 'error' | 'info' | 'warning';
    text: string;
  } | null>(null);

  useEffect(() => {
    const f = searchParams.get('filter');
    if (f === 'mine' || f === 'shared' || f === 'recent') {
      setNavFilter(f);
    } else {
      setNavFilter('all');
    }
  }, [searchParams]);

  useEffect(() => {
    if (location.pathname === '/projects/new') {
      setCreateOpen(true);
    }
  }, [location.pathname]);

  const loadGitHubData = async () => {
    setGhLoading(true);
    try {
      const [statusData, repoList] = await Promise.all([
        githubApi.status(),
        githubApi.repositories(),
      ]);
      setGhConnection(statusData);
      setGhRepos(repoList);
    } catch {
      // ignore if endpoint unavailable yet
    } finally {
      setGhLoading(false);
    }
  };

  const loadData = async () => {
    setLoading(true);
    setProjectsError(null);
    try {
      const [projs, teamData, myInvites, actEvents] = await Promise.all([
        projectsApi.list(),
        teamApi.workspace(),
        teamApi.myInvitations().catch(() => [] as Invitation[]),
        teamApi.activity({ limit: 6 }).catch(() => [] as ActivityEventItem[]),
      ]);
      setProjects(projs);
      setCollaboratorCount(teamData.members.length);
      setOnlineCount(
        teamData.members.filter((m) => m.status === 'Online').length
      );
      setIncomingInvites(myInvites.filter((inv) => inv.status === 'pending'));
      setActivityEvents(actEvents);
    } catch (err: any) {
      setProjectsError(
        err?.response?.data?.detail ||
          'Unable to load workspace projects right now.'
      );
    } finally {
      setLoading(false);
      finishNavigation();
    }
  };

  useEffect(() => {
    loadData();
    loadGitHubData();
  }, [user?.id]);

  // Reload synchronized repositories when a fresh in-memory GitHub token arrives
  useEffect(() => {
    if (!githubProviderToken) return;
    let cancelled = false;
    const syncFresh = async () => {
      setGhSyncing(true);
      try {
        const res = await githubApi.sync(githubProviderToken);
        if (!cancelled) {
          setGhConnection(res.connection);
          setGhRepos(res.repositories);
          setGhFeedback({
            type: 'success',
            text: `Synchronized ${res.total_count} repositories from @${res.connection.github_login}.`,
          });
        }
      } catch (err: any) {
        if (!cancelled) {
          const detail = err?.response?.data?.detail || 'GitHub repository synchronization failed.';
          setGhFeedback({
            type: err?.response?.status === 429 ? 'warning' : 'error',
            text: String(detail),
          });
        }
      } finally {
        if (!cancelled) {
          setGhSyncing(false);
        }
      }
    };
    syncFresh();
    return () => {
      cancelled = true;
    };
  }, [githubProviderToken]);

  const isOwnedProject = (p: Project) =>
    p.user_role === 'owner' ||
    p.owner_id === user?.id ||
    Boolean(
      p.owner_supabase_user_id &&
        user?.supabase_user_id &&
        p.owner_supabase_user_id === user.supabase_user_id
    );

  const canInviteCollaborator = (p: Project) =>
    isOwnedProject(p) || p.user_role === 'admin';

  const filteredProjects = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return projects
      .filter((p) => {
        if (navFilter === 'mine' && !isOwnedProject(p)) return false;
        if (navFilter === 'shared' && isOwnedProject(p)) {
          return false;
        }
        if (navFilter === 'recent' && !p.last_accessed_at) {
          return false;
        }
        if (statusFilter === 'active' && p.status !== 'active') return false;
        if (statusFilter === 'archived' && p.status !== 'archived') return false;
        if (statusFilter === 'private' && p.visibility !== 'private') return false;
        if (statusFilter === 'shared' && p.visibility !== 'shared') return false;
        if (!q) return true;
        return (
          p.name.toLowerCase().includes(q) ||
          (p.description || '').toLowerCase().includes(q) ||
          p.programming_language.toLowerCase().includes(q) ||
          (p.github_full_name || '').toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        if (navFilter === 'recent') {
          const at = a.last_accessed_at ? new Date(a.last_accessed_at).getTime() : 0;
          const bt = b.last_accessed_at ? new Date(b.last_accessed_at).getTime() : 0;
          return bt - at;
        }
        return sortBy === 'name'
          ? a.name.localeCompare(b.name)
          : new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
      });
  }, [projects, navFilter, statusFilter, searchQuery, sortBy, user?.id, user?.supabase_user_id]);

  const firstName = (user?.name || user?.username || 'Developer').split(/\s+/)[0];
  const myProjectsCount = projects.filter((p) => isOwnedProject(p)).length;
  const sharedWithMeCount = projects.filter((p) => !isOwnedProject(p)).length;
  const recentProjectsCount = projects.filter((p) => Boolean(p.last_accessed_at)).length;
  const activeProjectsCount = projects.filter((p) => p.status === 'active').length;
  const sharedProjectsCount = projects.filter(
    (p) => p.visibility === 'shared' || !isOwnedProject(p)
  ).length;

  const handleAcceptIncomingInvite = async (inv: Invitation) => {
    setInviteActionId(inv.id);
    try {
      await teamApi.acceptInvitation(inv.id);
      await loadData();
      navigate(`/projects/${inv.project_id}/ide`);
    } catch (err: any) {
      setProjectsError(
        err?.response?.data?.detail || 'Could not accept project invitation.'
      );
    } finally {
      setInviteActionId(null);
    }
  };

  const handleDeclineIncomingInvite = async (inv: Invitation) => {
    setInviteActionId(inv.id);
    try {
      await teamApi.rejectInvitation(inv.id);
      setIncomingInvites((prev) => prev.filter((item) => item.id !== inv.id));
    } catch (err: any) {
      setProjectsError(
        err?.response?.data?.detail || 'Could not reject project invitation.'
      );
    } finally {
      setInviteActionId(null);
    }
  };

  const importedProjectsByGithubId = useMemo(() => {
    const map = new Map<number, Project>();
    projects.forEach((p) => {
      if (p.github_repository_id != null && isOwnedProject(p)) {
        map.set(p.github_repository_id, p);
      }
    });
    return map;
  }, [projects, user?.id, user?.supabase_user_id]);

  const handleOpenGitHubConnect = () => {
    if (!isSupabaseConfigured) {
      setGhFeedback({
        type: 'error',
        text: 'GitHub OAuth requires VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY in frontend/.env.',
      });
      return;
    }
    setGhModalOpen(true);
  };

  const handleConfirmGitHubConnect = async (includePrivateRepos: boolean) => {
    setGhConnecting(true);
    setGhFeedback({ type: 'info', text: 'Redirecting to GitHub for authorization...' });
    try {
      await signInWithGitHub(includePrivateRepos);
    } catch (err: any) {
      setGhFeedback({
        type: 'error',
        text: err?.message || 'Unable to connect to GitHub.',
      });
      setGhConnecting(false);
      setGhModalOpen(false);
    }
  };

  const handleRefreshGitHub = async () => {
    if (!githubProviderToken) {
      setGhModalOpen(true);
      return;
    }
    setGhSyncing(true);
    setGhFeedback(null);
    try {
      const res = await githubApi.refresh(githubProviderToken);
      setGhConnection(res.connection);
      setGhRepos(res.repositories);
      setGhFeedback({
        type: 'success',
        text: `Refreshed ${res.total_count} GitHub repositories (${res.public_count} public, ${res.private_count} private).`,
      });
    } catch (err: any) {
      const detail = err?.response?.data?.detail || 'Failed to refresh GitHub repositories.';
      setGhFeedback({
        type: err?.response?.status === 429 ? 'warning' : 'error',
        text: String(detail),
      });
    } finally {
      setGhSyncing(false);
    }
  };

  const handleDisconnectGitHub = async () => {
    setGhFeedback(null);
    try {
      const statusRes = await githubApi.disconnect();
      clearGitHubProviderToken();
      setGhConnection(statusRes);
      setGhRepos([]);
      setGhFeedback({
        type: 'info',
        text: 'GitHub account disconnected. All existing CodeSync projects and imported files remain preserved.',
      });
    } catch (err: any) {
      setGhFeedback({
        type: 'error',
        text: err?.response?.data?.detail || 'Could not disconnect GitHub account.',
      });
    }
  };

  const handleImportGitHubRepo = async (repo: GitHubRepository) => {
    setImportingRepoId(repo.id);
    setImportProgress({
      job_id: 'pending',
      repository_id: repo.id,
      status: 'running',
      stage: 'connecting',
      step_index: 1,
      total_steps: 6,
      message: 'Connecting to GitHub...',
      total_files: 0,
      processed_files: 0,
      imported_files_count: 0,
      skipped_files_count: 0,
    });
    setGhFeedback({
      type: 'info',
      text: `Importing ${repo.full_name} (${repo.default_branch}) into CodeSync...`,
    });
    try {
      const initialJob = await githubApi.startImportJob(repo.id, githubProviderToken);
      setImportProgress(initialJob);
      let latest = initialJob;

      while (latest.status === 'running') {
        await new Promise((r) => window.setTimeout(r, 450));
        latest = await githubApi.getImportProgress(initialJob.job_id);
        setImportProgress(latest);
      }

      if (latest.status === 'failed' || !latest.result) {
        const errMsg = latest.error || 'Failed to import GitHub repository.';
        setGhFeedback({ type: 'error', text: errMsg });
        await loadData();
        return;
      }

      const result = latest.result;
      setProjects((prev) => [result.project, ...prev]);
      setGhRepos((prev) =>
        prev.map((item) =>
          item.id === repo.id
            ? {
                ...item,
                already_imported: true,
                imported_project_id: result.project.id,
              }
            : item
        )
      );
      setGhFeedback({
        type: 'success',
        text: `Imported ${result.imported_files_count} files successfully from ${repo.full_name}.`,
      });
      navigate(`/projects/${result.project.id}/ide`);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      if (err?.response?.status === 409 && detail?.existing_project_id) {
        setGhFeedback({
          type: 'warning',
          text: `Repository ${repo.full_name} is already imported as "${detail.project_name}".`,
        });
        await loadData();
      } else {
        setGhFeedback({
          type: 'error',
          text:
            typeof detail === 'string'
              ? detail
              : detail?.message || 'Failed to import GitHub repository.',
        });
      }
    } finally {
      setImportingRepoId(null);
      setImportProgress(null);
    }
  };

  const handleToggleArchive = async (p: Project) => {
    setOpenMenuId(null);
    const nextStatus = p.status === 'active' ? 'archived' : 'active';
    const updated = await projectsApi.update(p.id, { status: nextStatus });
    setProjects((prev) => prev.map((x) => (x.id === p.id ? updated : x)));
  };

  const handleOpenEditProject = (p: Project) => {
    setOpenMenuId(null);
    setEditingProject(p);
    setEditName(p.name);
    setEditDesc(p.description || '');
    setEditVisibility(p.visibility);
  };

  const handleSaveEditProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingProject || !editName.trim()) return;
    setEditSaving(true);
    try {
      const updated = await projectsApi.update(editingProject.id, {
        name: editName.trim(),
        description: editDesc.trim(),
        visibility: editVisibility,
      });
      setProjects((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      setEditingProject(null);
    } finally {
      setEditSaving(false);
    }
  };

  const handleDeleteProject = (p: Project) => {
    setOpenMenuId(null);
    setDeleteTarget(p);
  };

  const confirmDeleteProject = async () => {
    if (!deleteTarget) return;
    setDeleteBusy(true);
    try {
      await projectsApi.remove(deleteTarget.id);
      setProjects((prev) => prev.filter((x) => x.id !== deleteTarget.id));
      setDeleteTarget(null);
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <WorkspaceShell
      searchQuery={searchQuery}
      onSearchChange={setSearchQuery}
      activeNav={navFilter === 'all' ? 'dashboard' : navFilter}
      onSelectFilter={(f) => setNavFilter(f)}
      onNotificationEvent={() => {
        void loadData();
      }}
    >
      {/* Welcome Banner */}
      <section className="rounded-[18px] bg-gradient-to-r from-[#F5F1EA] via-[#EFEAE0] to-[#E9ECE6] border border-[#E6DED1] p-6 sm:p-7 flex flex-col md:flex-row md:items-center justify-between gap-5">
        <div className="max-w-[620px]">
          <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#EFEAE0] border border-[#DFD6C5] text-[10.5px] font-semibold tracking-[0.06em] uppercase text-[#5C5E56]">
            <span className="w-2 h-2 rounded-full bg-[#4A7C59]" />
            WORKSPACE SYNCHRONIZED • REAL-TIME CRDT
          </span>
          <h1 className="mt-3 font-serif-editorial text-[32px] sm:text-[38px] font-semibold text-[#242821] leading-tight">
            Welcome back,{' '}
            <span className="italic text-[#4A7C59]">{firstName}!</span>
          </h1>
          <p className="mt-2 text-[14px] text-[#6F7169] leading-relaxed">
            Continue building, collaborate with your team, and manage your
            cloud-native development environments and debugging sessions in real time.
          </p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <PrimaryButton
            type="button"
            onClick={() => setCreateOpen(true)}
            className="px-5 py-2.5 shadow-xs"
          >
            <Plus size={16} />
            <span>Create New Project</span>
          </PrimaryButton>
        </div>
      </section>

      {/* Statistics Cards */}
      <section
        aria-busy={loading || undefined}
        className="mt-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4"
      >
        {loading && projects.length === 0 ? (
          [1, 2, 3, 4, 5].map((n) => (
            <div
              key={n}
              aria-hidden="true"
              className="rounded-[14px] bg-white border border-[#E6DED1] p-4 shadow-(--shadow-card) space-y-3"
            >
              <div className="flex items-center justify-between">
                <div className="h-3 w-24 rounded terra-skeleton" />
                <div className="w-7 h-7 rounded-[8px] terra-skeleton" />
              </div>
              <div className="h-7 w-14 rounded terra-skeleton" />
              <div className="h-2.5 w-28 rounded terra-skeleton" />
            </div>
          ))
        ) : (
          <>
        <StatisticsCard
          label="TOTAL PROJECTS"
          value={String(projects.length).padStart(2, '0')}
          sublabel={`${activeProjectsCount} active`}
          icon={<FolderCode size={17} />}
          progressPercent={Math.min(100, projects.length * 15)}
        />
        <StatisticsCard
          label="ACTIVE PROJECTS"
          value={String(activeProjectsCount).padStart(2, '0')}
          sublabel={
            <StatusBadge tone={activeProjectsCount > 0 ? 'green' : 'neutral'} dot>
              {activeProjectsCount > 0 ? 'Live sync' : 'No active'}
            </StatusBadge>
          }
          icon={<Radio size={17} />}
          progressPercent={
            projects.length
              ? Math.round((activeProjectsCount / projects.length) * 100)
              : 0
          }
        />
        <StatisticsCard
          label="SHARED PROJECTS"
          value={String(sharedProjectsCount).padStart(2, '0')}
          sublabel="With team access"
          icon={<Share2 size={17} />}
          progressPercent={
            projects.length
              ? Math.round((sharedProjectsCount / projects.length) * 100)
              : 0
          }
          progressTone="amber"
        />
        <StatisticsCard
          label="COLLABORATORS"
          value={String(collaboratorCount).padStart(2, '0')}
          sublabel={`Online now: ${onlineCount}`}
          icon={<Users size={17} />}
          footer={
            collaboratorCount > 0 && projects[0]?.collaborators?.length ? (
              <AvatarGroup items={projects[0].collaborators} max={4} />
            ) : undefined
          }
        />
        <StatisticsCard
          label="GITHUB REPOSITORIES"
          value={String(ghRepos.length).padStart(2, '0')}
          sublabel={
            ghConnection.connected
              ? `@${ghConnection.github_login}`
              : 'Not connected'
          }
          icon={<GitHubIcon size={17} />}
          progressPercent={ghConnection.connected && ghRepos.length ? 100 : 0}
        />
          </>
        )}
      </section>

      {projectsError && (
        <ErrorState
          message={projectsError}
          onRetry={() => void loadData()}
          className="mt-4"
        />
      )}

      {/* Main Grid + Right Sidebar */}
      <div className="mt-6 grid grid-cols-1 xl:grid-cols-[1fr_320px] gap-6 items-start">
        <div className="space-y-4">
          {incomingInvites.length > 0 && (
            <div className="rounded-[14px] bg-[#FAF6F0] border border-[#DFD6C5] p-4 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-[13px] font-semibold text-[#242821]">
                  <Mail size={15} className="text-[#4A7C59]" />
                  <span>Pending Project Invitations ({incomingInvites.length})</span>
                </div>
                <span className="text-[11px] text-[#6F7169]">
                  Explicit acceptance required before access is granted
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
                          • Invited as <strong className="capitalize">{inv.assigned_role || inv.role}</strong>
                          {inv.owner_name ? ` by ${inv.owner_name}` : ''}
                          {inv.owner_email ? ` (${inv.owner_email})` : ''}
                        </span>
                      </div>
                      {(inv.project_description || inv.created_at) && (
                        <div className="text-[11px] text-[#6F7169]">
                          {inv.project_description ? `${inv.project_description} • ` : ''}
                          Invited {new Date(inv.created_at).toLocaleDateString()}
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={inviteActionId === inv.id}
                        onClick={() => handleDeclineIncomingInvite(inv)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-[8px] border border-[#E6B8B5] bg-white hover:bg-[#FDECEB] text-[12px] font-medium text-[#9E3530] cursor-pointer"
                      >
                        <X size={13} /> Reject Invitation
                      </button>
                      <button
                        type="button"
                        disabled={inviteActionId === inv.id}
                        onClick={() => handleAcceptIncomingInvite(inv)}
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

          {/* Section Switcher: All / My Projects / Shared With Me */}
          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => setNavFilter('all')}
              className={`px-3.5 py-1.5 rounded-[10px] text-[12.5px] font-medium border transition-colors cursor-pointer ${
                navFilter === 'all'
                  ? 'bg-[#242821] text-white border-[#242821]'
                  : 'bg-white text-[#5C5E56] border-[#E6DED1] hover:bg-[#FAF6F0]'
              }`}
            >
              All ({projects.length})
            </button>
            <button
              type="button"
              onClick={() => setNavFilter('mine')}
              className={`px-3.5 py-1.5 rounded-[10px] text-[12.5px] font-medium border transition-colors cursor-pointer ${
                navFilter === 'mine'
                  ? 'bg-[#4A7C59] text-white border-[#4A7C59]'
                  : 'bg-white text-[#5C5E56] border-[#E6DED1] hover:bg-[#FAF6F0]'
              }`}
            >
              My Projects ({myProjectsCount})
            </button>
            <button
              type="button"
              onClick={() => setNavFilter('shared')}
              className={`px-3.5 py-1.5 rounded-[10px] text-[12.5px] font-medium border transition-colors cursor-pointer ${
                navFilter === 'shared'
                  ? 'bg-[#4A7C59] text-white border-[#4A7C59]'
                  : 'bg-white text-[#5C5E56] border-[#E6DED1] hover:bg-[#FAF6F0]'
              }`}
            >
              Shared With Me ({sharedWithMeCount})
            </button>
            <button
              type="button"
              onClick={() => setNavFilter('recent')}
              className={`px-3.5 py-1.5 rounded-[10px] text-[12.5px] font-medium border transition-colors cursor-pointer ${
                navFilter === 'recent'
                  ? 'bg-[#4A7C59] text-white border-[#4A7C59]'
                  : 'bg-white text-[#5C5E56] border-[#E6DED1] hover:bg-[#FAF6F0]'
              }`}
            >
              Recent Projects ({recentProjectsCount})
            </button>
          </div>

          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <SearchInput
              value={searchQuery}
              onChange={setSearchQuery}
              placeholder="Search by name, tag, or language..."
              className="w-full sm:w-[270px]"
            />

            <div className="flex items-center gap-2.5 flex-wrap">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as any)}
                aria-label="Filter projects"
                className="px-3 py-1.5 rounded-[10px] bg-white border border-[#E6DED1] text-[12.5px] text-[#242821] focus:outline-none focus:border-[#4A7C59]"
              >
                <option value="all">All Projects</option>
                <option value="active">Active</option>
                <option value="archived">Archived</option>
                <option value="private">Private</option>
                <option value="shared">Shared</option>
              </select>

              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as any)}
                aria-label="Sort projects"
                className="px-3 py-1.5 rounded-[10px] bg-white border border-[#E6DED1] text-[12.5px] text-[#242821] focus:outline-none focus:border-[#4A7C59]"
              >
                <option value="recent">Recently Updated</option>
                <option value="name">Name (A–Z)</option>
              </select>

              <div className="inline-flex rounded-[10px] border border-[#E6DED1] bg-white p-0.5">
                <button
                  type="button"
                  onClick={() => setViewMode('grid')}
                  aria-label="Grid view"
                  className={`p-1.5 rounded-[8px] cursor-pointer ${
                    viewMode === 'grid'
                      ? 'bg-[#EFEAE0] text-[#242821]'
                      : 'text-[#6F7169]'
                  }`}
                >
                  <LayoutGrid size={15} />
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode('list')}
                  aria-label="List view"
                  className={`p-1.5 rounded-[8px] cursor-pointer ${
                    viewMode === 'list'
                      ? 'bg-[#EFEAE0] text-[#242821]'
                      : 'text-[#6F7169]'
                  }`}
                >
                  <ListIcon size={15} />
                </button>
              </div>
            </div>
          </div>

          {/* Project Cards */}
          {loading && projects.length === 0 ? (
            <div className="rounded-[16px] bg-white border border-[#E6DED1] overflow-hidden shadow-(--shadow-card)">
              <CodeSyncLoader
                fullscreen={false}
                message={CODESYNC_LOADING_MESSAGES.dashboard}
                subtitle="Syncing your projects, team permissions, and GitHub workspace."
              />
            </div>
          ) : loading ? (
            <div
              role="status"
              aria-label="Loading projects"
              aria-busy="true"
              className="grid grid-cols-1 md:grid-cols-2 gap-4"
            >
              {[1, 2, 3, 4].map((i) => (
                <SkeletonCard key={i} lines={2} />
              ))}
            </div>
          ) : projects.length === 0 ? (
            <EmptyState
              icon={<FolderCode size={24} />}
              title="No projects yet"
              description="Your workspace is ready. Create your first project or connect your GitHub account to explore your repositories."
              action={
                <>
                  <PrimaryButton
                    type="button"
                    onClick={() => setCreateOpen(true)}
                  >
                    <Plus size={15} /> Create New Project
                  </PrimaryButton>
                  <SecondaryButton
                    type="button"
                    onClick={() => {
                      if (ghConnection.connected) {
                        document
                          .getElementById('github-repositories-section')
                          ?.scrollIntoView({ behavior: 'smooth' });
                      } else {
                        handleOpenGitHubConnect();
                      }
                    }}
                  >
                    <GitHubIcon size={15} />{' '}
                    {ghConnection.connected
                      ? 'Explore GitHub Repositories'
                      : 'Connect GitHub'}
                  </SecondaryButton>
                </>
              }
            />
          ) : filteredProjects.length === 0 ? (
            <div className="rounded-[14px] bg-white border border-[#E6DED1] p-10 text-center">
              <div className="text-[15px] font-semibold text-[#242821]">
                {navFilter === 'recent'
                  ? 'No recently opened projects yet'
                  : navFilter === 'shared'
                  ? 'No shared projects yet'
                  : 'No matching projects found'}
              </div>
              <p className="mt-1 text-[13px] text-[#6F7169]">
                {navFilter === 'recent'
                  ? 'Projects appear here automatically once you open them in the IDE or debugger.'
                  : navFilter === 'shared'
                  ? 'Projects where you accept a collaborator invitation will appear under Shared With Me.'
                  : 'Try clearing your search filter or create a new project workspace.'}
              </p>
              {navFilter !== 'shared' && (
                <PrimaryButton
                  type="button"
                  onClick={() => setCreateOpen(true)}
                  className="mt-4"
                >
                  <Plus size={15} /> Create New Project
                </PrimaryButton>
              )}
            </div>
          ) : (
            <div
              className={
                viewMode === 'grid'
                  ? 'grid grid-cols-1 md:grid-cols-2 gap-4'
                  : 'space-y-3'
              }
            >
              {filteredProjects.map((project) => (
                <div
                  key={project.id}
                  onClick={() => {
                    if (isNavigating) return;
                    startNavigation();
                    navigate(`/projects/${project.id}/ide`);
                  }}
                  className="relative group bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) hover:border-[#78A886] transition-all cursor-pointer terra-pressable flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-3">
                        <div className="w-10 h-10 rounded-[11px] bg-[#E8F3EB] text-[#4A7C59] flex items-center justify-center shrink-0">
                          {renderProjectIcon(project.icon)}
                        </div>
                        <div>
                          <h3 className="text-[15.5px] font-semibold text-[#242821] group-hover:text-[#4A7C59] transition-colors leading-snug">
                            {project.name}
                          </h3>
                          <div className="mt-1 flex items-center gap-2 text-[11.5px] text-[#6F7169] flex-wrap">
                            <span className="inline-flex items-center gap-1 capitalize">
                              {project.visibility === 'private' ? (
                                <Lock size={11} />
                              ) : (
                                <Users size={11} />
                              )}
                              {project.visibility}
                            </span>
                            {!isOwnedProject(project) && project.owner_name && (
                              <>
                                <span>•</span>
                                <span>Owner: {project.owner_name}</span>
                              </>
                            )}
                            {project.user_role && (
                              <>
                                <span>•</span>
                                <span className="capitalize font-medium text-[#4A7C59]">
                                  Role: {project.user_role}
                                </span>
                              </>
                            )}
                            <span>•</span>
                            <span>
                              {navFilter === 'recent' && project.last_accessed_at
                                ? `Opened ${formatRelativeTime(project.last_accessed_at).replace('Updated ', '')}`
                                : formatRelativeTime(project.updated_at)}
                            </span>
                          </div>
                        </div>
                      </div>

                      <div
                        className="relative"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          onClick={() =>
                            setOpenMenuId(
                              openMenuId === project.id ? null : project.id
                            )
                          }
                          aria-label={`Actions for ${project.name}`}
                          className="p-1.5 rounded-lg text-[#6F7169] hover:bg-[#F5F1EA] cursor-pointer"
                        >
                          <MoreVertical size={16} />
                        </button>

                        {openMenuId === project.id && (
                          <div className="absolute right-0 mt-1 w-44 bg-white rounded-[12px] border border-[#E6DED1] shadow-lg p-1.5 z-20">
                            <button
                              type="button"
                              onClick={() =>
                                navigate(`/projects/${project.id}/ide`)
                              }
                              className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] hover:bg-[#F5F1EA] cursor-pointer"
                            >
                              <Code2 size={14} /> Open in IDE
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                navigate(`/projects/${project.id}/debug`)
                              }
                              className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] hover:bg-[#F5F1EA] cursor-pointer"
                            >
                              <Bug size={14} /> Open Debugger
                            </button>
                            {canInviteCollaborator(project) && (
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  setInviteProject(project);
                                }}
                                className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] text-[#4A7C59] font-medium hover:bg-[#E8F3EB] cursor-pointer"
                              >
                                <UserPlus size={14} /> Invite Collaborator
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => handleOpenEditProject(project)}
                              className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] hover:bg-[#F5F1EA] cursor-pointer"
                            >
                              <FolderCode size={14} /> Edit Details
                            </button>
                            <button
                              type="button"
                              onClick={() => handleToggleArchive(project)}
                              className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] hover:bg-[#F5F1EA] cursor-pointer"
                            >
                              <Clock size={14} />{' '}
                              {project.status === 'active'
                                ? 'Archive Project'
                                : 'Restore Active'}
                            </button>
                            {isOwnedProject(project) && (
                              <button
                                type="button"
                                onClick={() => handleDeleteProject(project)}
                                className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg text-[12.5px] text-[#C84C45] hover:bg-[#FDECEB] cursor-pointer"
                              >
                                <Trash2 size={14} /> Delete Project
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    </div>

                    <p className="mt-3 text-[13px] text-[#6F7169] line-clamp-2 leading-relaxed">
                      {project.description ||
                        'Real-time collaborative workspace with synchronized debugging.'}
                    </p>
                  </div>

                  <div className="mt-4 pt-3 border-t border-[#F0ECE4] flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <StatusBadge
                        tone={
                          project.programming_language
                            .toLowerCase()
                            .includes('python')
                            ? 'blue'
                            : project.programming_language
                                .toLowerCase()
                                .includes('javascript')
                            ? 'amber'
                            : 'neutral'
                        }
                        dot
                      >
                        {project.programming_language}
                      </StatusBadge>
                      <StatusBadge
                        tone={
                          project.status === 'active' ? 'green' : 'neutral'
                        }
                      >
                        {project.status.toUpperCase()}
                      </StatusBadge>
                      {project.source_type === 'github' && (
                        <StatusBadge tone="neutral">
                          <span className="inline-flex items-center gap-1">
                            <GitHubIcon size={10} /> GitHub
                          </span>
                        </StatusBadge>
                      )}
                    </div>
                    <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                      {canInviteCollaborator(project) && (
                        <button
                          type="button"
                          onClick={() => setInviteProject(project)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[8px] border border-[#E6DED1] bg-[#FAF6F0] hover:bg-[#E8F3EB] hover:border-[#78A886] text-[11.5px] font-medium text-[#2F5B3D] transition-colors cursor-pointer"
                        >
                          <UserPlus size={12} />
                          <span>Invite Collaborator</span>
                        </button>
                      )}
                      <AvatarGroup items={project.collaborators} max={3} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          <GitHubRepositoriesSection
            connection={ghConnection}
            repositories={ghRepos}
            loading={ghLoading}
            syncing={ghSyncing}
            connecting={ghConnecting}
            hasLiveProviderToken={Boolean(githubProviderToken)}
            feedback={ghFeedback}
            onConnect={handleOpenGitHubConnect}
            onRefresh={handleRefreshGitHub}
            onDisconnect={handleDisconnectGitHub}
            onImport={handleImportGitHubRepo}
            onOpenProject={(projectId) => navigate(`/projects/${projectId}/ide`)}
            importingRepoId={importingRepoId}
            importProgress={importProgress}
            importedProjectsByGithubId={importedProjectsByGithubId}
          />

          {/* Pro-tip Banner */}
          <div className="rounded-[14px] bg-[#F5F1EA] border border-[#E6DED1] p-4 flex items-start gap-3">
            <div className="w-8 h-8 rounded-full bg-[#4A7C59] text-white flex items-center justify-center shrink-0">
              <Lightbulb size={15} />
            </div>
            <div>
              <div className="text-[13px] font-semibold text-[#242821]">
                CodeSync Revision-Aware Debugging
              </div>
              <p className="mt-0.5 text-[12.5px] text-[#6F7169]">
                If a collaborator edits shared Python code while your debug
                session is paused, CodeSync keeps your in-memory process intact
                and alerts you to restart on the latest revision when ready.
              </p>
            </div>
          </div>
        </div>

        {/* Right Column: Recent Activity & Workspace Info */}
        <aside className="space-y-5">
          <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card)">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2 font-semibold text-[15px] text-[#242821]">
                <Clock size={16} className="text-[#4A7C59]" />
                <span>Recent Activity</span>
              </div>
              <button
                type="button"
                disabled={isNavigating}
                onClick={() => {
                  if (isNavigating) return;
                  startNavigation();
                  navigate('/workspace/team');
                }}
                className="text-[12px] font-medium text-[#4A7C59] hover:underline cursor-pointer terra-pressable disabled:opacity-60"
              >
                View Team
              </button>
            </div>

            <div className="space-y-3.5" aria-busy={loading || undefined}>
              {loading && activityEvents.length === 0 ? (
                [1, 2, 3].map((n) => <SkeletonAvatar key={n} />)
              ) : activityEvents.length === 0 ? (
                <div className="text-[12.5px] text-[#6F7169] py-4 text-center">
                  No team activity yet. Activity will appear here when members start collaborating.
                </div>
              ) : (
                activityEvents.map((item) => (
                  <div
                    key={item.id}
                    onClick={() => {
                      if (isNavigating) return;
                      startNavigation();
                      navigate(`/projects/${item.project_id}/ide`);
                    }}
                    className="flex items-start gap-2.5 cursor-pointer hover:bg-[#FAF6F0] p-1.5 -mx-1.5 rounded-lg transition-colors terra-pressable"
                  >
                    <Avatar name={item.actor_name} size="xs" />
                    <div className="min-w-0">
                      <div className="text-[12.5px] text-[#242821] leading-snug">
                        <span className="font-semibold">{item.actor_name}</span>{' '}
                        <span className="text-[#4E5149]">{item.description}</span>
                      </div>
                      <div className="text-[11px] text-[#8E9087] mt-0.5">
                        {item.project_name} • {formatRelativeTime(item.created_at).replace('Updated ', '')}
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-semibold text-[14.5px] text-[#242821]">
                <Activity size={15} className="text-[#4A7C59]" />
                <span>Workspace Info</span>
              </div>
              <StatusBadge tone="green" dot>
                Connected
              </StatusBadge>
            </div>

            <div className="space-y-2.5 text-[12.5px]">
              <div className="flex items-center justify-between py-1.5 border-b border-[#F0ECE4]">
                <span className="text-[#6F7169]">Backend API</span>
                <span className="font-mono-code text-[#242821]">FastAPI + PG</span>
              </div>
              <div className="flex items-center justify-between py-1.5 border-b border-[#F0ECE4]">
                <span className="text-[#6F7169]">CRDT Sync</span>
                <span className="font-mono-code text-[#242821]">Yjs WebSocket</span>
              </div>
              <div className="flex items-center justify-between py-1.5">
                <span className="text-[#6F7169]">Debug Runner</span>
                <span className="font-mono-code text-[#242821]">Isolated Python</span>
              </div>
            </div>
          </div>
        </aside>
      </div>

      <CreateProjectModal
        open={createOpen}
        onClose={() => {
          setCreateOpen(false);
          if (location.pathname === '/projects/new') {
            navigate('/dashboard');
          }
        }}
        existingNames={projects.map((p) => p.name)}
        onCreated={(proj) => {
          setProjects((prev) => [proj, ...prev]);
          navigate(`/projects/${proj.id}/ide`);
        }}
      />

      <GitHubConnectModal
        open={ghModalOpen}
        onClose={() => setGhModalOpen(false)}
        onConfirm={handleConfirmGitHubConnect}
        busy={ghConnecting}
      />

      <InviteCollaboratorModal
        open={Boolean(inviteProject)}
        onClose={() => setInviteProject(null)}
        project={inviteProject}
        onSent={() => {
          loadData();
        }}
      />

      <Modal
        open={Boolean(editingProject)}
        onClose={() => setEditingProject(null)}
        title="Edit Project Details"
        subtitle="Update workspace metadata and visibility."
        maxWidthClass="max-w-[460px]"
      >
        <form onSubmit={handleSaveEditProject} className="p-6 space-y-4">
          <div>
            <label className="block text-[12.5px] font-medium mb-1.5">
              Project Name
            </label>
            <input
              type="text"
              required
              maxLength={100}
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
            />
          </div>
          <div>
            <label className="block text-[12.5px] font-medium mb-1.5">
              Description
            </label>
            <textarea
              rows={3}
              value={editDesc}
              onChange={(e) => setEditDesc(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59] resize-none"
            />
          </div>
          <div>
            <label className="block text-[12.5px] font-medium mb-1.5">
              Visibility
            </label>
            <select
              value={editVisibility}
              onChange={(e) => setEditVisibility(e.target.value as 'private' | 'shared')}
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
            >
              <option value="private">Private</option>
              <option value="shared">Shared</option>
            </select>
          </div>
          <div className="flex justify-end gap-2.5 pt-2">
            <SecondaryButton type="button" onClick={() => setEditingProject(null)}>
              Cancel
            </SecondaryButton>
            <PrimaryButton type="submit" disabled={editSaving}>
              {editSaving ? 'Saving...' : 'Save Changes'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => {
          if (!deleteBusy) setDeleteTarget(null);
        }}
        onConfirm={confirmDeleteProject}
        title="Delete Project Permanently"
        description={`Delete "${deleteTarget?.name || 'this project'}" and remove all source files, snapshots, and memberships? This cannot be undone.`}
        confirmLabel="Delete Project"
        danger
        busy={deleteBusy}
      />

      {importingRepoId && (
        <CodeSyncLoader
          overlay
          fullscreen
          message={importProgress?.message || CODESYNC_LOADING_MESSAGES.import}
          subtitle={
            importProgress
              ? `Step ${importProgress.step_index} of ${importProgress.total_steps}${
                  importProgress.total_files > 0
                    ? ` • ${importProgress.processed_files}/${importProgress.total_files} files`
                    : ''
                }`
              : 'Importing repository files into your CodeSync workspace.'
          }
        />
      )}
    </WorkspaceShell>
  );
};
