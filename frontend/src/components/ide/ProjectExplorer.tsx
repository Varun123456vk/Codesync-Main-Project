import React, { useMemo, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  Edit2,
  FileCode2,
  FilePlus2,
  FileText,
  Folder,
  FolderOpen,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';
import type { ProjectFile } from '../../types';
import { SkeletonProjectExplorer } from '../common/LoadingStates';

interface ProjectExplorerProps {
  projectName: string;
  files: ProjectFile[];
  loading?: boolean;
  activeFileId: string | null;
  dirtyFileIds?: Set<string>;
  collaboratorFiles?: Record<string, string[]>; // filePath -> list of initials
  onSelectFile: (file: ProjectFile) => void;
  onCreateFile?: (path: string) => Promise<void>;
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

function buildTree(files: ProjectFile[]): TreeNode[] {
  const root: TreeNode[] = [];

  for (const file of files) {
    const parts = file.path.replace(/^\/+/, '').split('/');
    let level = root;
    let accum = '';
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      accum = accum ? `${accum}/${part}` : part;
      const isLast = i === parts.length - 1;
      let existing = level.find((n) => n.name === part && n.isFolder === !isLast);
      if (!existing) {
        existing = {
          name: part,
          path: accum,
          isFolder: !isLast,
          file: isLast ? file : undefined,
          children: [],
        };
        level.push(existing);
      }
      level = existing.children;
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

function fileBadge(name: string) {
  if (name.endsWith('.py')) {
    return (
      <span className="font-mono-code text-[9.5px] font-bold text-[#3B82F6] w-4 text-center shrink-0">
        Py
      </span>
    );
  }
  if (name.endsWith('.ts') || name.endsWith('.tsx')) {
    return (
      <span className="font-mono-code text-[9.5px] font-bold text-[#2E5D94] w-4 text-center shrink-0">
        TS
      </span>
    );
  }
  if (name.endsWith('.js') || name.endsWith('.jsx')) {
    return (
      <span className="font-mono-code text-[9.5px] font-bold text-[#B58C49] w-4 text-center shrink-0">
        JS
      </span>
    );
  }
  if (name.endsWith('.md')) {
    return <FileText size={13} className="text-[#4A7C59] shrink-0" />;
  }
  return <FileCode2 size={13} className="text-[#6F7169] shrink-0" />;
}

export const ProjectExplorer: React.FC<ProjectExplorerProps> = ({
  projectName,
  files,
  loading = false,
  activeFileId,
  dirtyFileIds,
  collaboratorFiles = {},
  onSelectFile,
  onCreateFile,
  onUploadFiles,
  onRenameFile,
  onDeleteFile,
  onRefresh,
  readOnly = false,
}) => {
  const [search, setSearch] = useState('');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({
    src: true,
    tests: true,
  });
  const [creating, setCreating] = useState(false);
  const [newPath, setNewPath] = useState('');
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [uploading, setUploading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const uploadInputRef = React.useRef<HTMLInputElement | null>(null);

  const filteredFiles = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return files;
    return files.filter((f) => f.path.toLowerCase().includes(q));
  }, [files, search]);

  const tree = useMemo(() => buildTree(filteredFiles), [filteredFiles]);

  const handleCreate = async () => {
    const clean = newPath.trim();
    if (!clean || !onCreateFile) {
      setCreating(false);
      return;
    }
    setActionError(null);
    try {
      await onCreateFile(clean);
      setNewPath('');
      setCreating(false);
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || 'Failed to create file.');
    }
  };

  const handleRenameSubmit = async (file: ProjectFile) => {
    const clean = renameValue.trim();
    setRenamingId(null);
    if (!clean || clean === file.path || !onRenameFile) return;
    setActionError(null);
    try {
      await onRenameFile(file, clean);
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || 'Failed to rename file.');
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
      const isOpen = expanded[node.path] ?? true;
      return (
        <div key={node.path}>
          <button
            type="button"
            onClick={() =>
              setExpanded((prev) => ({ ...prev, [node.path]: !isOpen }))
            }
            style={{ paddingLeft: `${10 + depth * 12}px` }}
            className="w-full flex items-center gap-1.5 pr-2 py-1 text-[12.5px] text-[#4E5149] hover:bg-[#EAE3D6] rounded-md cursor-pointer"
          >
            {isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
            {isOpen ? (
              <FolderOpen size={14} className="text-[#B58C49] shrink-0" />
            ) : (
              <Folder size={14} className="text-[#B58C49] shrink-0" />
            )}
            <span className="truncate font-medium">{node.name}</span>
          </button>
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
            onBlur={() => handleRenameSubmit(file)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleRenameSubmit(file);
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
        onClick={() => onSelectFile(file)}
        className={`group w-full flex items-center justify-between gap-1.5 pr-1.5 py-1.5 text-[12.5px] rounded-md transition-colors cursor-pointer ${
          isActive
            ? 'bg-[#E3EDE6] text-[#242821] font-semibold'
            : 'text-[#4E5149] hover:bg-[#EAE3D6]'
        }`}
      >
        <div className="flex items-center gap-1.5 min-w-0">
          {fileBadge(node.name)}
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
                onDeleteFile(file);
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

  return (
    <div className="flex flex-col h-full bg-[#F5F1EA] border-r border-[#E6DED1] select-none">
      <div className="px-3 py-2.5 border-b border-[#E6DED1] flex items-center justify-between">
        <span className="font-mono-code text-[10.5px] font-semibold tracking-wider text-[#6F7169] uppercase">
          EXPLORER
        </span>
        <div className="flex items-center gap-1">
          {!readOnly && onCreateFile && (
            <button
              type="button"
              onClick={() => setCreating(true)}
              title="New File"
              className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] cursor-pointer"
            >
              <FilePlus2 size={14} />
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
                title="Upload Source Files"
                className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] disabled:opacity-45 cursor-pointer"
              >
                <Upload size={13} />
              </button>
            </>
          )}
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              title="Refresh Files"
              className="p-1 rounded hover:bg-[#E6DED1] text-[#5C5E56] cursor-pointer"
            >
              <RefreshCw size={13} />
            </button>
          )}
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
            className="w-full pl-7 pr-2 py-1 rounded-[7px] bg-white border border-[#E6DED1] text-[12px] text-[#242821] placeholder:text-[#8E9087] focus:outline-none focus:border-[#4A7C59]"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-1.5 py-2 space-y-0.5">
        <div className="flex items-center justify-between px-2 py-1 text-[12px] font-semibold text-[#242821]">
          <span className="inline-flex items-center gap-1.5 truncate">
            <FolderOpen size={14} className="text-[#4A7C59] shrink-0" />
            <span className="truncate">{projectName}</span>
          </span>
        </div>

        {creating && (
          <div className="px-2 py-1">
            <input
              type="text"
              autoFocus
              value={newPath}
              onChange={(e) => setNewPath(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') handleCreate();
                if (e.key === 'Escape') setCreating(false);
              }}
              placeholder="src/module.py"
              className="w-full px-2 py-1 rounded bg-white border border-[#4A7C59] text-[12px] focus:outline-none"
            />
          </div>
        )}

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
            {!search && !readOnly && (onCreateFile || onUploadFiles) && (
              <div className="flex items-center justify-center gap-1.5">
                {onCreateFile && (
                  <button
                    type="button"
                    onClick={() => setCreating(true)}
                    className="px-2 py-1 rounded bg-[#E3EDE6] text-[#2F6340] font-medium cursor-pointer"
                  >
                    + New File
                  </button>
                )}
                {onUploadFiles && (
                  <button
                    type="button"
                    onClick={() => uploadInputRef.current?.click()}
                    className="px-2 py-1 rounded bg-white border border-[#E6DED1] text-[#4E5149] font-medium cursor-pointer"
                  >
                    Upload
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
        <span>{files.length} files</span>
        <span>{readOnly ? 'Read-Only' : 'CRDT Ready'}</span>
      </div>
    </div>
  );
};
