import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowDownToLine,
  ArrowUpFromLine,
  CheckCircle2,
  Eye,
  GitBranch,
  GitCommitHorizontal,
  Link2,
  Lock,
  Minus,
  Plus,
  RefreshCw,
  Unlink,
} from 'lucide-react';
import { githubApi } from '../../services/api';
import type {
  GitHubBranch,
  GitHubRepository,
  GitStatusFile,
  GitStatusResponse,
  Project,
} from '../../types';
import { GitHubIcon } from '../common/GitHubIcon';
import { Modal, PrimaryButton, SecondaryButton } from '../common/TerraUI';

interface GitSourceControlPanelProps {
  project: Project;
  isOwner: boolean;
  onProjectUpdated?: () => Promise<void> | void;
  onFilesChanged?: () => Promise<void> | void;
  onStatusSummary?: (changedCount: number, branch: string | null) => void;
}

const BADGE_MAP: Record<string, { label: string; cls: string }> = {
  modified: { label: 'M', cls: 'bg-[#FCF4E1] text-[#8D6826] border-[#EBD6A7]' },
  added: { label: 'A', cls: 'bg-[#E5F3E9] text-[#2F6340] border-[#CBEAD2]' },
  untracked: { label: 'U', cls: 'bg-[#E5F3E9] text-[#2F6340] border-[#CBEAD2]' },
  deleted: { label: 'D', cls: 'bg-[#FDECEB] text-[#C84C45] border-[#F4C7C3]' },
  conflicted: { label: '!', cls: 'bg-[#FDECEB] text-[#C84C45] border-[#C84C45]' },
  renamed: { label: 'R', cls: 'bg-[#EBF1F8] text-[#1B365D] border-[#CBD5E1]' },
};

