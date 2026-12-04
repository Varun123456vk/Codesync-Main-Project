import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ProjectExplorer } from '../components/ide/ProjectExplorer';
import type { ProjectFile } from '../types';

afterEach(() => {
  cleanup();
});

const sampleFiles: ProjectFile[] = [
  {
    id: 'f-1',
    project_id: 'p-1',
    name: 'Header.tsx',
    path: 'src/components/Header.tsx',
    parent_dir: 'src/components',
    file_type: 'text',
    language: 'typescript',
    content: 'export const Header = () => null;\n',
    content_hash: 'h1',
    revision: 1,
    created_at: '2026-12-04T00:00:00Z',
    updated_at: '2026-12-04T00:00:00Z',
  },
  {
    id: 'f-2',
    project_id: 'p-1',
    name: 'README.md',
    path: 'README.md',
    parent_dir: '',
    file_type: 'text',
    language: 'markdown',
    content: '# Demo\n',
    content_hash: 'h2',
    revision: 1,
    created_at: '2026-12-04T00:00:00Z',
    updated_at: '2026-12-04T00:00:00Z',
  },
  {
    id: 'f-3',
    project_id: 'p-1',
    name: 'logo.png',
    path: 'public/assets/logo.png',
    parent_dir: 'public/assets',
    file_type: 'binary',
    language: 'binary',
    content: '',
    content_hash: 'h3',
    revision: 1,
    created_at: '2026-12-04T00:00:00Z',
    updated_at: '2026-12-04T00:00:00Z',
  },
];

describe('ProjectExplorer Functional Toolbar & File/Folder Operations', () => {
  it('supports New File modal with extension validation and submission', async () => {
    const onCreateFile = vi.fn().mockResolvedValue(undefined);
    render(
      <ProjectExplorer
        projectName="front-End-design"
        files={sampleFiles}
        activeFileId="f-1"
        onSelectFile={vi.fn()}
        onCreateFile={onCreateFile}
        onCreateFolder={vi.fn()}
        onRefresh={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: 'New File' }));
    expect(screen.getByText('Create New File')).toBeTruthy();

    // Validation requires extension
    const input = screen.getByPlaceholderText(/Header\.tsx/i) as HTMLInputElement;
    fireEvent.change(input, { target: { value: 'noext' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create File' }));
    expect(screen.getByText(/Include a file extension/i)).toBeTruthy();
    expect(onCreateFile).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: 'Footer.tsx' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create File' }));
    await waitFor(() => expect(onCreateFile).toHaveBeenCalledWith('Footer.tsx'));
  });

  it('supports New Folder, Collapse All, Search Files, Refresh, and Delete ConfirmDialog', async () => {
    const onCreateFolder = vi.fn().mockResolvedValue(undefined);
    const onDeleteFile = vi.fn().mockResolvedValue(undefined);
    const onRefresh = vi.fn();

    render(
      <ProjectExplorer
        projectName="front-End-design"
        files={sampleFiles}
        activeFileId="f-2"
        onSelectFile={vi.fn()}
        onCreateFile={vi.fn()}
        onCreateFolder={onCreateFolder}
        onDeleteFile={onDeleteFile}
        onRefresh={onRefresh}
      />
    );

    // Folders expanded at root initially -> public & src visible
    expect(screen.getByText('src')).toBeTruthy();
    expect(screen.getByText('README.md')).toBeTruthy();

    // Refresh
    fireEvent.click(screen.getByRole('button', { name: 'Refresh Explorer' }));
    expect(onRefresh).toHaveBeenCalledTimes(1);

    // Search filters to README.md only
    const searchInput = screen.getByLabelText('Search files');
    fireEvent.change(searchInput, { target: { value: 'logo' } });
    expect(screen.getByText('logo.png')).toBeTruthy();
    expect(screen.queryByText('README.md')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Clear search' }));
    expect(screen.getByText('README.md')).toBeTruthy();

    // New Folder dialog
    fireEvent.click(screen.getByRole('button', { name: 'New Folder' }));
    const folderInput = screen.getByPlaceholderText(/components/i);
    fireEvent.change(folderInput, { target: { value: 'utils' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Folder' }));
    await waitFor(() => expect(onCreateFolder).toHaveBeenCalledWith('utils'));

    // Collapse All hides nested Header.tsx under src
    fireEvent.click(screen.getByRole('button', { name: 'Collapse All Folders' }));
    expect(screen.queryByText('Header.tsx')).toBeNull();

    // Delete requires explicit ConfirmDialog approval
    const delButtons = screen.getAllByTitle('Delete File');
    fireEvent.click(delButtons[0]);
    expect(screen.getByText('Delete File')).toBeTruthy();
    expect(onDeleteFile).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(onDeleteFile).toHaveBeenCalledTimes(1));
  });
});
