import React, { useState } from 'react';
import { Lock, ShieldCheck, Globe } from 'lucide-react';
import { GitHubIcon } from '../common/GitHubIcon';
import { Modal, PrimaryButton, SecondaryButton } from '../common/TerraUI';

interface GitHubConnectModalProps {
  open: boolean;
  onClose: () => void;
  onConfirm: (includePrivateRepos: boolean) => Promise<void>;
  busy?: boolean;
  title?: string;
}

export const GitHubConnectModal: React.FC<GitHubConnectModalProps> = ({
  open,
  onClose,
  onConfirm,
  busy = false,
  title = 'Connect GitHub Account',
}) => {
  const [includePrivate, setIncludePrivate] = useState<boolean>(false);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      subtitle="Choose the least-privileged GitHub permissions needed for your workspace."
      maxWidthClass="max-w-[500px]"
    >
      <div className="p-6 space-y-4">
        <div className="space-y-3">
          <label
            className={`flex items-start gap-3 p-3.5 rounded-[12px] border cursor-pointer transition-colors ${
              !includePrivate
                ? 'bg-[#E5F3E9]/60 border-[#4A7C59]'
                : 'bg-[#FAF6F0] border-[#E6DED1] hover:border-[#C9C1B2]'
            }`}
          >
            <input
              type="radio"
              name="github-scope"
              checked={!includePrivate}
              onChange={() => setIncludePrivate(false)}
              className="mt-1 accent-[#4A7C59]"
            />
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[13.5px] font-semibold text-[#242821]">
                <Globe size={14} className="text-[#4A7C59]" />
                <span>Public Repositories Only (Recommended)</span>
              </div>
              <p className="mt-1 text-[12px] text-[#6F7169] leading-relaxed">
                Requests <code className="font-mono-code">read:user user:email</code>{' '}
                only. Lists and imports your public GitHub repositories without
                granting write or private repository access.
              </p>
            </div>
          </label>

          <label
            className={`flex items-start gap-3 p-3.5 rounded-[12px] border cursor-pointer transition-colors ${
              includePrivate
                ? 'bg-[#FCF4E1]/70 border-[#B58C49]'
                : 'bg-[#FAF6F0] border-[#E6DED1] hover:border-[#C9C1B2]'
            }`}
          >
            <input
              type="radio"
              name="github-scope"
              checked={includePrivate}
              onChange={() => setIncludePrivate(true)}
              className="mt-1 accent-[#4A7C59]"
            />
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[13.5px] font-semibold text-[#242821]">
                <Lock size={14} className="text-[#B58C49]" />
                <span>Include Private Repositories</span>
              </div>
              <p className="mt-1 text-[12px] text-[#6F7169] leading-relaxed">
                Requests GitHub OAuth <code className="font-mono-code">repo</code>{' '}
                scope. Note: GitHub&apos;s OAuth <code className="font-mono-code">repo</code>{' '}
                scope grants broad access to private repositories including write
                permissions under GitHub OAuth Apps. CodeSync only reads metadata and
                default-branch files upon explicit import and never stores provider
                tokens in plaintext.
              </p>
            </div>
          </label>
        </div>

        <div className="p-3 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] flex items-start gap-2.5 text-[12px] text-[#5C5E56]">
          <ShieldCheck size={16} className="text-[#4A7C59] shrink-0 mt-0.5" />
          <span>
            Repositories are only listed first. Nothing is cloned or imported into
            CodeSync until you explicitly click <strong>Import to CodeSync</strong>.
          </span>
        </div>

        <div className="flex justify-end gap-2.5 pt-2">
          <SecondaryButton type="button" onClick={onClose} disabled={busy}>
            Cancel
          </SecondaryButton>
          <PrimaryButton
            type="button"
            disabled={busy}
            onClick={() => onConfirm(includePrivate)}
          >
            <GitHubIcon size={15} />
            <span>
              {busy
                ? 'Connecting to GitHub...'
                : includePrivate
                ? 'Authorize Public & Private Repos'
                : 'Authorize Public Access'}
            </span>
          </PrimaryButton>
        </div>
      </div>
    </Modal>
  );
};