export const GitSourceControlPanel: React.FC<GitSourceControlPanelProps> = ({
  project,
  isOwner,
  onProjectUpdated,
  onFilesChanged,
  onStatusSummary,
}) => {
  const [gitStatus, setGitStatus] = useState<GitStatusResponse | null>(null);
  const [branches, setBranches] = useState<GitHubBranch[]>([]);
  const [repos, setRepos] = useState<GitHubRepository[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState('');
  const [remoteBranches, setRemoteBranches] = useState<GitHubBranch[]>([]);
  const [selectedBranch, setSelectedBranch] = useState('main');
  const [importOnLink, setImportOnLink] = useState(false);

  const [commitMessage, setCommitMessage] = useState('');
  const [newBranchName, setNewBranchName] = useState('');
  const [showNewBranch, setShowNewBranch] = useState(false);

  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [diffModal, setDiffModal] = useState<{ path: string; staged: boolean; diff: string } | null>(null);
  const onStatusSummaryRef = useRef(onStatusSummary);
  useEffect(() => {
    onStatusSummaryRef.current = onStatusSummary;
  }, [onStatusSummary]);

  const refreshGitState = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [st, br] = await Promise.all([
        githubApi.gitStatus(project.id),
        githubApi.gitBranches(project.id),
      ]);
      setGitStatus(st);
      setBranches(br);
      onStatusSummaryRef.current?.(st.files.length, st.branch || null);
      if (!st.linked) {
        try {
          const synced = await githubApi.repositories();
          setRepos(synced);
          if (synced.length > 0) {
            setSelectedRepoId((prev) => prev || synced[0].id);
            setSelectedBranch((prev) => prev || synced[0].default_branch || 'main');
          }
        } catch {
          // User may not have connected GitHub yet
        }
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load Git status.');
    } finally {
      setLoading(false);
    }
  }, [project.id]);

  useEffect(() => {
    void refreshGitState();
  }, [refreshGitState]);

  useEffect(() => {
    const repo = repos.find((r) => r.id === selectedRepoId);
    if (!repo) return;
    setSelectedBranch(repo.default_branch || 'main');
    void githubApi
      .branches(repo.github_owner, repo.repository_name)
      .then((list) => setRemoteBranches(list))
      .catch(() => setRemoteBranches([]));
  }, [selectedRepoId, repos]);

  const stagedFiles = useMemo(
    () => (gitStatus?.files || []).filter((f) => f.staged),
    [gitStatus]
  );
  const unstagedFiles = useMemo(
    () => (gitStatus?.files || []).filter((f) => !f.staged),
    [gitStatus]
  );

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusyAction(label);
    setError(null);
    setFeedback(null);
    try {
      await fn();
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || `${label} failed.`);
    } finally {
      setBusyAction(null);
    }
  };

  const handleLinkRepo = () =>
    runAction('Linking repository', async () => {
      if (!isOwner) {
        setError('Only the Project Owner can commit and push changes to GitHub.');
        return;
      }
      if (!selectedRepoId) return;
      await githubApi.linkProject(project.id, {
        repository_id: selectedRepoId,
        branch: selectedBranch,
        import_files: importOnLink,
      });
      setFeedback(`Linked to GitHub (${selectedBranch}).`);
      await onProjectUpdated?.();
      if (importOnLink) await onFilesChanged?.();
      await refreshGitState();
    });

  const handleUnlinkRepo = () =>
    runAction('Disconnecting repository', async () => {
      if (!isOwner) {
        setError('Only the Project Owner can commit and push changes to GitHub.');
        return;
      }
      await githubApi.unlinkProject(project.id);
      setFeedback('Disconnected GitHub repository from this project.');
      await onProjectUpdated?.();
      await refreshGitState();
    });

  const handleStage = (paths: string[]) =>
    runAction('Staging', async () => {
      const st = await githubApi.gitStage(project.id, paths);
      setGitStatus(st);
      onStatusSummary?.(st.files.length, st.branch || null);
    });

  const handleUnstage = (paths: string[]) =>
    runAction('Unstaging', async () => {
      const st = await githubApi.gitUnstage(project.id, paths);
      setGitStatus(st);
      onStatusSummary?.(st.files.length, st.branch || null);
    });

  const handleViewDiff = (file: GitStatusFile) =>
    runAction('Loading diff', async () => {
      const res = await githubApi.gitDiff(project.id, file.path, file.staged);
      setDiffModal({ path: res.path, staged: res.staged, diff: res.diff || '(No textual differences)' });
    });

  const handleCommit = () =>
    runAction('Committing', async () => {
      const msg = commitMessage.trim();
      if (!msg) return;
      const res = await githubApi.gitCommit(project.id, msg);
      setCommitMessage('');
      setFeedback(`Committed ${res.committed_files_count} file(s) as ${res.commit_sha} by ${res.author_name}.`);
      await refreshGitState();
    });

  const handlePush = () =>
    runAction('Pushing', async () => {
      const res = await githubApi.gitPush(project.id);
      if (!res.pushed) {
        setError(res.summary || 'Push was rejected by GitHub. Pull latest changes first.');
      } else {
        setFeedback(res.summary);
      }
      await refreshGitState();
    });

  const handlePull = () =>
    runAction('Pulling', async () => {
      const res = await githubApi.gitPull(project.id);
      if (res.has_conflicts) {
        setError(`Merge conflicts detected in: ${res.conflict_files.join(', ')}`);
      } else {
        setFeedback(`${res.summary} (${res.updated_files_count} file(s) synced to IDE).`);
      }
      await onFilesChanged?.();
      await refreshGitState();
    });

  const handleFetch = () =>
    runAction('Fetching', async () => {
      const st = await githubApi.gitFetch(project.id);
      setGitStatus(st);
      setFeedback('Fetched remote updates from GitHub.');
    });

  const handleCreateBranch = () =>
    runAction('Creating branch', async () => {
      const name = newBranchName.trim();
      if (!name) return;
      await githubApi.gitCreateBranch(project.id, name, true);
      setNewBranchName('');
      setShowNewBranch(false);
      setFeedback(`Created and switched to branch '${name}'.`);
      await onProjectUpdated?.();
      await refreshGitState();
    });

  const handleCheckout = (branch: string) =>
    runAction('Switching branch', async () => {
      await githubApi.gitCheckout(project.id, branch);
      setFeedback(`Switched to branch '${branch}'.`);
      await onProjectUpdated?.();
      await onFilesChanged?.();
      await refreshGitState();
    });

  const renderFileRow = (file: GitStatusFile, isStaged: boolean) => {
    const badge = BADGE_MAP[file.status] || BADGE_MAP.modified;
    return (
      <div
        key={`${isStaged ? 's' : 'u'}-${file.path}`}
        className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-[8px] hover:bg-[#FAF6F0] text-[12px] group"
      >
        <div className="flex items-center gap-2 min-w-0">
          <span className={`px-1.5 py-0.2 rounded text-[10px] font-mono-code border shrink-0 ${badge.cls}`}>
            {badge.label}
          </span>
          <span className="font-mono-code text-[#242821] truncate" title={file.path}>
            {file.path}
          </span>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => void handleViewDiff(file)}
            title="View Diff"
            className="p-1 rounded hover:bg-[#EDE6DA] text-[#6F7169] hover:text-[#242821] cursor-pointer"
          >
            <Eye size={13} />
          </button>
          {isOwner && (
            <button
              type="button"
              onClick={() => void (isStaged ? handleUnstage([file.path]) : handleStage([file.path]))}
              disabled={Boolean(busyAction)}
              title={isStaged ? 'Unstage' : 'Stage'}
              className="p-1 rounded hover:bg-[#EDE6DA] text-[#4A7C59] cursor-pointer"
            >
              {isStaged ? <Minus size={13} /> : <Plus size={13} />}
            </button>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="flex flex-col h-full overflow-y-auto p-3.5 space-y-3.5 text-[12.5px]">
      {/* Header & Refresh */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <GitHubIcon size={15} className="text-[#242821] shrink-0" />
          <span className="font-semibold text-[#242821] truncate">
            {gitStatus?.repository_full_name || 'Source Control (Git)'}
          </span>
        </div>
        <button
          type="button"
          onClick={() => void refreshGitState()}
          disabled={loading || Boolean(busyAction)}
          title="Refresh Git Status"
          className="p-1.5 rounded-[8px] border border-[#E6DED1] hover:bg-[#FAF6F0] text-[#6F7169] cursor-pointer"
        >
          <RefreshCw size={13} className={loading || busyAction ? 'animate-spin' : ''} />
        </button>
      </div>

      {/* Feedback & Errors */}
      {feedback && (
        <div className="p-2.5 rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] text-[#2F6340] text-[12px] flex items-start gap-2">
          <CheckCircle2 size={14} className="shrink-0 mt-0.5" />
          <span>{feedback}</span>
        </div>
      )}
      {error && (
        <div className="p-2.5 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[#C84C45] text-[12px] flex items-start gap-2">
          <AlertTriangle size={14} className="shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Owner-Only Restriction Banner for Collaborators */}
      {!isOwner && (
        <div className="p-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[#5C5E56] text-[12px] flex items-start gap-2">
          <Lock size={14} className="shrink-0 mt-0.5 text-[#8D6826]" />
          <span>Only the Project Owner can commit and push changes to GitHub.</span>
        </div>
      )}

      {/* Collaborator Active Warning */}
      {gitStatus?.warning && (
        <div className="p-2.5 rounded-[10px] bg-[#FCF4E1] border border-[#EBD6A7] text-[#8D6826] text-[12px] flex items-start gap-2">
          <AlertTriangle size={14} className="shrink-0 mt-0.5" />
          <span>{gitStatus.warning}</span>
        </div>
      )}

      {/* Recent Contributors Attribution */}
      {gitStatus?.recent_contributors && gitStatus.recent_contributors.length > 0 && (
        <div className="px-2.5 py-1.5 rounded-[8px] bg-[#FAF6F0] border border-[#EDE6DA] text-[11.5px] text-[#6F7169]">
          <span className="font-medium text-[#242821]">Contributors: </span>
          {gitStatus.recent_contributors.join(', ')}
        </div>
      )}

      {/* Link GitHub Repository Card if Unlinked */}
      {!loading && !gitStatus?.linked && (
        <div className="p-3 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] space-y-2.5">
          <div className="flex items-center gap-1.5 font-semibold text-[#242821]">
            <Link2 size={14} className="text-[#4A7C59]" />
            <span>Link GitHub Repository</span>
          </div>
          {repos.length === 0 ? (
            <p className="text-[12px] text-[#6F7169]">
              Connect your GitHub account in{' '}
              <Link to="/settings?tab=integrations" className="text-[#4A7C59] underline font-medium">
                Settings &rarr; Integrations
              </Link>{' '}
              to push and pull directly from this IDE.
            </p>
          ) : (
            <>
              <select
                value={selectedRepoId}
                onChange={(e) => setSelectedRepoId(e.target.value)}
                className="w-full px-2.5 py-2 rounded-[8px] bg-white border border-[#E6DED1] text-[12px]"
              >
                {repos.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.full_name} ({r.visibility})
                  </option>
                ))}
              </select>
              <select
                value={selectedBranch}
                onChange={(e) => setSelectedBranch(e.target.value)}
                className="w-full px-2.5 py-2 rounded-[8px] bg-white border border-[#E6DED1] text-[12px]"
              >
                {remoteBranches.length > 0 ? (
                  remoteBranches.map((b) => (
                    <option key={b.name} value={b.name}>
                      {b.name}
                    </option>
                  ))
                ) : (
                  <option value={selectedBranch}>{selectedBranch}</option>
                )}
              </select>
              <label className="flex items-center gap-2 text-[11.5px] text-[#4E5149] cursor-pointer">
                <input
                  type="checkbox"
                  checked={importOnLink}
                  onChange={(e) => setImportOnLink(e.target.checked)}
                  className="accent-[#4A7C59]"
                />
                <span>Import branch files into this project</span>
              </label>
              {isOwner && (
                <PrimaryButton
                  type="button"
                  onClick={() => void handleLinkRepo()}
                  disabled={Boolean(busyAction)}
                  className="w-full justify-center"
                >
                  <Link2 size={13} />
                  <span>Link Repository &amp; Branch</span>
                </PrimaryButton>
              )}
            </>
          )}
        </div>
      )}

      {/* Branch Selector & Remote Actions */}
      <div className="p-2.5 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1] space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[12px] font-medium text-[#242821] min-w-0 flex-1">
            <GitBranch size={13} className="text-[#4A7C59] shrink-0" />
            <select
              value={gitStatus?.branch || 'main'}
              onChange={(e) => void handleCheckout(e.target.value)}
              disabled={!isOwner || Boolean(busyAction)}
              className="w-full bg-white border border-[#E6DED1] rounded-[8px] px-2 py-1 text-[12px] font-mono-code"
            >
              {branches.map((b) => (
                <option key={b.name} value={b.name}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
          {isOwner && (
            <button
              type="button"
              onClick={() => setShowNewBranch((v) => !v)}
              title="Create New Branch"
              className="px-2 py-1 rounded-[8px] bg-white border border-[#E6DED1] hover:bg-[#EDE6DA] text-[11px] font-medium cursor-pointer shrink-0"
            >
              + Branch
            </button>
          )}
        </div>

        {showNewBranch && isOwner && (
          <div className="flex items-center gap-1.5 pt-1">
            <input
              type="text"
              value={newBranchName}
              onChange={(e) => setNewBranchName(e.target.value)}
              placeholder="feature/my-branch"
              className="flex-1 px-2.5 py-1.5 rounded-[8px] bg-white border border-[#E6DED1] text-[12px] font-mono-code"
            />
            <PrimaryButton type="button" onClick={() => void handleCreateBranch()} disabled={Boolean(busyAction)}>
              Create
            </PrimaryButton>
          </div>
        )}

        {gitStatus?.linked && isOwner && (
          <div className="flex items-center gap-1.5 pt-1">
            <SecondaryButton
              type="button"
              onClick={() => void handleFetch()}
              disabled={Boolean(busyAction)}
              className="flex-1 justify-center text-[11.5px]! py-1.5!"
            >
              <RefreshCw size={12} />
              <span>Fetch</span>
            </SecondaryButton>
            <SecondaryButton
              type="button"
              onClick={() => void handlePull()}
              disabled={Boolean(busyAction)}
              className="flex-1 justify-center text-[11.5px]! py-1.5!"
            >
              <ArrowDownToLine size={12} />
              <span>Pull{gitStatus.behind > 0 ? ` (${gitStatus.behind})` : ''}</span>
            </SecondaryButton>
            <PrimaryButton
              type="button"
              onClick={() => void handlePush()}
              disabled={Boolean(busyAction)}
              className="flex-1 justify-center text-[11.5px]! py-1.5!"
            >
              <ArrowUpFromLine size={12} />
              <span>Push{gitStatus.ahead > 0 ? ` (${gitStatus.ahead})` : ''}</span>
            </PrimaryButton>
          </div>
        )}
        {gitStatus?.linked && isOwner && (
          <div className="flex justify-end pt-1">
            <button
              type="button"
              onClick={() => void handleUnlinkRepo()}
              disabled={Boolean(busyAction)}
              className="inline-flex items-center gap-1 text-[11px] text-[#C84C45] hover:underline cursor-pointer"
            >
              <Unlink size={11} />
              <span>Disconnect Repo</span>
            </button>
          </div>
        )}
      </div>

      {/* Commit Box (Owner Only) */}
      {isOwner && (
        <div className="space-y-2">
          <textarea
            value={commitMessage}
            onChange={(e) => setCommitMessage(e.target.value)}
            rows={2}
            placeholder="Commit message (e.g., feat: add collaborative handler)"
            className="w-full px-3 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[12.5px] focus:outline-none focus:border-[#4A7C59]"
          />
          <PrimaryButton
            type="button"
            onClick={() => void handleCommit()}
            disabled={!commitMessage.trim() || stagedFiles.length === 0 || Boolean(busyAction)}
            className="w-full justify-center"
          >
            <GitCommitHorizontal size={14} />
            <span>
              {busyAction === 'Committing' ? 'Committing...' : `Commit Staged (${stagedFiles.length})`}
            </span>
          </PrimaryButton>
        </div>
      )}

      {/* Staged Changes */}
      <div className="space-y-1">
        <div className="flex items-center justify-between px-1 text-[11px] font-semibold uppercase tracking-wider text-[#6F7169]">
          <span>Staged Changes ({stagedFiles.length})</span>
          {isOwner && stagedFiles.length > 0 && (
            <button
              type="button"
              onClick={() => void handleUnstage([])}
              className="text-[#4A7C59] hover:underline cursor-pointer normal-case font-medium"
            >
              Unstage All
            </button>
          )}
        </div>
        {stagedFiles.length === 0 ? (
          <div className="px-2 py-2 text-[11.5px] text-[#9A9C94]">No staged files.</div>
        ) : (
          stagedFiles.map((f) => renderFileRow(f, true))
        )}
      </div>

      {/* Unstaged Changes */}
      <div className="space-y-1">
        <div className="flex items-center justify-between px-1 text-[11px] font-semibold uppercase tracking-wider text-[#6F7169]">
          <span>Changes ({unstagedFiles.length})</span>
          {isOwner && unstagedFiles.length > 0 && (
            <button
              type="button"
              onClick={() => void handleStage([])}
              className="text-[#4A7C59] hover:underline cursor-pointer normal-case font-medium"
            >
              Stage All
            </button>
          )}
        </div>
        {unstagedFiles.length === 0 ? (
          <div className="px-2 py-2 text-[11.5px] text-[#9A9C94]">Working tree clean.</div>
        ) : (
          unstagedFiles.map((f) => renderFileRow(f, false))
        )}
      </div>

      {/* Unified Diff Viewer Modal */}
      <Modal
        open={Boolean(diffModal)}
        onClose={() => setDiffModal(null)}
        title={diffModal ? `Diff: ${diffModal.path}` : 'File Diff'}
        subtitle={diffModal?.staged ? 'Staged changes' : 'Unstaged working tree changes'}
        maxWidthClass="max-w-[780px]"
      >
        <div className="p-4">
          <pre className="p-3.5 rounded-[10px] bg-[#1E221D] text-[#E6ECE4] font-mono-code text-[12px] overflow-x-auto max-h-[60vh] whitespace-pre">
            {diffModal?.diff || ''}
          </pre>
        </div>
      </Modal>
    </div>
  );
};
