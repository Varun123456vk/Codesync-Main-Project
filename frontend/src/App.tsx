import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LoginPage } from './pages/LoginPage';
import { RegisterPage } from './pages/RegisterPage';
import { DashboardPage } from './pages/DashboardPage';
import { TeamWorkspacePage } from './pages/TeamWorkspacePage';
import { IdePage } from './pages/IdePage';
import { DebugWorkspacePage } from './pages/DebugWorkspacePage';
import { ChangesPage } from './pages/ChangesPage';

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#FAF6F0] text-[#6F7169] text-[14px]">
        Loading CodeSync workspace...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

const PublicOnlyRoute: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#FAF6F0] text-[#6F7169] text-[14px]">
        Loading CodeSync...
      </div>
    );
  }
  if (user) {
    return <Navigate to="/dashboard" replace />;
  }
  return <>{children}</>;
};

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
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
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
