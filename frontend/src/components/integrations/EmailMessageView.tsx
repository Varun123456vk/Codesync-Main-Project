import React, { useState } from 'react';
import { ArrowLeft, FileText, Mail, Paperclip, ShieldCheck } from 'lucide-react';
import type { EmailMessageDetail } from '../../types';
import { InlineLoader } from '../common/LoadingStates';

interface EmailMessageViewProps {
  message: EmailMessageDetail | null;
  loading: boolean;
  onBack?: () => void;
}

function formatAttachmentSize(bytes?: number | null): string {
  if (!bytes || bytes <= 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const EmailMessageView: React.FC<EmailMessageViewProps> = ({
  message,
  loading,
  onBack,
}) => {
  const [viewMode, setViewMode] = useState<'html' | 'text'>('html');

  if (loading) {
    return (
      <div className="py-12 text-center">
        <InlineLoader text="Loading message content..." />
      </div>
    );
  }

  if (!message) {
    return (
      <div className="py-12 px-4 text-center text-[13px] text-[#6F7169] flex flex-col items-center gap-2">
        <Mail size={24} className="text-[#8E9087]" />
        <span>Select an inbox message to read it safely.</span>
      </div>
    );
  }

  const showHtml = Boolean(message.html_body) && viewMode === 'html';
  const sandboxDoc = message.html_body
    ? `<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{font-family:Inter,system-ui,sans-serif;color:#242821;font-size:13.5px;line-height:1.55;margin:0;padding:12px;word-break:break-word;}img{max-width:100%;height:auto;}a{color:#4A7C59;}</style></head><body>${message.html_body}</body></html>`
    : '';

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2 pb-3 border-b border-[#EDE6DA]">
        <div className="space-y-1 min-w-0">
          {onBack && (
            <button
              type="button"
              onClick={onBack}
              className="inline-flex items-center gap-1 text-[12px] font-medium text-[#4A7C59] hover:underline mb-1 cursor-pointer"
            >
              <ArrowLeft size={13} /> Back to Inbox
            </button>
          )}
          <h4 className="font-serif-editorial text-[20px] font-semibold text-[#242821] leading-snug">
            {message.subject || '(No Subject)'}
          </h4>
          <div className="text-[12px] text-[#4E5149] space-y-0.5">
            <div>
              <span className="text-[#6F7169]">From:</span>{' '}
              <strong>{message.sender_name || message.sender_email}</strong>{' '}
              {message.sender_name && (
                <span className="font-mono-code text-[11px] text-[#6F7169]">
                  &lt;{message.sender_email}&gt;
                </span>
              )}
            </div>
            {message.to.length > 0 && (
              <div>
                <span className="text-[#6F7169]">To:</span>{' '}
                <span>{message.to.join(', ')}</span>
              </div>
            )}
            {message.cc.length > 0 && (
              <div>
                <span className="text-[#6F7169]">CC:</span>{' '}
                <span>{message.cc.join(', ')}</span>
              </div>
            )}
            {message.received_at && (
              <div className="text-[11px] text-[#8E9087]">
                Received: {message.received_at}
              </div>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {message.html_body && message.text_body && (
            <div className="inline-flex rounded-[8px] border border-[#E6DED1] bg-[#FAF6F0] p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setViewMode('html')}
                className={`px-2 py-1 rounded-[6px] cursor-pointer ${
                  viewMode === 'html' ? 'bg-white font-semibold text-[#242821] shadow-xs' : 'text-[#6F7169]'
                }`}
              >
                HTML
              </button>
              <button
                type="button"
                onClick={() => setViewMode('text')}
                className={`px-2 py-1 rounded-[6px] cursor-pointer ${
                  viewMode === 'text' ? 'bg-white font-semibold text-[#242821] shadow-xs' : 'text-[#6F7169]'
                }`}
              >
                Plain Text
              </button>
            </div>
          )}
          <span
            className="inline-flex items-center gap-1 px-2 py-1 rounded-full bg-[#E8F3EB] text-[#2F5B3D] text-[10.5px] font-medium"
            title="HTML content is sanitized and isolated inside a script-disabled iframe"
          >
            <ShieldCheck size={11} /> XSS Sanitized
          </span>
        </div>
      </div>

      {message.attachments.length > 0 && (
        <div className="rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] p-2.5 space-y-1.5">
          <div className="text-[11px] font-medium text-[#6F7169] inline-flex items-center gap-1">
            <Paperclip size={12} /> Attachments ({message.attachments.length}) — Not auto-downloaded for security
          </div>
          <div className="flex flex-wrap gap-2">
            {message.attachments.map((att, idx) => (
              <span
                key={`${att.filename}-${idx}`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-white border border-[#E6DED1] text-[11.5px] text-[#242821]"
              >
                <FileText size={12} className="text-[#6F7169]" />
                <span>{att.filename}</span>
                {att.size_bytes ? (
                  <span className="text-[10.5px] text-[#8E9087]">
                    ({formatAttachmentSize(att.size_bytes)})
                  </span>
                ) : null}
              </span>
            ))}
          </div>
        </div>
      )}

      {showHtml ? (
        <iframe
          title={`Message: ${message.subject}`}
          sandbox=""
          srcDoc={sandboxDoc}
          className="w-full min-h-[280px] rounded-[12px] border border-[#E6DED1] bg-white"
        />
      ) : (
        <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed text-[#242821] bg-[#FAF6F0] rounded-[12px] border border-[#E6DED1] p-4 max-h-[420px] overflow-y-auto">
          {message.text_body || message.snippet || '(Empty message body)'}
        </pre>
      )}
    </div>
  );
};
