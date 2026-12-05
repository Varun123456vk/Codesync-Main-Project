import React, { useState } from 'react';
import { Globe, RefreshCw } from 'lucide-react';
import { apiClient } from '../../services/apiClient';

interface WebPreviewPanelProps {
  projectId: string;
  entryHtmlPath: string | null;
  availableHtmlFiles: string[];
  onSelectHtmlFile: (path: string) => void;
  accessToken: string | null;
  revisionNonce: number;
}

export const WebPreviewPanel: React.FC<WebPreviewPanelProps> = ({
  projectId,
  entryHtmlPath,
  availableHtmlFiles,
  onSelectHtmlFile,
  accessToken,
  revisionNonce,
}) => {
  const [manualNonce, setManualNonce] = useState(0);
  const [iframeError, setIframeError] = useState<string | null>(null);

  if (!entryHtmlPath) {
    return (
      <div className="h-full flex flex-col items-center justify-center text-center px-6 text-[#9FA39A] text-[12.5px] gap-2">
        <Globe size={22} className="text-[#4A7C59]" />
        <p className="font-medium text-[#E6E3DC]">No HTML entry file selected</p>
        <p className="max-w-md text-[11.5px]">
          Open or create an <code className="text-[#7CE3A0]">index.html</code> file (with linked CSS/JS assets) to preview it live in a sandboxed iframe.
        </p>
      </div>
    );
  }

  const encodedPath = entryHtmlPath
    .split('/')
    .map((seg) => encodeURIComponent(seg))
    .join('/');
  const apiBase = (apiClient.defaults.baseURL || 'http://127.0.0.1:8000/api').replace(/\/$/, '');
  const src = `${apiBase}/projects/${projectId}/preview/${encodedPath}?token=${encodeURIComponent(
    accessToken || ''
  )}&v=${revisionNonce}-${manualNonce}`;

  return (
    <div className="h-full flex flex-col bg-[#1A1D18]">
      <div className="flex items-center justify-between gap-2 px-3 py-1.5 border-b border-[#31372D] bg-[#22261F] text-[11.5px]">
        <div className="flex items-center gap-2 min-w-0">
          <Globe size={13} className="text-[#7CE3A0] shrink-0" />
          <span className="text-[#A8ABA2]">Preview:</span>
          {availableHtmlFiles.length > 1 ? (
            <select
              value={entryHtmlPath}
              onChange={(e) => onSelectHtmlFile(e.target.value)}
              className="px-2 py-0.5 rounded bg-[#1A1D18] border border-[#3E4539] text-[#E6E3DC] font-mono-code text-[11px]"
            >
              {availableHtmlFiles.map((fp) => (
                <option key={fp} value={fp}>
                  {fp}
                </option>
              ))}
            </select>
          ) : (
            <span className="font-mono-code text-[#E6E3DC] truncate">{entryHtmlPath}</span>
          )}
        </div>
        <button
          type="button"
          onClick={() => {
            setIframeError(null);
            setManualNonce((n) => n + 1);
          }}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#2B3028] hover:bg-[#353C31] text-[#E6E3DC] cursor-pointer"
          title="Refresh Web Preview"
        >
          <RefreshCw size={11} />
          <span>Refresh</span>
        </button>
      </div>
      {iframeError && (
        <div className="px-3 py-1.5 bg-[#3B1E1E] text-[#FCA5A5] text-[11.5px] border-b border-[#7F1D1D]">
          {iframeError}
        </div>
      )}
      <iframe
        title="CodeSync Sandboxed Web Preview"
        src={src}
        sandbox="allow-scripts allow-forms"
        onError={() => setIframeError('Failed to load preview asset.')}
        className="w-full flex-1 bg-white border-0"
      />
    </div>
  );
};
