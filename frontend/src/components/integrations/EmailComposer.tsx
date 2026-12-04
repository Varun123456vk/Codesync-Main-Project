import React, { useEffect, useState } from 'react';
import { CheckCircle2, Paperclip, Send, X } from 'lucide-react';
import { emailIntegrationsApi } from '../../services/api';
import type {
  EmailAttachmentInput,
  EmailIntegrationAccount,
  EmailSendResponse,
} from '../../types';
import { PrimaryButton } from '../common/TerraUI';

interface EmailComposerProps {
  accounts: EmailIntegrationAccount[];
  defaultAccountId?: string;
  onSent?: (res: EmailSendResponse) => void;
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const BLOCKED_EXTS = ['.exe', '.bat', '.cmd', '.com', '.msi', '.scr', '.ps1', '.vbs', '.js', '.jar', '.dll', '.sh'];
const MAX_FILE_BYTES = 5 * 1024 * 1024;

function parseAddressList(raw: string): { valid: string[]; invalid: string[] } {
  const parts = raw
    .split(/[,\n;]+/)
    .map((x) => x.trim())
    .filter(Boolean);
  const valid: string[] = [];
  const invalid: string[] = [];
  parts.forEach((p) => {
    if (EMAIL_RE.test(p)) valid.push(p);
    else invalid.push(p);
  });
  return { valid, invalid };
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || '');
      const comma = result.indexOf(',');
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(new Error(`Unable to read attachment ${file.name}`));
    reader.readAsDataURL(file);
  });
}

