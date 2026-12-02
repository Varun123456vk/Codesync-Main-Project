import React, { useMemo, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  FileCode2,
  FilePlus2,
  FileText,
  Folder,
  FolderOpen,
  RefreshCw,
  Search,
} from 'lucide-react';
import type { ProjectFile } from '../../types';

interface ProjectExplorerProps {
  projectName: string;
  files: ProjectFile[];
  activeFileId: string | null;
  dirtyFileIds?: Set<string>;
  collaboratorFiles?: Record<string, string[]>; // filePath -> list of initials
  onSelectFile: (file: ProjectFile) => void;
  onCreateFile?: (path: string) => Promise<void>;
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
  activeFileId,
  dirtyFileIds,
  collaboratorFiles = {},
  onSelectFile,
  onCreateFile,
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
    await onCreateFile(clean);
    setNewPath('');
    setCreating(false);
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

    return (
      <button
        key={file.id}
        type="button"
        onClick={() => onSelectFile(file)}
        style={{ paddingLeft: `${14 + depth * 12}px` }}
        className={`w-full flex items-center justify-between gap-1.5 pr-2 py-1.5 text-[12.5px] rounded-md transition-colors cursor-pointer ${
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
        {collabs.length > 0 && (
          <div className="flex items-center gap-1 shrink-0">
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
      </button>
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

        {tree.map((node) => renderNode(node, 0))}
      </div>

      <div className="px-3 py-2 border-t border-[#E6DED1] text-[11px] font-mono-code text-[#6F7169] flex items-center justify-between">
        <span>{files.length} files</span>
        <span>CRDT Ready</span>
      </div>
    </div>
  );
};
