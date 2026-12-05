import React, { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Bell,
  Check,
  CheckCheck,
  Clock,
  FolderOpen,
  LayoutGrid,
  LogOut,
  Mail,
  Menu,
  MoreVertical,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Settings,
  Share2,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLoading } from '../../context/LoadingContext';
import {
  WS_BASE_URL,
  authApi,
  getAccessToken,
  notificationsApi,
  teamApi,
} from '../../services/api';
import type { Invitation, WorkspaceNotification } from '../../types';
import { CodeSyncLogo } from '../common/CodeSyncLogo';
import { InvitationNotificationModal } from '../common/InvitationNotificationModal';
import { ErrorState, InlineLoader } from '../common/LoadingStates';
import { Avatar, SearchInput, StatusBadge } from '../common/TerraUI';

interface WorkspaceShellProps {
  searchQuery?: string;
  onSearchChange?: (q: string) => void;
  activeNav?: 'dashboard' | 'mine' | 'shared' | 'recent' | 'team' | 'settings';
  onSelectFilter?: (filter: 'all' | 'mine' | 'shared' | 'recent') => void;
  onNotificationEvent?: () => void;
  children: React.ReactNode;
}

function formatNotifTime(iso: string): string {
  const diffMs = Math.max(0, Date.now() - new Date(iso).getTime());
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return 'Just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return new Date(iso).toLocaleDateString();
}