export const EmailComposer: React.FC<EmailComposerProps> = ({
  accounts,
  defaultAccountId,
  onSent,
}) => {
  const activeAccounts = accounts.filter((a) => a.connection_status !== 'disconnected');
  const [selectedAccountId, setSelectedAccountId] = useState(
    defaultAccountId || activeAccounts[0]?.id || ''
  );
  const [toRaw, setToRaw] = useState('');
  const [showCcBcc, setShowCcBcc] = useState(false);
  const [ccRaw, setCcRaw] = useState('');
  const [bccRaw, setBccRaw] = useState('');
  const [subject, setSubject] = useState('');
  const [bodyMode, setBodyMode] = useState<'text' | 'html'>('text');
  const [bodyContent, setBodyContent] = useState('');
  const [attachments, setAttachments] = useState<
    Array<EmailAttachmentInput & { size: number }>
  >([]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sentNotice, setSentNotice] = useState<string | null>(null);

  useEffect(() => {
    if (defaultAccountId && activeAccounts.some((a) => a.id === defaultAccountId)) {
      setSelectedAccountId(defaultAccountId);
    } else if (
      !activeAccounts.some((a) => a.id === selectedAccountId) &&
      activeAccounts[0]
    ) {
      setSelectedAccountId(activeAccounts[0].id);
    }
  }, [defaultAccountId, activeAccounts, selectedAccountId]);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    const chosen = Array.from(e.target.files || []);
    e.target.value = '';
    if (!chosen.length) return;
    if (attachments.length + chosen.length > 5) {
      setError('Up to 5 attachments can be attached to a single email.');
      return;
    }

    const added: Array<EmailAttachmentInput & { size: number }> = [];
    for (const f of chosen) {
      const lower = f.name.toLowerCase();
      if (BLOCKED_EXTS.some((ext) => lower.endsWith(ext))) {
        setError(`Attachment '${f.name}' is blocked for security reasons.`);
        return;
      }
      if (f.size > MAX_FILE_BYTES) {
        setError(`Attachment '${f.name}' exceeds the 5 MB limit.`);
        return;
      }
      const b64 = await fileToBase64(f);
      added.push({
        filename: f.name,
        content_type: f.type || 'application/octet-stream',
        content_base64: b64,
        size: f.size,
      });
    }
    setAttachments((prev) => [...prev, ...added]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSentNotice(null);

    if (!selectedAccountId) {
      setError('Please connect and select an email account first.');
      return;
    }

    const parsedTo = parseAddressList(toRaw);
    const parsedCc = parseAddressList(ccRaw);
    const parsedBcc = parseAddressList(bccRaw);
    const allInvalid = [...parsedTo.invalid, ...parsedCc.invalid, ...parsedBcc.invalid];
    if (allInvalid.length > 0) {
      setError(`Invalid recipient email address(es): ${allInvalid.join(', ')}`);
      return;
    }
    if (parsedTo.valid.length === 0) {
      setError('Enter at least one valid To recipient.');
      return;
    }
    if (!subject.trim()) {
      setError('Subject is required.');
      return;
    }
    if (!bodyContent.trim()) {
      setError('Email body cannot be empty.');
      return;
    }

    setSending(true);
    try {
      const res = await emailIntegrationsApi.send(selectedAccountId, {
        to: parsedTo.valid,
        cc: parsedCc.valid,
        bcc: parsedBcc.valid,
        subject: subject.trim(),
        text_body: bodyMode === 'text' ? bodyContent : undefined,
        html_body: bodyMode === 'html' ? bodyContent : undefined,
        attachments: attachments.map(({ filename, content_type, content_base64 }) => ({
          filename,
          content_type,
          content_base64,
        })),
      });
      setSentNotice(
        `${res.detail}${res.message_id ? ` (Provider ID: ${res.message_id})` : ''}`
      );
      setToRaw('');
      setCcRaw('');
      setBccRaw('');
      setSubject('');
      setBodyContent('');
      setAttachments([]);
      onSent?.(res);
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
          'Failed to submit email through your connected provider.'
      );
    } finally {
      setSending(false);
    }
  };

  if (activeAccounts.length === 0) {
    return (
      <div className="rounded-[14px] bg-[#FAF6F0] border border-[#E6DED1] p-6 text-center text-[13px] text-[#6F7169]">
        Connect a Gmail or Outlook account above to compose and send emails from CodeSync.
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#EDE6DA]">
        <div>
          <h3 className="font-serif-editorial text-[20px] font-semibold text-[#242821]">
            Compose Email
          </h3>
          <p className="text-[12px] text-[#6F7169]">
            Sent directly through your authorized Gmail or Outlook OAuth connection.
          </p>
        </div>

        <div className="inline-flex rounded-[8px] border border-[#E6DED1] bg-[#FAF6F0] p-0.5 text-[11.5px]">
          <button
            type="button"
            onClick={() => setBodyMode('text')}
            className={`px-2.5 py-1 rounded-[6px] cursor-pointer ${
              bodyMode === 'text' ? 'bg-white font-semibold text-[#242821] shadow-xs' : 'text-[#6F7169]'
            }`}
          >
            Plain Text
          </button>
          <button
            type="button"
            onClick={() => setBodyMode('html')}
            className={`px-2.5 py-1 rounded-[6px] cursor-pointer ${
              bodyMode === 'html' ? 'bg-white font-semibold text-[#242821] shadow-xs' : 'text-[#6F7169]'
            }`}
          >
            HTML
          </button>
        </div>
      </div>

      {sentNotice && (
        <div className="rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] px-3.5 py-2.5 text-[12.5px] text-[#2F6340] flex items-center gap-2">
          <CheckCircle2 size={15} className="shrink-0" />
          <span>{sentNotice}</span>
        </div>
      )}

      {error && (
        <div className="rounded-[10px] bg-[#FDECEB] border border-[#F5C6C3] px-3.5 py-2.5 text-[12.5px] text-[#9E3530]">
          {error}
        </div>
      )}

      <div>
        <label className="block text-[12px] font-medium text-[#242821] mb-1">
          From (Authenticated Connected Account)
        </label>
        <select
          value={selectedAccountId}
          onChange={(e) => setSelectedAccountId(e.target.value)}
          className="w-full px-3.5 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
        >
          {activeAccounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.email_address} ({a.provider === 'gmail' ? 'Gmail' : 'Outlook'})
            </option>
          ))}
        </select>
      </div>

      <div>
        <div className="flex items-center justify-between mb-1">
          <label className="block text-[12px] font-medium text-[#242821]">
            To (comma-separated for multiple recipients)
          </label>
          <button
            type="button"
            onClick={() => setShowCcBcc((v) => !v)}
            className="text-[11.5px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
          >
            {showCcBcc ? 'Hide CC / BCC' : '+ Add CC / BCC'}
          </button>
        </div>
        <input
          type="text"
          required
          value={toRaw}
          onChange={(e) => setToRaw(e.target.value)}
          placeholder="teammate@gmail.com, reviewer@company.com"
          className="w-full px-3.5 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59]"
        />
      </div>

      {showCcBcc && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-[12px] font-medium text-[#242821] mb-1">
              CC
            </label>
            <input
              type="text"
              value={ccRaw}
              onChange={(e) => setCcRaw(e.target.value)}
              placeholder="lead@example.com"
              className="w-full px-3.5 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59]"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium text-[#242821] mb-1">
              BCC
            </label>
            <input
              type="text"
              value={bccRaw}
              onChange={(e) => setBccRaw(e.target.value)}
              placeholder="archive@example.com"
              className="w-full px-3.5 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59]"
            />
          </div>
        </div>
      )}

      <div>
        <label className="block text-[12px] font-medium text-[#242821] mb-1">
          Subject
        </label>
        <input
          type="text"
          required
          maxLength={300}
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          placeholder="Subject line"
          className="w-full px-3.5 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59]"
        />
      </div>

      <div>
        <label className="block text-[12px] font-medium text-[#242821] mb-1">
          {bodyMode === 'html' ? 'HTML Message Body' : 'Plain Text Message Body'}
        </label>
        <textarea
          rows={6}
          required
          value={bodyContent}
          onChange={(e) => setBodyContent(e.target.value)}
          placeholder={
            bodyMode === 'html'
              ? '<p>Hello team, sharing an update from CodeSync...</p>'
              : 'Write your message...'
          }
          className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59]"
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[9px] border border-[#E6DED1] bg-[#FAF6F0] hover:bg-[#EFEAE0] text-[12px] font-medium text-[#242821] cursor-pointer">
            <Paperclip size={13} />
            <span>Attach Files</span>
            <input
              type="file"
              multiple
              onChange={(e) => void handleFileChange(e)}
              className="hidden"
            />
          </label>
          {attachments.map((att, idx) => (
            <span
              key={`${att.filename}-${idx}`}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#E8F3EB] text-[#2F5B3D] text-[11px]"
            >
              <span>{att.filename}</span>
              <button
                type="button"
                onClick={() =>
                  setAttachments((prev) => prev.filter((_, i) => i !== idx))
                }
                aria-label={`Remove ${att.filename}`}
                className="cursor-pointer"
              >
                <X size={11} />
              </button>
            </span>
          ))}
        </div>

        <PrimaryButton
          type="submit"
          loading={sending}
          loadingText="Sending email..."
        >
          <Send size={14} />
          <span>Send Email</span>
        </PrimaryButton>
      </div>
    </form>
  );
};
