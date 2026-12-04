import React, { useState } from 'react';
import {
  Code2,
  Database,
  FolderCode,
  Globe,
  Laptop,
  Lock,
  Plus,
  Terminal,
  Users,
  X,
} from 'lucide-react';
import { projectsApi } from '../../services/api';
import type { Project } from '../../types';
import { Modal, PrimaryButton, SecondaryButton } from '../common/TerraUI';

interface CreateProjectModalProps {
  open: boolean;
  onClose: () => void;
  existingNames: string[];
  onCreated: (project: Project) => void;
}

const ICONS = [
  { id: 'code', icon: <Code2 size={17} />, label: 'Code' },
  { id: 'globe', icon: <Globe size={17} />, label: 'Web' },
  { id: 'database', icon: <Database size={17} />, label: 'Data' },
  { id: 'terminal', icon: <Terminal size={17} />, label: 'CLI' },
  { id: 'folder', icon: <FolderCode size={17} />, label: 'Module' },
  { id: 'monitor', icon: <Laptop size={17} />, label: 'App' },
];

const LANGUAGES = ['Python', 'JavaScript', 'TypeScript', 'Java', 'C++', 'Go'];

const TEMPLATES = [
  {
    name: 'Blank Project',
    desc: 'Minimal starter workspace with README.',
  },
  {
    name: 'Basic Project',
    desc: 'Entry script, helper module, and config.',
  },
  {
    name: 'Web Application',
    desc: 'API server routes, models, and tests.',
  },
  {
    name: 'Python Application',
    desc: 'Python package layout ready for debugging.',
  },
];

