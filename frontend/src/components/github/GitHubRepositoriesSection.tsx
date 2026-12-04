import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FolderGit2,
  GitBranch,
  GitFork,
  Globe,
  Lock,
  RefreshCw,
  Star,
  Unlink,
  Download,
  ArrowUpRight,
} from 'lucide-react';
import { GitHubIcon } from '../common/GitHubIcon';
import type {
  GitHubConnectionStatus,
  GitHubImportProgressResponse,
  GitHubRepository,
  Project,
} from '../../types';
import {
  PrimaryButton,
  SearchInput,
  SecondaryButton,
  StatusBadge,
} from '../common/TerraUI';
import { EmptyState, GitHubLoading } from '../common/LoadingStates';
import { CodeSyncInlineLoader } from '../common/CodeSyncInlineLoader';

interface GitHubRepositoriesSectionProps {
  connection: GitHubConnectionStatus;
  repositories: GitHubRepository[];
  loading: boolean;
  syncing: boolean;
  connecting: boolean;
  hasLiveProviderToken: boolean;
  feedback: { type: 'success' | 'error' | 'info' | 'warning'; text: string } | null;
  onConnect: () => void;
  onRefresh: () => void;
  onDisconnect: () => void;
  onImport: (repo: GitHubRepository) => Promise<void>;
  onOpenProject: (projectId: string) => void;
  importingRepoId: string | null;
  importProgress?: GitHubImportProgressResponse | null;
  importedProjectsByGithubId: Map<number, Project>;
}

function formatRepoTime(iso?: string | null): string {
  if (!iso) return 'Unknown update time';
  const diffMs = Date.now() - new Date(iso).getTime();
  const mins = Math.max(1, Math.floor(diffMs / 60000));
  if (mins < 60) return `Updated ${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `Updated ${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 30) return `Updated ${days}d ago`;
  return `Updated ${new Date(iso).toLocaleDateString()}`;
}

export const GitHubRepositoriesSection: React.FC<
  GitHubRepositoriesSectionProps
