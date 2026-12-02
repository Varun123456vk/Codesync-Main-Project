import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Bell,
  Clock,
  FolderOpen,
  LayoutGrid,
  LogOut,
  Menu,
  MoreVertical,
  Settings,
  Users,
  Share2,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { CodeSyncLogo } from '../common/CodeSyncLogo';
import { Avatar, Modal, PrimaryButton, SearchInput, StatusBadge } from '../common/TerraUI';

interface WorkspaceShellProps {
  searchQuery?: string;
  onSearchChange?: (q: string) => void;
  activeNav?: 'dashboard' | 'mine' | 'shared' | 'recent' | 'team' | 'settings';
  onSelectFilter?: (filter: 'all' | 'mine' | 'shared' | 'recent') => void;
  notifications?: Array<{ id: string; title: string; time: string }>;
  children: React.ReactNode;
}

export const WorkspaceShell: React.FC<WorkspaceShellProps> = ({
  searchQuery = '',
  onSearchChange,
  activeNav = 'dashboard',
  onSelectFilter,
  notifications = [],
  children,
}) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const displayName = user?.name || user?.username || 'Varun Kumar';
  const displayEmail = user?.email || 'varun@example.com';

  const handleNavClick = (
    key: 'dashboard' | 'mine' | 'shared' | 'recent' | 'team' | 'settings'
  ) => {
    setMobileMenuOpen(false);
    if (key === 'team') {
      navigate('/workspace/team');
      return;
    }
    if (key === 'settings') {
      setSettingsOpen(true);
      return;
    }
    if (location.pathname !== '/dashboard') {
      navigate(`/dashboard${key === 'dashboard' ? '' : `?filter=${key}`}`);
    } else if (onSelectFilter) {
      onSelectFilter(key === 'dashboard' ? 'all' : key);
    }
  };

  const navItems: Array<{
    key: 'dashboard' | 'mine' | 'shared' | 'recent' | 'team' | 'settings';
    label: string;
    icon: React.ReactNode;
  }> = [
    { key: 'dashboard', label: 'Dashboard', icon: <LayoutGrid size={16} /> },
    { key: 'mine', label: 'My Projects', icon: <FolderOpen size={16} /> },
    { key: 'shared', label: 'Shared With Me', icon: <Share2 size={16} /> },
    { key: 'recent', label: 'Recent Projects', icon: <Clock size={16} /> },
    { key: 'team', label: 'Team Members', icon: <Users size={16} /> },
    { key: 'settings', label: 'Settings', icon: <Settings size={16} /> },
  ];

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const sidebarContent = (
    <div className="flex flex-col h-full justify-between px-3.5 py-4">
      <div>
        <div className="px-1.5 mb-6">
          <Link to="/dashboard" className="no-underline">
            <CodeSyncLogo size={34} subtitle="DEVELOPER WORKSPACE" />
          </Link>
        </div>
        <nav className="space-y-1">
          {navItems.map((item) => {
            const isActive = activeNav === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => handleNavClick(item.key)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-[10px] text-[13.5px] font-medium transition-colors cursor-pointer ${
                  isActive
                    ? 'bg-[#73A382] text-white shadow-xs'
                    : 'text-[#4E5149] hover:bg-[#EAE3D6] hover:text-[#242821]'
                }`}
              >
                <span className={isActive ? 'text-white' : 'text-[#6F7169]'}>
                  {item.icon}
                </span>
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="relative pt-4">
        <div
          className="flex items-center justify-between gap-2 p-2.5 rounded-[12px] bg-[#EFEAE0] border border-[#E6DED1] cursor-pointer hover:bg-[#E8E1D4] transition-colors"
          onClick={() => setUserMenuOpen((v) => !v)}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <Avatar name={displayName} size="sm" status="Online" />
            <div className="min-w-0">
              <div className="text-[12.5px] font-semibold text-[#242821] truncate">
                {displayName}
              </div>
              <div className="text-[11px] text-[#6F7169] truncate">
                {displayEmail}
              </div>
            </div>
          </div>
          <MoreVertical size={14} className="text-[#6F7169] shrink-0" />
        </div>

        {userMenuOpen && (
          <div className="absolute bottom-16 left-0 right-0 bg-white rounded-[12px] border border-[#E6DED1] shadow-lg p-1.5 z-30">
            <button
              type="button"
              onClick={() => {
                setUserMenuOpen(false);
                setSettingsOpen(true);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-[12.5px] text-[#242821] hover:bg-[#F5F1EA] cursor-pointer"
            >
              <Settings size={14} /> Workspace Settings
            </button>
            <button
              type="button"
              onClick={handleLogout}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-[12.5px] text-[#C84C45] hover:bg-[#FDECEB] cursor-pointer"
            >
              <LogOut size={14} /> Sign Out
            </button>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#FAF6F0] text-[#242821]">
      {/* Desktop Left Sidebar */}
      <aside className="hidden lg:block w-[224px] shrink-0 bg-[#F5F1EA] border-r border-[#E6DED1] sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-[#242821]/40"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative w-[240px] max-w-[80vw] bg-[#F5F1EA] border-r border-[#E6DED1] h-full z-10">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(false)}
              className="absolute top-4 right-3 p-1.5 rounded-lg text-[#6F7169] hover:bg-[#E6DED1]"
              aria-label="Close navigation"
            >
              <X size={16} />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Bar */}
        <header className="h-[60px] px-4 sm:px-7 bg-[#FAF6F0] border-b border-[#EDE6DA] flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3 flex-1 max-w-[420px]">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#E6DED1] bg-white text-[#242821]"
              aria-label="Open menu"
            >
              <Menu size={16} />
            </button>
            <SearchInput
              value={searchQuery}
              onChange={(v) => onSearchChange?.(v)}
              placeholder="Search projects, repos, tags..."
              className="w-full"
            />
          </div>

          <div className="flex items-center gap-3">
            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                aria-label="Notifications"
                className="relative p-2 rounded-full hover:bg-[#EFEAE0] text-[#4E5149] transition-colors cursor-pointer"
              >
                <Bell size={18} />
                {notifications.length > 0 && (
                  <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#B58C49]" />
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-72 bg-white rounded-[14px] border border-[#E6DED1] shadow-lg p-3 z-40">
                  <div className="flex items-center justify-between pb-2 mb-2 border-b border-[#EDE6DA]">
                    <span className="text-[12.5px] font-semibold">Notifications</span>
                    <StatusBadge tone="green">{notifications.length}</StatusBadge>
                  </div>
                  {notifications.length === 0 ? (
                    <div className="py-4 text-center text-[12px] text-[#6F7169]">
                      All workspace sessions are up to date.
                    </div>
                  ) : (
                    <div className="space-y-2 max-h-60 overflow-y-auto">
                      {notifications.map((n) => (
                        <div
                          key={n.id}
                          className="p-2 rounded-lg bg-[#FAF6F0] border border-[#EDE6DA] text-[12px]"
                        >
                          <div className="font-medium text-[#242821]">{n.title}</div>
                          <div className="text-[11px] text-[#6F7169] mt-0.5">{n.time}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="cursor-pointer rounded-full"
              title={`${displayName} (${displayEmail})`}
            >
              <Avatar name={displayName} size="sm" />
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-7 max-w-[1360px] w-full mx-auto">
          {children}
        </main>
      </div>

      {/* Workspace Settings Modal */}
      <Modal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        title="Workspace Settings"
        subtitle="Manage your CodeSync profile and active session."
        maxWidthClass="max-w-[460px]"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-center gap-3 p-3.5 rounded-[12px] bg-[#FAF6F0] border border-[#E6DED1]">
            <Avatar name={displayName} size="md" status="Online" />
            <div>
              <div className="font-semibold text-[#242821]">{displayName}</div>
              <div className="text-[12.5px] text-[#6F7169]">{displayEmail}</div>
            </div>
          </div>
          <div className="text-[12.5px] text-[#6F7169] space-y-1.5">
            <div className="flex justify-between py-1 border-b border-[#EDE6DA]">
              <span>Username</span>
              <span className="font-mono-code text-[#242821]">{user?.username}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-[#EDE6DA]">
              <span>Execution Runner</span>
              <span className="text-[#4A7C59] font-medium">Isolated Python 3.13</span>
            </div>
            <div className="flex justify-between py-1">
              <span>Collaboration Transport</span>
              <span className="text-[#4A7C59] font-medium">Yjs CRDT + WebSocket</span>
            </div>
          </div>
          <div className="flex items-center justify-between pt-2">
            <button
              type="button"
              onClick={handleLogout}
              className="text-[13px] font-medium text-[#C84C45] hover:underline cursor-pointer"
            >
              Sign out of workspace
            </button>
            <PrimaryButton type="button" onClick={() => setSettingsOpen(false)}>
              Done
            </PrimaryButton>
          </div>
        </div>
      </Modal>
    </div>
  );
};
