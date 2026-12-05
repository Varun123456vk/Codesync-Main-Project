import React, { useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { PageTransitionProvider, usePageTransition } from './context/PageTransitionContext';
import { RouteTransitionHandler } from './components/common/RouteTransitionHandler';
import { GlobalPageLoader } from './components/common/GlobalPageLoader';
import { LoginPage } from './pages/LoginPage';
import { LandingPage } from './pages/LandingPage';
import { RegisterPage } from './pages/RegisterPage';
import { AuthCallbackPage } from './pages/AuthCallbackPage';
import { ResetPasswordPage } from './pages/ResetPasswordPage';
import { DashboardPage } from './pages/DashboardPage';
import { TeamWorkspacePage } from './pages/TeamWorkspacePage';
import { IdePage } from './pages/IdePage';
import { DebugWorkspacePage } from './pages/DebugWorkspacePage';
import { ChangesPage } from './pages/ChangesPage';
import { InvitationAcceptPage } from './pages/InvitationAcceptPage';
import { SettingsPage } from './pages/SettingsPage';
import { CODESYNC_LOADING_MESSAGES } from './components/common/CodeSyncLoader';
import { getRedirectFromSearch, sanitizeRedirectPath } from './utils/authRedirect';

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { isAuthenticated, loading, passwordRecoveryMode } = useAuth();
  const { setOverlaySuppressed } = usePageTransition();
  const location = useLocation();

  useEffect(() => {
    setOverlaySuppressed(loading);
    return () => setOverlaySuppressed(false);
  }, [loading, setOverlaySuppressed]);

  if (loading) {
    return (
      <GlobalPageLoader
        visible
        message={CODESYNC_LOADING_MESSAGES.auth}
        subtitle="Synchronizing your development environment"
      />
    );
  }
  if (passwordRecoveryMode) {
    return <Navigate to="/reset-password" replace />;
  }
  if (!isAuthenticated) {
    const rawTarget = `${location.pathname}${location.search}${location.hash}`;
    const safeTarget = sanitizeRedirectPath(rawTarget);
    const loginDest =
      safeTarget && safeTarget !== '/login' && safeTarget !== '/register'
        ? `/login?redirect=${encodeURIComponent(safeTarget)}`
        : '/login';
    return <Navigate to={loginDest} replace />;
  }
  return <>{children}</>;
};

const PublicOnlyRoute: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { isAuthenticated, loading } = useAuth();
  const { setOverlaySuppressed } = usePageTransition();

  useEffect(() => {
    setOverlaySuppressed(loading);
    return () => setOverlaySuppressed(false);
  }, [loading, setOverlaySuppressed]);

  if (loading) {
    return (
      <GlobalPageLoader
        visible
        message={CODESYNC_LOADING_MESSAGES.auth}
        subtitle="Synchronizing your development environment"
      />
    );
  }
  if (isAuthenticated) {
    const safeTarget = getRedirectFromSearch(window.location.search);
    return <Navigate to={safeTarget} replace />;
  }
  return <>{children}</>;
};

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <PageTransitionProvider>
          <RouteTransitionHandler />
          <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route
            path="/login"
            element={
              <PublicOnlyRoute>
                <LoginPage />
              </PublicOnlyRoute>
            }
          />
          <Route
            path="/register"
            element={
              <PublicOnlyRoute>
                <RegisterPage />
              </PublicOnlyRoute>
            }
          />
          <Route
            path="/forgot-password"
            element={
              <PublicOnlyRoute>
                <LoginPage openForgotByDefault />
              </PublicOnlyRoute>
            }
          />
          <Route path="/auth/callback" element={<AuthCallbackPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/invitations/accept" element={<InvitationAcceptPage />} />
          <Route path="/invitations/:invitationId" element={<InvitationAcceptPage />} />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/new"
            element={
              <ProtectedRoute>
                <DashboardPage openCreateByDefault />
              </ProtectedRoute>
            }
          />
          <Route
            path="/workspace/team"
            element={
              <ProtectedRoute>
                <TeamWorkspacePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/settings"
            element={
              <ProtectedRoute>
                <SettingsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/:projectId/ide"
            element={
              <ProtectedRoute>
                <IdePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/:projectId/debug"
            element={
              <ProtectedRoute>
                <DebugWorkspacePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/projects/:projectId/changes"
            element={
              <ProtectedRoute>
                <ChangesPage />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
        </PageTransitionProvider>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
