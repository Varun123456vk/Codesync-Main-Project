import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { GitSourceControlPanel } from '../components/ide/GitSourceControlPanel';
import { githubApi } from '../services/api';
import type { Project } from '../types';

vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services/api')>();
  return {
    ...actual,
    githubApi: {
      ...actual.githubApi,
      gitStatus: vi.fn(),
      gitBranches: vi.fn(),
      repositories: vi.fn(),
    },
  };
});

const baseProject: Project = {
  id: 'proj-1',
  name: 'Collab Repo',
  icon: 'code',
  owner_id: 'owner-1',
  visibility: 'shared',
  programming_language: 'Python',
  template: 'Blank Project',
  status: 'active',
  current_revision: 3,
  github_full_name: 'owner/collab-repo',
  github_branch: 'main',
  collaborators: [],
  file_count: 2,
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-10T00:00:00Z',
};

describe('GitSourceControlPanel Owner-Only Permissions', () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    vi.mocked(githubApi.gitStatus).mockResolvedValue({
      linked: true,
      repository_full_name: 'owner/collab-repo',
      branch: 'main',
      ahead: 1,
      behind: 0,
      has_conflicts: false,
      files: [{ path: 'app.py', status: 'modified', staged: false }],
      active_collaborators: [],
      recent_contributors: ['Editor User'],
      warning: null,
    });
    vi.mocked(githubApi.gitBranches).mockResolvedValue([
      { name: 'main', is_default: true, protected: false },
    ]);
  });

  it('shows Stage, Commit, and Push controls for Project Owner', async () => {
    render(
      <MemoryRouter>
        <GitSourceControlPanel project={baseProject} isOwner={true} />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('app.py')).toBeTruthy());
    expect(screen.getByText('Stage All')).toBeTruthy();
    expect(screen.getByPlaceholderText(/Commit message/i)).toBeTruthy();
    expect(screen.getByRole('button', { name: /Push/i })).toBeTruthy();
    expect(
      screen.queryByText(/Only the Project Owner can commit and push changes to GitHub\./i)
    ).toBeNull();
  });

  it('hides Stage, Commit, and Push controls and displays restriction banner for non-Owners', async () => {
    render(
      <MemoryRouter>
        <GitSourceControlPanel project={baseProject} isOwner={false} />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('app.py')).toBeTruthy());
    expect(
      screen.getByText('Only the Project Owner can commit and push changes to GitHub.')
    ).toBeTruthy();
    expect(screen.queryByText('Stage All')).toBeNull();
    expect(screen.queryByPlaceholderText(/Commit message/i)).toBeNull();
    expect(screen.queryByRole('button', { name: /Push/i })).toBeNull();
  });
});
