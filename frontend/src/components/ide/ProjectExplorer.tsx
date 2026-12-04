import React, { useMemo, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  Edit2,
  FileCode2,
  FilePlus2,
  FileText,
  Folder,
  FolderOpen,
  FolderPlus,
  Image as ImageIcon,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import type { ProjectFile } from '../../types';
import { ConfirmDialog } from '../common/ConfirmDialog';
import { Modal, PrimaryButton, SecondaryButton } from '../common/TerraUI';
import { SkeletonProjectExplorer } from '../common/LoadingStates';

interface ProjectExplorerProps {
  projectName: string;
  files: ProjectFile[];
  loading?: boolean;
  refreshing?: boolean;
  activeFileId: string | null;
  dirtyFileIds?: Set<string>;
  collaboratorFiles?: Record<string, string[]>; // filePath -> list of initials
  onSelectFile: (file: ProjectFile) => void;
  onCreateFile?: (path: string) => Promise<void>;
  onCreateFolder?: (path: string) => Promise<void>;
  onUploadFiles?: (files: FileList) => Promise<void>;
  onRenameFile?: (file: ProjectFile, newPath: string) => Promise<void>;
  onDeleteFile?: (file: ProjectFile) => Promise<void>;
  onRefresh?: () => void;
  readOnly?: boolean;
}

interface TreeNode {
  name: string;
  path: string;
  isFolder: boolean;
  file?: ProjectFile;
  children: TreeNode[];
}

export function buildExplorerTree(files: ProjectFile[]): TreeNode[] {
  const root: TreeNode[] = [];

  const ensureFolderChain = (segments: string[], folderRecord?: ProjectFile): TreeNode[] => {
    let level = root;
    let accum = '';
    for (let i = 0; i < segments.length; i++) {
      const part = segments[i];
      accum = accum ? `${accum}/${part}` : part;
      let existing = level.find((n) => n.name === part && n.isFolder);
      if (!existing) {
        existing = {
          name: part,
          path: accum,
          isFolder: true,
          file: i === segments.length - 1 ? folderRecord : undefined,
          children: [],
        };
        level.push(existing);
      } else if (i === segments.length - 1 && folderRecord && !existing.file) {
        existing.file = folderRecord;
      }
      level = existing.children;
    }
    return level;
  };

  for (const item of files) {
    const clean = item.path.replace(/^\/+|\/+$/g, '');
    if (!clean) continue;
    const parts = clean.split('/').filter(Boolean);
    if (parts.length === 0) continue;

    if (item.file_type === 'folder') {
      ensureFolderChain(parts, item);
      continue;
    }

    const parentSegments = parts.slice(0, -1);
    const parentLevel = ensureFolderChain(parentSegments);
    const fileName = parts[parts.length - 1];
    if (!parentLevel.some((n) => !n.isFolder && n.path === clean)) {
      parentLevel.push({
        name: fileName,
        path: clean,
        isFolder: false,
        file: item,
        children: [],
      });
    }
  }

  const sortNodes = (nodes: TreeNode[]) => {
    nodes.sort((a, b) => {
      if (a.isFolder !== b.isFolder) return a.isFolder ? -1 : 1;
      return a.name.localeCompare(b.name);
    });
    nodes.forEach((n) => sortNodes(n.children));
  };
  sortNodes(root);
  return root;
}

function validateRelativeName(raw: string, isFolder: boolean): string | null {
  const trimmed = raw.trim().replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
  if (!trimmed) {
    return isFolder ? 'Please enter a folder name.' : 'Please enter a filename.';
  }
  if (trimmed.includes('..') || trimmed.includes(':') || trimmed.includes('\0')) {
    return 'Invalid path characters.';
  }
  const segments = trimmed.split('/');
  if (segments.some((s) => !s || s === '.')) {
    return 'Invalid directory or filename segment.';
  }
  if (!isFolder) {
    const base = segments[segments.length - 1];
    if (!base.includes('.') && !base.startsWith('.')) {
      return 'Include a file extension (e.g., app.py, index.ts, styles.css).';
    }
  }
  return null;
}

function fileBadge(file: ProjectFile, name: string) {
  if (file.file_type === 'binary') {
    return <ImageIcon size={13} className="text-[#8E6826] shrink-0" />;
  }
  const lower = name.toLowerCase();
  if (lower.endsWith('.py')) {
    return (
      <span className="font-mono-code text-[9.5px] font-bold text-[#3B82F6] w-4 text-center shrink-0">
        Py
      </span>
    );
  }
  if (lower.endsWith('.ts') || lower.endsWith('.tsx')) {
    return (
      <span className="font-mono-code text-[9.5px] font-bold text-[#2E5D94] w-4 text-center shrink-0">
        TS
      </span>
    );
  }
  if (lower.endsWith('.js') || lower.endsWith('.jsx') || lower.endsWith('.mjs') || lower.endsWith('.cjs')) {
    return (
      <span className="font-mono-code text-[9.5px] font-bold text-[#B58C49] w-4 text-center shrink-0">
        JS
      </span>
    );
  }
  if (lower.endsWith('.json')) {
    return (
      <span className="font-mono-code text-[9px] font-bold text-[#7D5B20] w-4 text-center shrink-0">
        {'{}'}
      </span>
    );
  }
  if (lower.endsWith('.md') || lower.endsWith('.mdx')) {
    return <FileText size={13} className="text-[#4A7C59] shrink-0" />;
  }
  return <FileCode2 size={13} className="text-[#6F7169] shrink-0" />;
}

export const ProjectExplorer: React.FC<ProjectExplorerProps> = ({
  projectName,
  files,
  loading = false,
  refreshing = false,
  activeFileId,
  dirtyFileIds,
  collaboratorFiles = {},
  onSelectFile,
  onCreateFile,
  onCreateFolder,
  onUploadFiles,
  onRenameFile,
  onDeleteFile,
  onRefresh,
  readOnly = false,
}) => {
  const [search, setSearch] = useState('');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({
    src: true,
    public: true,
    tests: true,
  });
  const [selectedDir, setSelectedDir] = useState<string>('');

  // Create File & Create Folder dialogs
  const [createMode, setCreateMode] = useState<'file' | 'folder' | null>(null);
  const [createDir, setCreateDir] = useState('');
  const [createName, setCreateName] = useState('');
  const [createBusy, setCreateBusy] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Rename & Delete confirmation state
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [deleteCandidate, setDeleteCandidate] = useState<ProjectFile | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const uploadInputRef = React.useRef<HTMLInputElement | null>(null);

  const filteredFiles = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return files;
    return files.filter(
      (f) =>
        f.path.toLowerCase().includes(q) ||
        (f.name || '').toLowerCase().includes(q)
    );
  }, [files, search]);

  const tree = useMemo(() => buildExplorerTree(filteredFiles), [filteredFiles]);

  const folderPaths = useMemo(() => {
    const set = new Set<string>();
    for (const f of files) {
      if (f.file_type === 'folder') {
        set.add(f.path);
      } else if (f.path.includes('/')) {
        const parts = f.path.split('/');
        for (let i = 1; i < parts.length; i++) {
          set.add(parts.slice(0, i).join('/'));
        }
      }
    }
    return Array.from(set).sort();
  }, [files]);

  const openCreateDialog = (mode: 'file' | 'folder', baseDir = selectedDir) => {
    setCreateMode(mode);
    setCreateDir(baseDir);
    setCreateName('');
    setCreateError(null);
  };

  const handleSubmitCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createMode) return;
    const isFolder = createMode === 'folder';
    const validationErr = validateRelativeName(createName, isFolder);
    if (validationErr) {
      setCreateError(validationErr);
      return;
    }

    const cleanDir = createDir.trim().replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    const cleanName = createName.trim().replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    const fullPath = cleanDir && !cleanName.includes('/') ? `${cleanDir}/${cleanName}` : cleanName;

    setCreateBusy(true);
    setCreateError(null);
    try {
      if (isFolder) {
        if (!onCreateFolder) {
          throw new Error('Folder creation is unavailable.');
        }
        await onCreateFolder(fullPath);
      } else {
        if (!onCreateFile) {
          throw new Error('File creation is unavailable.');
        }
        await onCreateFile(fullPath);
      }
      // Automatically expand parent folders + created folder
      const segments = fullPath.split('/');
      const updates: Record<string, boolean> = {};
      const limit = isFolder ? segments.length : segments.length - 1;
      for (let i = 1; i <= limit; i++) {
        updates[segments.slice(0, i).join('/')] = true;
      }
      setExpanded((prev) => ({ ...prev, ...updates }));
      setCreateMode(null);
    } catch (err: any) {
      setCreateError(
        err?.response?.data?.detail ||
          err?.message ||
          `Failed to create ${isFolder ? 'folder' : 'file'}.`
      );
    } finally {
      setCreateBusy(false);
    }
  };

  const handleCollapseAll = () => {
    const collapsed: Record<string, boolean> = {};
    for (const p of folderPaths) {
      collapsed[p] = false;
    }
    setExpanded(collapsed);
  };

  const handleRenameSubmit = async (file: ProjectFile) => {
    const clean = renameValue.trim().replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    setRenamingId(null);
    if (!clean || clean === file.path || !onRenameFile) return;
    setActionError(null);
    try {
      await onRenameFile(file, clean);
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || 'Failed to rename item.');
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteCandidate || !onDeleteFile) return;
    setDeleteBusy(true);
    setActionError(null);
    try {
      await onDeleteFile(deleteCandidate);
      setDeleteCandidate(null);
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || 'Failed to delete item.');
    } finally {
      setDeleteBusy(false);
    }
  };

  const handleUploadChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files;
    if (!selected || selected.length === 0 || !onUploadFiles) return;
    setUploading(true);
    setActionError(null);
    try {
      await onUploadFiles(selected);
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || 'File upload failed.');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const renderNode = (node: TreeNode, depth: number) => {
    if (node.isFolder) {
      const isOpen = search.trim() ? true : (expanded[node.path] ?? depth === 0);
      const isDirSelected = selectedDir === node.path;

      if (node.file && renamingId === node.file.id) {
        return (
          <div key={node.path} style={{ paddingLeft: `${10 + depth * 12}px` }} className="pr-2 py-1">
            <input
              type="text"
              autoFocus
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              onBlur={() => void handleRenameSubmit(node.file!)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void handleRenameSubmit(node.file!);
                if (e.key === 'Escape') setRenamingId(null);
              }}
              className="w-full px-2 py-0.5 rounded bg-white border border-[#4A7C59] text-[12px] focus:outline-none"
            />
          </div>
        );
      }

      return (
        <div key={node.path}>
          <div
            style={{ paddingLeft: `${10 + depth * 12}px` }}
            className={`group w-full flex items-center justify-between gap-1 pr-1.5 py-1 text-[12.5px] rounded-md transition-colors ${
              isDirSelected
                ? 'bg-[#EAE3D6]/85 text-[#242821]'
                : 'text-[#4E5149] hover:bg-[#EAE3D6]'
            }`}
          >
            <button
              type="button"
              onClick={() => {
                setSelectedDir(node.path);
                setExpanded((prev) => ({ ...prev, [node.path]: !isOpen }));
              }}
              className="flex-1 flex items-center gap-1.5 min-w-0 text-left cursor-pointer"
            >
              {isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              {isOpen ? (
                <FolderOpen size={14} className="text-[#B58C49] shrink-0" />
              ) : (
                <Folder size={14} className="text-[#B58C49] shrink-0" />
              )}
              <span className="truncate font-medium">{node.name}</span>
            </button>

            {!readOnly && (
              <div className="flex items-center gap-0.5 shrink-0">
                {onCreateFile && (
                  <button
                    type="button"
                    title={`New file in ${node.path}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      openCreateDialog('file', node.path);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[#D8CFC1] text-[#5C5E56] cursor-pointer"
                  >
                    <FilePlus2 size={11} />
                  </button>
                )}
                {onCreateFolder && (
                  <button
                    type="button"
                    title={`New subfolder in ${node.path}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      openCreateDialog('folder', node.path);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[#D8CFC1] text-[#5C5E56] cursor-pointer"
                  >
                    <FolderPlus size={11} />
                  </button>
                )}
                {node.file && onRenameFile && (
                  <button
                    type="button"
                    title="Rename Folder"
                    onClick={(e) => {
                      e.stopPropagation();
                      setRenamingId(node.file!.id);
                      setRenameValue(node.file!.path);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[#D8CFC1] text-[#5C5E56] cursor-pointer"
                  >
                    <Edit2 size={11} />
                  </button>
                )}
                {node.file && onDeleteFile && (
                  <button
                    type="button"
                    title="Delete Folder"
                    onClick={(e) => {
                      e.stopPropagation();
                      setDeleteCandidate(node.file!);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[#FDECEB] text-[#C84C45] cursor-pointer"
                  >
                    <Trash2 size={11} />
                  </button>
                )}
              </div>
            )}
          </div>
          {isOpen && node.children.map((ch) => renderNode(ch, depth + 1))}
        </div>
      );
    }

    const file = node.file!;
    const isActive = file.id === activeFileId;
    const isDirty = dirtyFileIds?.has(file.id);
    const collabs = collaboratorFiles[file.path] || [];

    if (renamingId === file.id) {
      return (
        <div
          key={file.id}
          style={{ paddingLeft: `${14 + depth * 12}px` }}
          className="pr-2 py-1"
        >
          <input
            type="text"
            autoFocus
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            onBlur={() => void handleRenameSubmit(file)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void handleRenameSubmit(file);
              if (e.key === 'Escape') setRenamingId(null);
            }}
            className="w-full px-2 py-0.5 rounded bg-white border border-[#4A7C59] text-[12px] focus:outline-none"
          />
        </div>
      );
    }

    return (
      <div
        key={file.id}
        style={{ paddingLeft: `${14 + depth * 12}px` }}
        onClick={() => {
          setSelectedDir(
            file.parent_dir ||
              (file.path.includes('/')
                ? file.path.slice(0, file.path.lastIndexOf('/'))
                : '')
          );
          onSelectFile(file);
        }}
        className={`group w-full flex items-center justify-between gap-1.5 pr-1.5 py-1.5 text-[12.5px] rounded-md transition-colors cursor-pointer ${
          isActive
            ? 'bg-[#E3EDE6] text-[#242821] font-semibold'
            : 'text-[#4E5149] hover:bg-[#EAE3D6]'
        }`}
      >
        <div className="flex items-center gap-1.5 min-w-0">
          {fileBadge(file, node.name)}
          <span className="truncate">{node.name}</span>
          {isDirty && (
            <span
              className="w-1.5 h-1.5 rounded-full bg-[#B58C49] shrink-0"
              title="Unsaved changes"
            />
          )}
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {!readOnly && onRenameFile && (
            <button
              type="button"
              title="Rename File"
              onClick={(e) => {
                e.stopPropagation();
                setRenamingId(file.id);
                setRenameValue(file.path);
              }}
              className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[#D8CFC1] text-[#5C5E56] cursor-pointer"
            >
              <Edit2 size={11} />
            </button>
          )}
          {!readOnly && onDeleteFile && (
            <button
              type="button"
              title="Delete File"
              onClick={(e) => {
                e.stopPropagation();
                setDeleteCandidate(file);
              }}
              className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[#FDECEB] text-[#C84C45] cursor-pointer"
            >
              <Trash2 size={11} />
            </button>
          )}
          {collabs.length > 0 && (
            <div className="flex items-center gap-1">
              {collabs.slice(0, 2).map((init) => (
                <span
                  key={init}
                  className="px-1 py-[1px] rounded bg-[#CBEAD2] text-[#24422E] text-[9px] font-bold"
                >
                  {init}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  };

  const fileCount = files.filter((f) => f.file_type !== 'folder').length;

  return (
    <div className="flex flex-col h-full bg-[#F5F1EA] border-r border-[#E6DED1] select-none">
      <div className="px-3 py-2.5 border-b border-[#E6DED1] flex items-center justify-between gap-2">
        <span className="font-mono-code text-[10.5px] font-semibold tracking-wider text-[#6F7169] uppercase">
          EXPLORER
        </span>
        <div className="flex items-center gap-0.5">
          {!readOnly && onCreateFile && (
            <button
              type="button"
              onClick={() => openCreateDialog('file')}
              title="New File"
              aria-label="New File"
              className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] terra-pressable cursor-pointer"
            >
              <FilePlus2 size={14} />
            </button>
          )}
          {!readOnly && onCreateFolder && (
            <button
              type="button"
              onClick={() => openCreateDialog('folder')}
              title="New Folder"
              aria-label="New Folder"
              className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] terra-pressable cursor-pointer"
            >
              <FolderPlus size={14} />
            </button>
          )}
          {!readOnly && onUploadFiles && (
            <>
              <input
                ref={uploadInputRef}
                type="file"
                multiple
                onChange={handleUploadChange}
                className="hidden"
              />
              <button
                type="button"
                disabled={uploading}
                onClick={() => uploadInputRef.current?.click()}
                title="Upload Files"
                aria-label="Upload Files"
                className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] disabled:opacity-45 terra-pressable cursor-pointer"
              >
                <Upload size={13} />
              </button>
            </>
          )}
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              title="Refresh Explorer"
              aria-label="Refresh Explorer"
              className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] terra-pressable cursor-pointer"
            >
              <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} />
            </button>
          )}
          <button
            type="button"
            onClick={handleCollapseAll}
            title="Collapse All Folders"
            aria-label="Collapse All Folders"
            className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] terra-pressable cursor-pointer"
          >
            <ChevronsDownUp size={13} />
          </button>
        </div>
      </div>

      <div className="p-2 border-b border-[#EDE6DA]">
        <div className="relative flex items-center">
          <Search
            size={12}
            className="absolute left-2.5 text-[#8E9087] pointer-events-none"
          />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search files..."
            aria-label="Search files"
            className="w-full pl-7 pr-6 py-1 rounded-[7px] bg-white border border-[#E6DED1] text-[12px] text-[#242821] placeholder:text-[#8E9087] focus:outline-none focus:border-[#4A7C59]"
          />
          {search && (
            <button
              type="button"
              onClick={() => setSearch('')}
              aria-label="Clear search"
              className="absolute right-2 text-[#8E9087] hover:text-[#242821] cursor-pointer"
            >
              <X size={12} />
            </button>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-1.5 py-2 space-y-0.5">
        <button
          type="button"
          onClick={() => setSelectedDir('')}
          className={`w-full flex items-center justify-between px-2 py-1 rounded text-[12px] font-semibold cursor-pointer ${
            selectedDir === '' ? 'text-[#242821] bg-[#EFEAE0]' : 'text-[#4E5149] hover:bg-[#EFEAE0]'
          }`}
          title="Select project root"
        >
          <span className="inline-flex items-center gap-1.5 truncate">
            <FolderOpen size={14} className="text-[#4A7C59] shrink-0" />
            <span className="truncate">{projectName}</span>
          </span>
        </button>

        {actionError && (
          <div className="mx-1.5 my-1 px-2 py-1.5 rounded bg-[#FDECEB] border border-[#F4C7C3] text-[11px] text-[#9E3530] flex items-center justify-between gap-1">
            <span className="truncate">{actionError}</span>
            <button
              type="button"
              onClick={() => setActionError(null)}
              className="font-bold cursor-pointer"
            >
              ×
            </button>
          </div>
        )}

        {loading && files.length === 0 ? (
          <SkeletonProjectExplorer />
        ) : tree.length === 0 ? (
          <div className="px-3 py-4 text-center text-[11.5px] text-[#6F7169] space-y-2">
            <div>{search ? 'No files match your search.' : 'No files in this project yet.'}</div>
            {!search && !readOnly && (onCreateFile || onCreateFolder || onUploadFiles) && (
              <div className="flex items-center justify-center gap-1.5 flex-wrap">
                {onCreateFile && (
                  <button
                    type="button"
                    onClick={() => openCreateDialog('file', '')}
                    className="px-2 py-1 rounded bg-[#E3EDE6] text-[#2F6340] font-medium cursor-pointer"
                  >
                    + New File
                  </button>
                )}
                {onCreateFolder && (
                  <button
                    type="button"
                    onClick={() => openCreateDialog('folder', '')}
                    className="px-2 py-1 rounded bg-white border border-[#E6DED1] text-[#4E5149] font-medium cursor-pointer"
                  >
                    + Folder
                  </button>
                )}
              </div>
            )}
          </div>
        ) : (
          tree.map((node) => renderNode(node, 0))
        )}
      </div>

      <div className="px-3 py-2 border-t border-[#E6DED1] text-[11px] font-mono-code text-[#6F7169] flex items-center justify-between">
        <span>{fileCount} {fileCount === 1 ? 'file' : 'files'}</span>
        <span>{readOnly ? 'Read-Only' : 'CRDT Ready'}</span>
      </div>

      {/* Create File / Create Folder Dialog */}
      <Modal
        open={Boolean(createMode)}
        onClose={() => {
          if (!createBusy) setCreateMode(null);
        }}
        title={createMode === 'folder' ? 'Create New Folder' : 'Create New File'}
        subtitle={
          createMode === 'folder'
            ? 'Add a directory inside your project workspace.'
            : 'Create and open a new source file in Monaco Editor.'
        }
        maxWidthClass="max-w-[420px]"
      >
        <form onSubmit={handleSubmitCreate} className="p-6 space-y-4">
          {createError && (
            <div className="p-3 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#B33A34]">
              {createError}
            </div>
          )}

          <div>
            <label className="block text-[12px] font-medium text-[#242821] mb-1">
              Target Directory
            </label>
            <select
              value={createDir}
              onChange={(e) => setCreateDir(e.target.value)}
              className="w-full px-3 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] text-[#242821]"
            >
              <option value="">/ (Project Root)</option>
              {folderPaths.map((dir) => (
                <option key={dir} value={dir}>
                  /{dir}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[#242821] mb-1">
              {createMode === 'folder' ? 'Folder Name' : 'File Name (with extension)'}
            </label>
            <input
              type="text"
              autoFocus
              required
              value={createName}
              onChange={(e) => setCreateName(e.target.value)}
              placeholder={
                createMode === 'folder' ? 'components or src/utils' : 'Header.tsx or main.py'
              }
              className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] font-mono-code focus:outline-none focus:border-[#4A7C59]"
            />
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <SecondaryButton
              type="button"
              onClick={() => setCreateMode(null)}
              disabled={createBusy}
            >
              Cancel
            </SecondaryButton>
            <PrimaryButton
              type="submit"
              loading={createBusy}
              loadingText={createMode === 'folder' ? 'Creating folder...' : 'Creating file...'}
            >
              {createMode === 'folder' ? 'Create Folder' : 'Create File'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteCandidate)}
        onClose={() => {
          if (!deleteBusy) setDeleteCandidate(null);
        }}
        onConfirm={handleConfirmDelete}
        title={deleteCandidate?.file_type === 'folder' ? 'Delete Folder' : 'Delete File'}
        description={
          deleteCandidate?.file_type === 'folder'
            ? `Delete folder "${deleteCandidate.path}" and all nested files inside it? This cannot be undone.`
            : `Delete "${deleteCandidate?.path || ''}" permanently from this project workspace?`
        }
        confirmLabel="Delete"
        danger
        busy={deleteBusy}
      />
    </div>
  );
};