export const WorkspaceShell: React.FC<WorkspaceShellProps> = ({
  searchQuery = '',
  onSearchChange,
  activeNav,
  onSelectFilter,
  onNotificationEvent,
  children,
}) => {
  const { user, isAuthenticated, logout } = useAuth();
  const { startNavigation, isNavigating } = useLoading();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  const [notifs, setNotifs] = useState<WorkspaceNotification[]>([]);
  const [notifLoading, setNotifLoading] = useState(false);
  const [notifError, setNotifError] = useState<string | null>(null);
  const [notifActionId, setNotifActionId] = useState<string | null>(null);
  const [incomingInvites, setIncomingInvites] = useState<Invitation[]>([]);
  const [inviteModalOpen, setInviteModalOpen] = useState(false);

  const displayName = user?.name || user?.username || 'Developer';
  const displayEmail = user?.email || '';

  const resolvedNav: NonNullable<WorkspaceShellProps['activeNav']> = (() => {
    if (activeNav) return activeNav;
    if (location.pathname.startsWith('/workspace/team')) return 'team';
    if (location.pathname.startsWith('/settings')) return 'settings';
    if (location.pathname === '/dashboard') {
      const f = new URLSearchParams(location.search).get('filter');
      if (f === 'mine' || f === 'shared' || f === 'recent') return f;
    }
    return 'dashboard';
  })();

  const fetchNotifications = useCallback(async () => {
    if (!isAuthenticated) return;
    setNotifLoading(true);
    setNotifError(null);
    try {
      const data = await notificationsApi.list();
      setNotifs(data);
    } catch (err: any) {
      setNotifError(err?.response?.data?.detail || 'Could not load notifications.');
    } finally {
      setNotifLoading(false);
    }
  }, [isAuthenticated]);

  const fetchPendingInvitations = useCallback(
    async (autoPrompt = false) => {
      if (!isAuthenticated || !user?.id) return;
      try {
        const list = await teamApi.myInvitations();
        const pending = list.filter((inv) => inv.status === 'pending');
        setIncomingInvites(pending);
        if (autoPrompt && pending.length > 0) {
          const signature = pending
            .map((p) => p.id)
            .sort()
            .join(',');
          const dismissKey = `codesync_invite_modal_dismissed_${user.id}`;
          const dismissedSig = sessionStorage.getItem(dismissKey);
          if (dismissedSig !== signature) {
            setInviteModalOpen(true);
          }
        }
      } catch {
        // ignore transient invitation fetch failure
      }
    },
    [isAuthenticated, user?.id]
  );

  useEffect(() => {
    if (!isAuthenticated) return;
    void fetchNotifications();
    void fetchPendingInvitations(true);
  }, [isAuthenticated, user?.id, fetchNotifications, fetchPendingInvitations]);

  // Real-time authenticated WebSocket notifications & presence heartbeat
  useEffect(() => {
    if (!isAuthenticated) return;
    let active = true;
    let ws: WebSocket | null = null;
    let pingTimer: number | null = null;
    let reconnectTimer: number | null = null;

    const connect = async () => {
      const token = await getAccessToken();
      if (!token || !active) return;
      const wsUrl = `${WS_BASE_URL}/ws/notifications?token=${encodeURIComponent(token)}`;
      ws = new WebSocket(wsUrl);
      ws.onopen = () => {
        pingTimer = window.setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping', ts: Date.now() }));
          } else {
            void authApi.ping().catch(() => null);
          }
        }, 30000);
      };
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === 'notification' && msg.notification) {
            const incoming = msg.notification as WorkspaceNotification;
            setNotifs((prev) => [incoming, ...prev.filter((n) => n.id !== incoming.id)]);
            if (incoming.event_type === 'project_invitation_received' && user?.id) {
              sessionStorage.removeItem(`codesync_invite_modal_dismissed_${user.id}`);
              void fetchPendingInvitations(true);
            }
            onNotificationEvent?.();
          }
        } catch {
          // ignore non-JSON frames
        }
      };
      ws.onclose = () => {
        if (pingTimer) clearInterval(pingTimer);
        if (active) {
          reconnectTimer = window.setTimeout(() => {
            void connect();
          }, 5000);
        }
      };
    };

    void connect();
    return () => {
      active = false;
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, [isAuthenticated, user?.id]);

  const unreadCount = notifs.filter((n) => !n.is_read).length;

  const handleMarkRead = async (n: WorkspaceNotification) => {
    if (n.is_read) return;
    try {
      const updated = await notificationsApi.markRead(n.id);
      setNotifs((prev) => prev.map((x) => (x.id === n.id ? updated : x)));
    } catch {
      // ignore transient error
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await notificationsApi.markAllRead();
      const nowIso = new Date().toISOString();
      setNotifs((prev) => prev.map((n) => ({ ...n, is_read: true, read_at: n.read_at || nowIso })));
    } catch (err: any) {
      setNotifError(err?.response?.data?.detail || 'Failed to mark notifications as read.');
    }
  };

  const handleNotifAcceptInvite = async (n: WorkspaceNotification) => {
    if (!n.invitation_id) return;
    setNotifActionId(n.id);
    setNotifError(null);
    try {
      await teamApi.acceptInvitation(n.invitation_id);
      await notificationsApi.markRead(n.id).catch(() => null);
      setNotifs((prev) =>
        prev.map((x) =>
          x.id === n.id ? { ...x, is_read: true, invitation_status: 'accepted' } : x
        )
      );
      setIncomingInvites((prev) => prev.filter((x) => x.id !== n.invitation_id));
      setNotifOpen(false);
      onNotificationEvent?.();
      if (n.project_id) {
        navigate(`/projects/${n.project_id}/ide`);
      }
    } catch (err: any) {
      setNotifError(err?.response?.data?.detail || 'Could not accept invitation.');
    } finally {
      setNotifActionId(null);
    }
  };

  const handleNotifDeclineInvite = async (n: WorkspaceNotification) => {
    if (!n.invitation_id) return;
    setNotifActionId(n.id);
    setNotifError(null);
    try {
      await teamApi.rejectInvitation(n.invitation_id);
      await notificationsApi.markRead(n.id).catch(() => null);
      setNotifs((prev) =>
        prev.map((x) =>
          x.id === n.id ? { ...x, is_read: true, invitation_status: 'rejected' } : x
        )
      );
      setIncomingInvites((prev) => prev.filter((x) => x.id !== n.invitation_id));
      onNotificationEvent?.();
    } catch (err: any) {
      setNotifError(err?.response?.data?.detail || 'Could not reject invitation.');
    } finally {
      setNotifActionId(null);
    }
  };

  const handleDismissInviteModal = () => {
    if (user?.id && incomingInvites.length > 0) {
      const signature = incomingInvites
        .map((p) => p.id)
        .sort()
        .join(',');
      sessionStorage.setItem(`codesync_invite_modal_dismissed_${user.id}`, signature);
    }
    setInviteModalOpen(false);
  };

  const handleModalAcceptInvite = async (inv: Invitation) => {
    await teamApi.acceptInvitation(inv.id);
    setIncomingInvites((prev) => prev.filter((x) => x.id !== inv.id));
    setNotifs((prev) =>
      prev.map((n) =>
        n.invitation_id === inv.id
          ? { ...n, is_read: true, invitation_status: 'accepted' }
          : n
      )
    );
    setInviteModalOpen(false);
    onNotificationEvent?.();
    if (inv.project_id) {
      navigate(`/projects/${inv.project_id}/ide`);
    }
  };

  const handleModalRejectInvite = async (inv: Invitation) => {
    await teamApi.rejectInvitation(inv.id);
    const remaining = incomingInvites.filter((x) => x.id !== inv.id);
    setIncomingInvites(remaining);
    setNotifs((prev) =>
      prev.map((n) =>
        n.invitation_id === inv.id
          ? { ...n, is_read: true, invitation_status: 'rejected' }
          : n
      )
    );
    if (remaining.length === 0) {
      setInviteModalOpen(false);
    }
    onNotificationEvent?.();
  };

  const handleOpenNotifTarget = async (n: WorkspaceNotification) => {
    await handleMarkRead(n);
    setNotifOpen(false);
    if (n.action_url) {
      navigate(n.action_url);
    }
  };

  const handleNavClick = (
    key: 'dashboard' | 'mine' | 'shared' | 'recent' | 'team' | 'settings'
  ) => {
    setMobileMenuOpen(false);
    if (isNavigating) return;
    if (key === 'team') {
      if (location.pathname !== '/workspace/team') startNavigation();
      navigate('/workspace/team');
      return;
    }
    if (key === 'settings') {
      if (location.pathname !== '/settings') startNavigation();
      navigate('/settings');
      return;
    }
    const targetUrl = key === 'dashboard' ? '/dashboard' : `/dashboard?filter=${key}`;
    const currentUrl = `${location.pathname}${location.search}`;
    if (currentUrl !== targetUrl) {
      startNavigation();
      navigate(targetUrl);
    }
    if (location.pathname === '/dashboard' && onSelectFilter) {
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
    navigate('/', { replace: true });
  };

  const sidebarContent = (isCollapsedRail = false) => (
    <div className={`flex flex-col h-full justify-between py-4 ${isCollapsedRail ? 'px-2' : 'px-3.5'}`}>
      <div>
        <div className={`mb-5 flex items-center ${isCollapsedRail ? 'justify-center' : 'justify-between px-1.5'}`}>
          <Link to="/" title="CodeSync Home" className="no-underline">
            <CodeSyncLogo
              size={32}
              showWordmark={!isCollapsedRail}
              subtitle={isCollapsedRail ? undefined : 'DEVELOPER WORKSPACE'}
            />
          </Link>
          <button
            type="button"
            onClick={() => setSidebarCollapsed((v) => !v)}
            title={isCollapsedRail ? 'Expand Sidebar' : 'Collapse Sidebar'}
            className="hidden lg:inline-flex p-1.5 rounded-[8px] text-[#6F7169] hover:bg-[#EAE3D6] hover:text-[#242821] cursor-pointer"
          >
            {isCollapsedRail ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>
        </div>
        <nav aria-label="Workspace navigation" className="space-y-1">
          {navItems.map((item) => {
            const isActive = resolvedNav === item.key;
            return (
              <button
                key={item.key}
                type="button"
                title={isCollapsedRail ? item.label : undefined}
                aria-current={isActive ? 'page' : undefined}
                disabled={isNavigating && !isActive}
                onClick={() => handleNavClick(item.key)}
                className={`w-full flex items-center ${
                  isCollapsedRail ? 'justify-center px-2 py-2.5' : 'gap-3 px-3 py-2.5'
                } rounded-[10px] text-[13.5px] font-medium terra-pressable cursor-pointer disabled:opacity-70 ${
                  isActive
                    ? 'bg-[#4A7C59] text-white shadow-xs'
                    : 'text-[#4E5149] hover:bg-[#EAE3D6] hover:text-[#242821]'
                }`}
              >
                <span className={`shrink-0 ${isActive ? 'text-white' : 'text-[#6F7169]'}`}>
                  {item.icon}
                </span>
                {!isCollapsedRail && <span className="truncate">{item.label}</span>}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="relative pt-4">
        <div
          title={isCollapsedRail ? `${displayName} (${displayEmail})` : undefined}
          className={`flex items-center ${
            isCollapsedRail ? 'justify-center p-2' : 'justify-between gap-2 p-2.5'
          } rounded-[12px] bg-[#EFEAE0] border border-[#E6DED1] cursor-pointer hover:bg-[#E8E1D4] transition-colors`}
          onClick={() => setUserMenuOpen((v) => !v)}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <Avatar name={displayName} size="sm" status="Online" />
            {!isCollapsedRail && (
              <div className="min-w-0">
                <div className="text-[12.5px] font-semibold text-[#242821] truncate">
                  {displayName}
                </div>
                <div className="text-[11px] text-[#6F7169] truncate">
                  {displayEmail}
                </div>
              </div>
            )}
          </div>
          {!isCollapsedRail && (
            <MoreVertical size={14} className="text-[#6F7169] shrink-0" />
          )}
        </div>

        {userMenuOpen && (
          <div className="absolute bottom-16 left-0 right-0 bg-white rounded-[12px] border border-[#E6DED1] shadow-lg p-1.5 z-30">
            <button
              type="button"
              onClick={() => {
                setUserMenuOpen(false);
                navigate('/settings');
              }}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-[12.5px] text-[#242821] hover:bg-[#F5F1EA] cursor-pointer"
            >
              <Settings size={14} /> Account Settings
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
      <aside
        className={`hidden lg:block shrink-0 bg-[#F5F1EA] border-r border-[#E6DED1] sticky top-0 h-screen transition-[width] duration-200 ${
          sidebarCollapsed ? 'w-[68px]' : 'w-[224px]'
        }`}
      >
        {sidebarContent(sidebarCollapsed)}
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
            {sidebarContent(false)}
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
              onChange={(v) => {
                if (onSearchChange) {
                  onSearchChange(v);
                } else if (v.trim() && location.pathname !== '/dashboard') {
                  navigate('/dashboard');
                }
              }}
              placeholder="Search projects, repos, tags..."
              className="w-full"
            />
          </div>

          <div className="flex items-center gap-3">
            {incomingInvites.length > 0 && (
              <button
                type="button"
                onClick={() => setInviteModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#E8F3EB] border border-[#B9DEC5] text-[#2F5B3D] text-[12px] font-semibold hover:bg-[#DCEEE2] transition-colors cursor-pointer"
              >
                <Mail size={13} />
                <span>Invitations ({incomingInvites.length})</span>
              </button>
            )}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  const next = !notifOpen;
                  setNotifOpen(next);
                  if (next) void fetchNotifications();
                }}
                aria-label="Notifications"
                className="relative p-2 rounded-full hover:bg-[#EFEAE0] text-[#4E5149] transition-colors cursor-pointer"
              >
                <Bell size={18} />
                {unreadCount > 0 && (
                  <span className="absolute -top-0.5 -right-0.5 min-w-[17px] h-[17px] px-1 rounded-full bg-[#C84C45] text-white text-[10px] font-semibold flex items-center justify-center">
                    {unreadCount > 9 ? '9+' : unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-[340px] sm:w-[370px] bg-white rounded-[14px] border border-[#E6DED1] shadow-xl p-3.5 z-40">
                  <div className="flex items-center justify-between pb-2.5 mb-2.5 border-b border-[#EDE6DA]">
                    <div className="flex items-center gap-2">
                      <span className="text-[13px] font-semibold text-[#242821]">
                        Notifications
                      </span>
                      <StatusBadge tone={unreadCount > 0 ? 'amber' : 'neutral'}>
                        {unreadCount} unread
                      </StatusBadge>
                    </div>
                    <div className="flex items-center gap-2">
                      {unreadCount > 0 && (
                        <button
                          type="button"
                          onClick={handleMarkAllRead}
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
                        >
                          <CheckCheck size={12} /> Mark all read
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void fetchNotifications()}
                        className="p-1 rounded hover:bg-[#FAF6F0] text-[#6F7169] cursor-pointer"
                        title="Refresh notifications"
                      >
                        <RefreshCw size={12} />
                      </button>
                    </div>
                  </div>

                  {notifError && (
                    <ErrorState
                      message={notifError}
                      onRetry={() => void fetchNotifications()}
                      className="mb-2 !p-2.5 !text-[11.5px]"
                    />
                  )}

                  {notifLoading && notifs.length === 0 ? (
                    <div className="py-6 text-center">
                      <InlineLoader text="Loading notifications..." />
                    </div>
                  ) : notifs.length === 0 ? (
                    <div className="py-6 text-center text-[12px] text-[#6F7169]">
                      No notifications yet. Invitations and collaboration updates appear here.
                    </div>
                  ) : (
                    <div className="space-y-2 max-h-80 overflow-y-auto pr-0.5">
                      {notifs.map((n) => {
                        const isPendingInvite =
                          n.event_type === 'project_invitation_received' &&
                          n.invitation_id &&
                          n.invitation_status === 'pending';
                        return (
                          <div
                            key={n.id}
                            className={`p-2.5 rounded-[10px] border text-[12px] transition-colors ${
                              n.is_read
                                ? 'bg-[#FAF6F0]/60 border-[#EDE6DA]'
                                : 'bg-[#E8F3EB]/55 border-[#CBEAD2]'
                            }`}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="font-semibold text-[#242821] flex items-center gap-1.5">
                                {!n.is_read && (
                                  <span className="w-2 h-2 rounded-full bg-[#4A7C59] shrink-0" />
                                )}
                                <span>{n.title}</span>
                              </div>
                              <span className="text-[10.5px] text-[#8E9087] whitespace-nowrap">
                                {formatNotifTime(n.created_at)}
                              </span>
                            </div>
                            <p className="text-[11.5px] text-[#4E5149] mt-1 leading-snug">
                              {n.description}
                            </p>
                            {n.project_name && (
                              <div className="text-[10.5px] text-[#6F7169] mt-1 font-mono-code">
                                Project: {n.project_name}
                              </div>
                            )}

                            <div className="mt-2 flex items-center justify-between gap-2 flex-wrap">
                              {isPendingInvite ? (
                                <div className="flex items-center gap-1.5">
                                  <button
                                    type="button"
                                    disabled={notifActionId === n.id}
                                    onClick={() => void handleNotifAcceptInvite(n)}
                                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-[7px] bg-[#4A7C59] text-white text-[11px] font-medium hover:bg-[#3B6648] cursor-pointer"
                                  >
                                    <Check size={11} /> Accept
                                  </button>
                                  <button
                                    type="button"
                                    disabled={notifActionId === n.id}
                                    onClick={() => void handleNotifDeclineInvite(n)}
                                    className="inline-flex items-center gap-1 px-2 py-1 rounded-[7px] bg-white border border-[#E6DED1] text-[#9E3530] text-[11px] font-medium hover:bg-[#FDECEB] cursor-pointer"
                                  >
                                    Reject
                                  </button>
                                </div>
                              ) : (
                                <span />
                              )}

                              <div className="flex items-center gap-2.5 ml-auto">
                                {n.action_url && (
                                  <button
                                    type="button"
                                    onClick={() => void handleOpenNotifTarget(n)}
                                    className="text-[11px] font-medium text-[#4A7C59] hover:underline cursor-pointer"
                                  >
                                    {n.event_type === 'project_invitation_received'
                                      ? 'View Invitation'
                                      : 'Open'}
                                  </button>
                                )}
                                {!n.is_read && (
                                  <button
                                    type="button"
                                    onClick={() => void handleMarkRead(n)}
                                    className="text-[11px] text-[#6F7169] hover:text-[#242821] cursor-pointer"
                                  >
                                    Mark read
                                  </button>
                                )}
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => navigate('/settings')}
              className="cursor-pointer rounded-full"
              title={`${displayName} (${displayEmail})`}
            >
              <Avatar name={displayName} size="sm" status="Online" />
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-7 max-w-[1360px] w-full mx-auto">
          {children}
        </main>
      </div>

      <InvitationNotificationModal
        open={inviteModalOpen}
        invitations={incomingInvites}
        onClose={handleDismissInviteModal}
        onAccept={handleModalAcceptInvite}
        onReject={handleModalRejectInvite}
      />
    </div>
  );
};
