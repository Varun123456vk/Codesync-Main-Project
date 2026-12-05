import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LoadingProvider } from './context/LoadingContext';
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
import {
  CODESYNC_LOADING_MESSAGES,
  CodeSyncLoader,
} from './components/common/CodeSyncLoader';
import { getRedirectFromSearch } from './utils/authRedirect';

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { isAuthenticated, loading, passwordRecoveryMode } = useAuth();
  if (loading) {
    return (
      <CodeSyncLoader
        fullscreen
        message={CODESYNC_LOADING_MESSAGES.auth}
      />
    );
  }
  if (passwordRecoveryMode) {
    return <Navigate to="/reset-password" replace />;
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

const PublicOnlyRoute: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { isAuthenticated, loading } = useAuth();
  if (loading) {
    return (
      <CodeSyncLoader
        fullscreen
        message={CODESYNC_LOADING_MESSAGES.startup}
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
        <LoadingProvider>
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
        </LoadingProvider>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