> = ({
  connection,
  repositories,
  loading,
  syncing,
  connecting,
  hasLiveProviderToken,
  feedback,
  onConnect,
  onRefresh,
  onDisconnect,
  onImport,
  onOpenProject,
  importingRepoId,
  importProgress = null,
  importedProjectsByGithubId,
}) => {
  const [repoSearch, setRepoSearch] = useState('');
  const [visibilityFilter, setVisibilityFilter] = useState<
    'all' | 'public' | 'private' | 'recent'
  >('all');
  const [languageFilter, setLanguageFilter] = useState<string>('all');
  const [affiliationFilter, setAffiliationFilter] = useState<
    'owner' | 'all' | 'shared'
  >('owner');
  const [sortBy, setSortBy] = useState<'updated' | 'name'>('updated');
  const [recentCutoffMs] = useState<number>(
    () => Date.now() - 30 * 24 * 60 * 60 * 1000
  );

  const availableLanguages = useMemo(() => {
    const set = new Set<string>();
    repositories.forEach((r) => {
      if (r.language) set.add(r.language);
    });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [repositories]);

  const ownerRepoCount = useMemo(
    () => repositories.filter((r) => r.relationship_type === 'owner').length,
    [repositories]
  );
  const sharedRepoCount = repositories.length - ownerRepoCount;

  const filteredRepos = useMemo(() => {
    const q = repoSearch.trim().toLowerCase();

    return repositories
      .filter((r) => {
        if (affiliationFilter === 'owner' && r.relationship_type !== 'owner') {
          return false;
        }
        if (affiliationFilter === 'shared' && r.relationship_type === 'owner') {
          return false;
        }
        if (visibilityFilter === 'public' && r.is_private) return false;
        if (visibilityFilter === 'private' && !r.is_private) return false;
        if (visibilityFilter === 'recent') {
          const ts = new Date(r.pushed_at || r.updated_at || r.last_synced_at).getTime();
          if (ts < recentCutoffMs) return false;
        }
        if (
          languageFilter !== 'all' &&
          (r.language || '').toLowerCase() !== languageFilter.toLowerCase()
        ) {
          return false;
        }
        if (!q) return true;
        return (
          r.repository_name.toLowerCase().includes(q) ||
          r.full_name.toLowerCase().includes(q) ||
          (r.description || '').toLowerCase().includes(q) ||
          (r.language || '').toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        if (sortBy === 'name') {
          return a.repository_name.localeCompare(b.repository_name);
        }
        const tA = new Date(a.pushed_at || a.updated_at || a.last_synced_at).getTime();
        const tB = new Date(b.pushed_at || b.updated_at || b.last_synced_at).getTime();
        return tB - tA;
      });
  }, [
    repositories,
    repoSearch,
    visibilityFilter,
    languageFilter,
    affiliationFilter,
    sortBy,
    recentCutoffMs,
  ]);

  return (
    <section
      id="github-repositories-section"
      className="mt-6 bg-white rounded-[16px] border border-[#E6DED1] p-5 sm:p-6 shadow-(--shadow-card) space-y-4"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[#EDE6DA]">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-[11px] bg-[#EFEAE0] text-[#242821] flex items-center justify-center shrink-0">
            <GitHubIcon size={20} />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-[17px] font-semibold text-[#242821]">
                My GitHub Repositories
              </h2>
              {connection.connected ? (
                <StatusBadge tone="green" dot>
                  @{connection.github_login}
                </StatusBadge>
              ) : (
                <StatusBadge tone="neutral">Disconnected</StatusBadge>
              )}
              {connection.connected && (
                <StatusBadge
                  tone={connection.private_repo_access ? 'amber' : 'neutral'}
                >
                  {connection.private_repo_access
                    ? 'Public + Private Access'
                    : 'Public Repos Only'}
                </StatusBadge>
              )}
            </div>
            <p className="mt-0.5 text-[12.5px] text-[#6F7169]">
              {connection.connected
                ? connection.last_synced_at
                  ? `Last synchronized ${formatRepoTime(connection.last_synced_at).replace('Updated ', '')} • ${repositories.length} synced repositories`
                  : `${repositories.length} repositories synced from your verified GitHub account`
                : 'Connect your GitHub account to browse and selectively import repositories into CodeSync.'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {connection.connected ? (
            <>
              <SecondaryButton
                type="button"
                onClick={hasLiveProviderToken ? onRefresh : onConnect}
                loading={syncing}
                loadingText="Fetching repositories..."
                disabled={connecting}
                className="text-[12.5px] py-1.5"
              >
                <RefreshCw size={14} />
                <span>
                  {hasLiveProviderToken
                    ? 'Refresh Repositories'
                    : 'Reconnect GitHub to Refresh'}
                </span>
              </SecondaryButton>

              <button
                type="button"
                onClick={onDisconnect}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[10px] border border-[#F4C7C3] bg-[#FDECEB]/60 text-[#B33A34] text-[12.5px] font-medium hover:bg-[#FDECEB] terra-pressable cursor-pointer"
              >
                <Unlink size={14} />
                <span>Disconnect</span>
              </button>
            </>
          ) : (
            <PrimaryButton
              type="button"
              onClick={onConnect}
              loading={connecting}
              loadingText="Connecting to GitHub..."
              className="text-[12.5px] py-1.5"
            >
              <GitHubIcon size={14} />
              <span>Connect GitHub</span>
            </PrimaryButton>
          )}
        </div>
      </div>

      {/* Feedback Banner */}
      {feedback && (
        <div
          className={`p-3 rounded-[10px] border text-[12.5px] flex items-start gap-2.5 ${
            feedback.type === 'success'
              ? 'bg-[#E5F3E9] border-[#CBEAD2] text-[#2F6340]'
              : feedback.type === 'error'
              ? 'bg-[#FDECEB] border-[#F4C7C3] text-[#B33A34]'
              : feedback.type === 'warning'
              ? 'bg-[#FCF4E1] border-[#EAD7A7] text-[#8E6826]'
              : 'bg-[#F5F1EA] border-[#E6DED1] text-[#4E5149]'
          }`}
        >
          {feedback.type === 'success' ? (
            <CheckCircle2 size={15} className="shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle size={15} className="shrink-0 mt-0.5" />
          )}
          <span>{feedback.text}</span>
        </div>
      )}

      {/* Least-Privilege Private Repo Notice */}
      {connection.connected && !connection.private_repo_access && (
        <div className="p-3.5 rounded-[12px] bg-[#FCF4E1] border border-[#EAD7A7] flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-[#8E6826]">
          <div className="flex items-start gap-2.5">
            <Lock size={15} className="shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold">Private repository access not granted.</span>{' '}
              Showing public repositories only. Grant private repository access if
              you want CodeSync to list and import private repositories.
            </div>
          </div>
          <SecondaryButton
            type="button"
            onClick={onConnect}
            className="text-[12px] py-1 px-3 border-[#EAD7A7]"
          >
            Grant Private Access
          </SecondaryButton>
        </div>
      )}

      {/* Connected Filter Toolbar */}
      {connection.connected && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-1.5 flex-wrap">
              {(
                [
                  { id: 'all', label: 'All Repositories' },
                  { id: 'public', label: 'Public' },
                  { id: 'private', label: 'Private' },
                  { id: 'recent', label: 'Recently Updated' },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setVisibilityFilter(tab.id)}
                  className={`px-3 py-1.5 rounded-[9px] text-[12px] font-medium transition-colors cursor-pointer ${
                    visibilityFilter === tab.id
                      ? 'bg-[#4A7C59] text-white'
                      : 'bg-[#FAF6F0] text-[#5C5E56] border border-[#E6DED1] hover:bg-[#EFEAE0]'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <SearchInput
                value={repoSearch}
                onChange={setRepoSearch}
                placeholder="Search repositories..."
                className="w-full sm:w-[210px]"
              />

              <select
                value={affiliationFilter}
                onChange={(e) => setAffiliationFilter(e.target.value as any)}
                aria-label="Repository affiliation"
                className="px-3 py-1.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12px] text-[#242821] focus:outline-none focus:border-[#4A7C59]"
              >
                <option value="owner">Owned by Me ({ownerRepoCount})</option>
                <option value="shared">
                  Collaborator &amp; Org ({sharedRepoCount})
                </option>
                <option value="all">
                  All Accessible ({repositories.length})
                </option>
              </select>

              <select
                value={languageFilter}
                onChange={(e) => setLanguageFilter(e.target.value)}
                aria-label="Filter by programming language"
                className="px-3 py-1.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12px] text-[#242821] focus:outline-none focus:border-[#4A7C59]"
              >
                <option value="all">All Languages</option>
                {availableLanguages.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </select>

              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as any)}
                aria-label="Sort repositories"
                className="px-3 py-1.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12px] text-[#242821] focus:outline-none focus:border-[#4A7C59]"
              >
                <option value="updated">Sort: Last Updated</option>
                <option value="name">Sort: Name (A–Z)</option>
              </select>
            </div>
          </div>
        </div>
      )}

      {/* Repository Import Inline Feedback */}
      {importingRepoId && (
        <div className="p-3.5 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] space-y-2">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <CodeSyncInlineLoader
              message={importProgress?.message || 'Importing repository...'}
            />
            {importProgress && (
              <span className="font-mono-code text-[11px] text-[#4E5149]">
                Step {importProgress.step_index}/{importProgress.total_steps}
                {importProgress.total_files > 0
                  ? ` (${importProgress.processed_files}/${importProgress.total_files} files)`
                  : ''}
              </span>
            )}
          </div>
          {importProgress && (
            <div className="h-1.5 w-full rounded-full bg-[#E6DED1] overflow-hidden">
              <div
                className="h-full bg-[#4A7C59] transition-all duration-300"
                style={{
                  width: `${Math.min(
                    100,
                    Math.round((importProgress.step_index / importProgress.total_steps) * 100)
                  )}%`,
                }}
              />
            </div>
          )}
        </div>
      )}

      {/* Repository List States */}
      {loading || syncing ? (
        <GitHubLoading
          message={
            syncing
              ? 'Synchronizing shared documents...'
              : 'Fetching your repositories...'
          }
        />
      ) : !connection.connected ? (
        <EmptyState
          icon={<FolderGit2 size={20} />}
          title="GitHub account not connected"
          description="Sign in with GitHub or authorize repository access to automatically fetch and selectively import your repositories into CodeSync."
          action={
            <PrimaryButton
              type="button"
              onClick={onConnect}
              loading={connecting}
              loadingText="Connecting..."
              className="text-[12.5px]"
            >
              <GitHubIcon size={14} /> Connect GitHub
            </PrimaryButton>
          }
        />
      ) : filteredRepos.length === 0 ? (
        <div className="rounded-[14px] bg-[#FAF6F0] border border-[#E6DED1] p-8 text-center">
          <div className="text-[14px] font-semibold text-[#242821]">
            {repositories.length === 0
              ? 'No GitHub repositories found'
              : 'No repositories match the current filters'}
          </div>
          <p className="mt-1 text-[12.5px] text-[#6F7169]">
            {repositories.length === 0
              ? 'Your GitHub account returned 0 accessible repositories for the granted permissions.'
              : affiliationFilter === 'owner' && sharedRepoCount > 0
              ? `Try switching affiliation filter to All Accessible (${repositories.length}) or Collaborator & Org (${sharedRepoCount}).`
              : 'Try clearing the search query or language filter.'}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredRepos.map((repo) => {
            const linkedProject = importedProjectsByGithubId.get(
              repo.github_repository_id
            );
            const alreadyImported = Boolean(
              linkedProject || repo.already_imported
            );
            const targetProjectId =
              linkedProject?.id || repo.imported_project_id;
            const isImporting = importingRepoId === repo.id;

            return (
              <div
                key={repo.id}
                className="rounded-[14px] bg-[#FAF6F0]/60 border border-[#E6DED1] hover:border-[#78A886] p-4 flex flex-col justify-between transition-colors"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[14.5px] font-semibold text-[#242821] truncate">
                          {repo.repository_name}
                        </span>
                        <StatusBadge
                          tone={repo.is_private ? 'amber' : 'green'}
                        >
                          {repo.is_private ? (
                            <span className="inline-flex items-center gap-1">
                              <Lock size={10} /> Private
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1">
                              <Globe size={10} /> Public
                            </span>
                          )}
                        </StatusBadge>
                        {repo.relationship_type !== 'owner' && (
                          <StatusBadge tone="blue">
                            {repo.relationship_type === 'organization_member'
                              ? 'Organization'
                              : 'Collaborator'}
                          </StatusBadge>
                        )}
                      </div>
                      <div className="mt-0.5 text-[11.5px] text-[#6F7169] font-mono-code truncate">
                        {repo.github_owner} / {repo.repository_name}
                      </div>
                    </div>

                    <a
                      href={repo.html_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#4A7C59] hover:underline shrink-0"
                    >
                      <span>Open on GitHub</span>
                      <ExternalLink size={12} />
                    </a>
                  </div>

                  <p className="mt-2.5 text-[12.5px] text-[#5C5E56] line-clamp-2 min-h-[36px]">
                    {repo.description || 'No description provided on GitHub.'}
                  </p>
                </div>

                <div className="mt-3 pt-3 border-t border-[#E6DED1] space-y-2.5">
                  <div className="flex items-center justify-between flex-wrap gap-2 text-[11.5px] text-[#6F7169]">
                    <div className="flex items-center gap-3 flex-wrap">
                      {repo.language && (
                        <StatusBadge tone="neutral">{repo.language}</StatusBadge>
                      )}
                      <span className="inline-flex items-center gap-1">
                        <Star size={12} /> {repo.stargazers_count}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <GitFork size={12} /> {repo.forks_count}
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono-code">
                        <GitBranch size={12} /> {repo.default_branch}
                      </span>
                    </div>
                    <span>
                      {formatRepoTime(
                        repo.pushed_at || repo.updated_at || repo.last_synced_at
                      )}
                    </span>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    {alreadyImported && targetProjectId ? (
                      <>
                        <StatusBadge tone="green" dot>
                          Already imported
                        </StatusBadge>
                        <SecondaryButton
                          type="button"
                          onClick={() => onOpenProject(targetProjectId)}
                          className="text-[12px] py-1 px-3"
                        >
                          <span>Open in CodeSync</span>
                          <ArrowUpRight size={13} />
                        </SecondaryButton>
                      </>
                    ) : (
                      <>
                        <span className="text-[11px] text-[#8E9087]">
                          Imports default branch ({repo.default_branch})
                        </span>
                        <PrimaryButton
                          type="button"
                          loading={isImporting}
                          loadingText="Importing..."
                          onClick={() => onImport(repo)}
                          className="text-[12px] py-1.5 px-3"
                        >
                          <Download size={13} />
                          <span>Import to CodeSync</span>
                        </PrimaryButton>
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};
