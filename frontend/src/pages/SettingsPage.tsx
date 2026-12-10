import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Bell,
  CheckCircle2,
  Code2,
  LogOut,
  Mail,
  Save,
  ShieldCheck,
  User as UserIcon,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLoading } from '../context/LoadingContext';
import { authApi } from '../services/api';
import { WorkspaceShell } from '../components/layout/WorkspaceShell';
import { ErrorState, InlineLoader } from '../components/common/LoadingStates';
import { EmailIntegrationSettings } from '../components/integrations/EmailIntegrationSettings';
import { GitHubIntegrationSettings } from '../components/github/GitHubIntegrationSettings';
import {
  Avatar,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
} from '../components/common/TerraUI';

export const SettingsPage: React.FC = () => {
  const { user, supabaseUser, logout, refreshUser } = useAuth();
  const { finishNavigation } = useLoading();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab =
    searchParams.get('tab') === 'integrations' ||
    searchParams.has('email_oauth') ||
    searchParams.has('github_oauth') ||
    searchParams.has('github_error')
      ? 'integrations'
      : 'account';
  const [activeTab, setActiveTab] = useState<'account' | 'integrations'>(initialTab);

  const [fullName, setFullName] = useState(user?.full_name || user?.name || '');
  const [avatarUrl, setAvatarUrl] = useState(user?.avatar_url || '');
  const [bio, setBio] = useState(String(user?.preferences?.bio || ''));
  const [defaultLanguage, setDefaultLanguage] = useState(
    String(user?.preferences?.default_language || 'Python')
  );
  const [editorTheme, setEditorTheme] = useState<'light' | 'dark'>(
    user?.preferences?.editor_theme === 'dark' ? 'dark' : 'light'
  );
  const [tabSize, setTabSize] = useState<number>(
    Number(user?.preferences?.tab_size || 4)
  );
  const [emailNotifications, setEmailNotifications] = useState<boolean>(
    user?.preferences?.email_notifications !== false
  );
  const [realtimeNotifications, setRealtimeNotifications] = useState<boolean>(
    user?.preferences?.realtime_notifications !== false
  );

  const [profileLoading, setProfileLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const loadProfile = async () => {
      try {
        const fresh = await authApi.me();
        if (!active) return;
        setFullName(fresh.full_name || fresh.name || '');
        setAvatarUrl(fresh.avatar_url || '');
        setBio(String(fresh.preferences?.bio || ''));
        setDefaultLanguage(String(fresh.preferences?.default_language || 'Python'));
        setEditorTheme(fresh.preferences?.editor_theme === 'dark' ? 'dark' : 'light');
        setTabSize(Number(fresh.preferences?.tab_size || 4));
        setEmailNotifications(fresh.preferences?.email_notifications !== false);
        setRealtimeNotifications(fresh.preferences?.realtime_notifications !== false);
      } catch {
        // Fallback to context user if offline
      } finally {
        if (active) setProfileLoading(false);
        finishNavigation();
      }
    };
    void loadProfile();
    return () => {
      active = false;
    };
  }, [finishNavigation]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);
    setError(null);
    try {
      await authApi.updateProfile({
        full_name: fullName.trim() || undefined,
        avatar_url: avatarUrl.trim() || undefined,
        preferences: {
          bio: bio.trim(),
          default_language: defaultLanguage,
          editor_theme: editorTheme,
          tab_size: tabSize,
          email_notifications: emailNotifications,
          realtime_notifications: realtimeNotifications,
        },
      });
      await refreshUser();
      setFeedback('Profile and workspace preferences saved.');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to save workspace settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleSignOut = async () => {
    await logout();
    navigate('/', { replace: true });
  };

  const displayName = fullName || user?.name || user?.username || 'Developer';
  const authProvider =
    (supabaseUser?.app_metadata?.provider as string | undefined) || 'email';

  return (
    <WorkspaceShell activeNav="settings">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="font-mono-code text-[11px] uppercase tracking-wider text-[#6F7169]">
            WORKSPACE / SETTINGS
          </div>
          <h1 className="mt-1 font-serif-editorial text-[32px] font-semibold text-[#242821] leading-tight">
            Account &amp; Workspace Settings
          </h1>
          <p className="mt-1 text-[13.5px] text-[#6F7169]">
            Manage your CodeSync profile, IDE defaults, notification preferences, and connected email integrations.
          </p>
        </div>

        <SecondaryButton
          type="button"
          onClick={handleSignOut}
          className="text-[#C84C45]! border-[#F4C7C3]! hover:bg-[#FDECEB]!"
        >
          <LogOut size={14} />
          <span>Sign Out</span>
        </SecondaryButton>
      </div>

      {/* Settings Sub-Navigation */}
      <div className="mt-5 flex items-center gap-2 border-b border-[#E6DED1] pb-3">
        <button
          type="button"
          onClick={() => {
            setActiveTab('account');
            const next = new URLSearchParams(searchParams);
            next.delete('tab');
            setSearchParams(next, { replace: true });
          }}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-[10px] text-[13px] font-medium transition-colors cursor-pointer ${
            activeTab === 'account'
              ? 'bg-[#242821] text-white'
              : 'bg-white border border-[#E6DED1] text-[#4E5149] hover:bg-[#FAF6F0]'
          }`}
        >
          <UserIcon size={14} />
          <span>Account &amp; Preferences</span>
        </button>

        <button
          type="button"
          onClick={() => {
            setActiveTab('integrations');
            const next = new URLSearchParams(searchParams);
            next.set('tab', 'integrations');
            setSearchParams(next, { replace: true });
          }}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-[10px] text-[13px] font-medium transition-colors cursor-pointer ${
            activeTab === 'integrations'
              ? 'bg-[#4A7C59] text-white'
              : 'bg-white border border-[#E6DED1] text-[#4E5149] hover:bg-[#FAF6F0]'
          }`}
        >
          <Mail size={14} />
          <span>Integrations &rarr; GitHub &amp; Email</span>
        </button>
      </div>

      {activeTab === 'integrations' ? (
        <div className="mt-6 space-y-6">
          <GitHubIntegrationSettings />
          <EmailIntegrationSettings />
        </div>
      ) : (
        <>

      {feedback && (
        <div className="mt-4 px-4 py-2.5 rounded-[10px] bg-[#E5F3E9] border border-[#CBEAD2] text-[#2F6340] text-[13px] flex items-center gap-2">
          <CheckCircle2 size={15} />
          <span>{feedback}</span>
        </div>
      )}

      {error && <ErrorState message={error} className="mt-4" />}

      {profileLoading && (
        <div className="mt-4">
          <InlineLoader text="Loading profile settings..." />
        </div>
      )}

      <form
        onSubmit={handleSave}
        className="mt-6 grid grid-cols-1 lg:grid-cols-[1fr_340px] gap-6 items-start"
      >
        <div className="space-y-6">
          {/* Profile Card */}
          <section className="bg-white rounded-[16px] border border-[#E6DED1] p-6 shadow-(--shadow-card) space-y-4">
            <div className="flex items-center gap-2 text-[15px] font-semibold text-[#242821]">
              <UserIcon size={16} className="text-[#4A7C59]" />
              <span>Profile Details</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                  Full Name
                </label>
                <input
                  type="text"
                  maxLength={100}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Enter your display name"
                  className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
                />
              </div>

              <div>
                <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                  Username
                </label>
                <input
                  type="text"
                  disabled
                  value={user?.username || ''}
                  className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#F5F1EA] border border-[#E6DED1] text-[13.5px] text-[#6F7169]"
                />
              </div>
            </div>

            <div>
              <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                Avatar Image URL (Optional)
              </label>
              <input
                type="url"
                maxLength={500}
                value={avatarUrl}
                onChange={(e) => setAvatarUrl(e.target.value)}
                placeholder="https://..."
                className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13.5px] focus:outline-none focus:border-[#4A7C59]"
              />
            </div>

            <div>
              <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                Bio / Team Role Note
              </label>
              <textarea
                rows={2}
                maxLength={250}
                value={bio}
                onChange={(e) => setBio(e.target.value)}
                placeholder="Short note shown in your profile settings"
                className="w-full px-3.5 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px] focus:outline-none focus:border-[#4A7C59] resize-none"
              />
            </div>
          </section>

          {/* IDE & Notification Preferences */}
          <section className="bg-white rounded-[16px] border border-[#E6DED1] p-6 shadow-(--shadow-card) space-y-4">
            <div className="flex items-center gap-2 text-[15px] font-semibold text-[#242821]">
              <Code2 size={16} className="text-[#4A7C59]" />
              <span>Editor &amp; Notification Preferences</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                  Default Language
                </label>
                <select
                  value={defaultLanguage}
                  onChange={(e) => setDefaultLanguage(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
                >
                  <option value="Python">Python</option>
                  <option value="JavaScript">JavaScript</option>
                  <option value="TypeScript">TypeScript</option>
                </select>
              </div>

              <div>
                <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                  Editor Theme
                </label>
                <select
                  value={editorTheme}
                  onChange={(e) =>
                    setEditorTheme(e.target.value === 'dark' ? 'dark' : 'light')
                  }
                  className="w-full px-3 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
                >
                  <option value="light">Terra Light</option>
                  <option value="dark">Terra Dark</option>
                </select>
              </div>

              <div>
                <label className="block text-[12.5px] font-medium text-[#242821] mb-1.5">
                  Tab Indentation
                </label>
                <select
                  value={tabSize}
                  onChange={(e) => setTabSize(Number(e.target.value))}
                  className="w-full px-3 py-2.5 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] text-[13px]"
                >
                  <option value={2}>2 Spaces</option>
                  <option value={4}>4 Spaces</option>
                </select>
              </div>
            </div>

            <div className="pt-2 space-y-2.5">
              <label className="flex items-center justify-between p-3 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] cursor-pointer">
                <div className="flex items-center gap-2.5 text-[13px]">
                  <Bell size={15} className="text-[#4A7C59]" />
                  <span>Real-time bell alerts for invitations &amp; role updates</span>
                </div>
                <input
                  type="checkbox"
                  checked={realtimeNotifications}
                  onChange={(e) => setRealtimeNotifications(e.target.checked)}
                  className="accent-[#4A7C59]"
                />
              </label>

              <label className="flex items-center justify-between p-3 rounded-[10px] bg-[#FAF6F0] border border-[#E6DED1] cursor-pointer">
                <div className="flex items-center gap-2.5 text-[13px]">
                  <Bell size={15} className="text-[#6F7169]" />
                  <span>Receive project invitation email alerts</span>
                </div>
                <input
                  type="checkbox"
                  checked={emailNotifications}
                  onChange={(e) => setEmailNotifications(e.target.checked)}
                  className="accent-[#4A7C59]"
                />
              </label>
            </div>

            <div className="flex justify-end pt-2">
              <PrimaryButton
                type="submit"
                loading={saving}
                loadingText="Saving preferences..."
              >
                <Save size={14} />
                <span>Save Preferences</span>
              </PrimaryButton>
            </div>
          </section>
        </div>

        {/* Supabase Authenticated Identity Sidebar */}
        <aside className="bg-white rounded-[16px] border border-[#E6DED1] p-5 shadow-(--shadow-card) space-y-4">
          <div className="flex items-center gap-3 pb-4 border-b border-[#EDE6DA]">
            <Avatar name={displayName} size="lg" status="Online" />
            <div className="min-w-0">
              <div className="font-serif-editorial text-[20px] font-semibold text-[#242821] truncate">
                {displayName}
              </div>
              <div className="text-[12.5px] text-[#6F7169] truncate">
                {supabaseUser?.email || user?.email}
              </div>
            </div>
          </div>

          <div className="space-y-2.5 text-[12.5px]">
            <div className="flex items-center justify-between py-1 border-b border-[#F0ECE4]">
              <span className="text-[#6F7169]">Identity Provider</span>
              <StatusBadge tone="green">
                <span className="inline-flex items-center gap-1 capitalize">
                  <ShieldCheck size={12} /> {authProvider}
                </span>
              </StatusBadge>
            </div>
            <div className="flex items-center justify-between py-1 border-b border-[#F0ECE4] gap-2">
              <span className="text-[#6F7169] shrink-0">Supabase UID</span>
              <span className="font-mono-code text-[11px] text-[#242821] truncate">
                {supabaseUser?.id || user?.supabase_user_id || 'Verified'}
              </span>
            </div>
            <div className="flex items-center justify-between py-1">
              <span className="text-[#6F7169]">Member Since</span>
              <span className="text-[#242821]">
                {user?.created_at
                  ? new Date(user.created_at).toLocaleDateString()
                  : 'Active'}
              </span>
            </div>
          </div>
        </aside>
      </form>
        </>
      )}
    </WorkspaceShell>
  );
};