export const CreateProjectModal: React.FC<CreateProjectModalProps> = ({
  open,
  onClose,
  existingNames,
  onCreated,
}) => {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [icon, setIcon] = useState('code');
  const [language, setLanguage] = useState('Python');
  const [template, setTemplate] = useState('Web Application');
  const [visibility, setVisibility] = useState<'private' | 'shared'>('private');
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteEmails, setInviteEmails] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleAddInvite = () => {
    const clean = inviteEmail.trim().toLowerCase();
    if (!clean) return;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(clean)) {
      setError('Enter a valid collaborator email address.');
      return;
    }
    if (!inviteEmails.includes(clean)) {
      setInviteEmails((prev) => [...prev, clean]);
    }
    setInviteEmail('');
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const trimmed = name.trim();
    if (!trimmed) {
      setError('Project name is required.');
      return;
    }
    if (
      existingNames.some(
        (n) => n.trim().toLowerCase() === trimmed.toLowerCase()
      )
    ) {
      setError('A project with this name already exists in your workspace.');
      return;
    }

    setSubmitting(true);
    try {
      const created = await projectsApi.create({
        name: trimmed,
        description: description.trim() || undefined,
        icon,
        visibility,
        programming_language: language,
        template,
        invite_emails: inviteEmails,
      });
      setName('');
      setDescription('');
      setInviteEmails([]);
      onCreated(created);
      onClose();
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(
        typeof detail === 'string'
          ? detail
          : 'Unable to create project. Please try again.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      maxWidthClass="max-w-[700px]"
      title={
        <span className="inline-flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-[#4A7C59]" />
          Create a New Project
        </span>
      }
      subtitle="Set up your workspace and start building together seamlessly."
    >
      <form onSubmit={handleSubmit}>
        <div className="px-6 py-5 max-h-[72vh] overflow-y-auto space-y-6">
          {error && (
            <div className="p-3 rounded-[10px] bg-[#FDECEB] border border-[#F4C7C3] text-[12.5px] text-[#B33A34]">
              {error}
            </div>
          )}

          {/* STEP 1 */}
          <section className="space-y-4">
            <div className="flex items-center gap-2.5">
              <span className="px-2 py-0.5 rounded bg-[#EFEAE0] border border-[#E6DED1] font-mono-code text-[10.5px] font-semibold text-[#5C5E56]">
                STEP 1
              </span>
              <h3 className="font-serif-editorial text-[17px] font-semibold text-[#242821]">
                Project Information
              </h3>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-[12.5px] font-medium text-[#242821]">
                  Project Name <span className="text-[#C84C45]">*</span>
                </label>
                <span className="text-[11px] font-mono-code text-[#8E9087]">
                  {name.length} / 64
                </span>
              </div>
              <input
                type="text"
                maxLength={64}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Distributed Cache Mesh"
                className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59] focus:bg-white"
              />
              <p className="mt-1 text-[11.5px] text-[#6F7169]">
                Choose a meaningful and clear name for your development workspace.
              </p>
            </div>

            <div>
              <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                Description <span className="text-[#8E9087] font-normal">(Optional)</span>
              </label>
              <textarea
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Briefly describe what you're building, target architecture, or module focus..."
                className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59] focus:bg-white resize-none"
              />
            </div>

            <div>
              <label className="block text-[12.5px] font-medium text-[#242821] mb-2">
                Project Icon
              </label>
              <div className="flex items-center gap-2.5 flex-wrap">
                {ICONS.map((item) => {
                  const active = icon === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setIcon(item.id)}
                      title={item.label}
                      className={`w-10 h-10 rounded-full flex items-center justify-center border transition-colors cursor-pointer ${
                        active
                          ? 'bg-[#E5F3E9] text-[#4A7C59] border-[#4A7C59] ring-2 ring-[#4A7C59]/15'
                          : 'bg-[#F5F1EA] text-[#5C5E56] border-[#E6DED1] hover:bg-[#EAE3D6]'
                      }`}
                    >
                      {item.icon}
                    </button>
                  );
                })}
              </div>
            </div>
          </section>

          <hr className="border-[#EDE6DA]" />

          {/* STEP 2 */}
          <section className="space-y-4">
            <div className="flex items-center gap-2.5">
              <span className="px-2 py-0.5 rounded bg-[#EFEAE0] border border-[#E6DED1] font-mono-code text-[10.5px] font-semibold text-[#5C5E56]">
                STEP 2
              </span>
              <h3 className="font-serif-editorial text-[17px] font-semibold text-[#242821]">
                Development Configuration
              </h3>
            </div>

            <div>
              <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                Programming Language <span className="text-[#C84C45]">*</span>
              </label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] text-[#242821] focus:outline-none focus:border-[#4A7C59] focus:bg-white"
              >
                {LANGUAGES.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </select>
              {language !== 'Python' && (
                <p className="mt-1 text-[11.5px] text-[#B58C49]">
                  Note: Isolated execution &amp; step-through debugging currently run Python (.py) files; other languages open in Monaco with collaborative editing.
                </p>
              )}
            </div>

            <div>
              <label className="block text-[12.5px] font-medium text-[#242821] mb-2">
                Project Template
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {TEMPLATES.map((tpl) => {
                  const selected = template === tpl.name;
                  return (
                    <button
                      key={tpl.name}
                      type="button"
                      onClick={() => setTemplate(tpl.name)}
                      className={`text-left p-3.5 rounded-[12px] border transition-colors cursor-pointer ${
                        selected
                          ? 'bg-[#E8F3EB]/70 border-[#4A7C59]'
                          : 'bg-[#FAF6F0] border-[#E6DED1] hover:bg-[#F5F1EA]'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-[13px] font-semibold text-[#242821]">
                          {tpl.name}
                        </span>
                        <span
                          className={`w-3.5 h-3.5 rounded-full border ${
                            selected
                              ? 'border-[#4A7C59] bg-[#4A7C59]'
                              : 'border-[#C9C1B2]'
                          }`}
                        />
                      </div>
                      <p className="mt-1 text-[11.5px] text-[#6F7169]">
                        {tpl.desc}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          </section>

          <hr className="border-[#EDE6DA]" />

          {/* STEP 3 */}
          <section className="space-y-4">
            <div className="flex items-center gap-2.5">
              <span className="px-2 py-0.5 rounded bg-[#EFEAE0] border border-[#E6DED1] font-mono-code text-[10.5px] font-semibold text-[#5C5E56]">
                STEP 3
              </span>
              <h3 className="font-serif-editorial text-[17px] font-semibold text-[#242821]">
                Access &amp; Collaboration
              </h3>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                {
                  id: 'private' as const,
                  title: 'Private Project',
                  desc: 'Only you and invited members can access.',
                  icon: <Lock size={15} />,
                },
                {
                  id: 'shared' as const,
                  title: 'Shared Project',
                  desc: 'Visible to workspace collaborators.',
                  icon: <Users size={15} />,
                },
              ].map((opt) => {
                const selected = visibility === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setVisibility(opt.id)}
                    className={`text-left p-3.5 rounded-[12px] border flex items-start gap-3 transition-colors cursor-pointer ${
                      selected
                        ? 'bg-[#E8F3EB]/70 border-[#4A7C59]'
                        : 'bg-[#FAF6F0] border-[#E6DED1] hover:bg-[#F5F1EA]'
                    }`}
                  >
                    <span className="w-8 h-8 rounded-lg bg-white border border-[#E6DED1] flex items-center justify-center text-[#4A7C59] shrink-0">
                      {opt.icon}
                    </span>
                    <div>
                      <div className="text-[13px] font-semibold text-[#242821]">
                        {opt.title}
                      </div>
                      <p className="text-[11.5px] text-[#6F7169]">{opt.desc}</p>
                    </div>
                  </button>
                );
              })}
            </div>

            <div>
              <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                Invite Collaborators
              </label>
              <div className="flex gap-2">
                <input
                  type="email"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleAddInvite();
                    }
                  }}
                  placeholder="collaborator@example.com"
                  className="flex-1 px-3.5 py-2 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59] focus:bg-white"
                />
                <SecondaryButton type="button" onClick={handleAddInvite}>
                  <Plus size={14} /> Add
                </SecondaryButton>
              </div>
              {inviteEmails.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {inviteEmails.map((em) => (
                    <span
                      key={em}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#E5F3E9] text-[#2F6340] border border-[#CBEAD2] text-[12px]"
                    >
                      {em}
                      <button
                        type="button"
                        onClick={() =>
                          setInviteEmails((prev) => prev.filter((x) => x !== em))
                        }
                        className="hover:text-[#C84C45] cursor-pointer"
                      >
                        <X size={12} />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </section>
        </div>

        <div className="px-6 py-4 bg-[#FAF6F0] border-t border-[#EDE6DA] flex items-center justify-end gap-3">
          <SecondaryButton type="button" onClick={onClose} disabled={submitting}>
            Cancel
          </SecondaryButton>
          <PrimaryButton
            type="submit"
            loading={submitting}
            loadingText="Creating project..."
          >
            Create Project
          </PrimaryButton>
        </div>
      </form>
    </Modal>
  );
};
