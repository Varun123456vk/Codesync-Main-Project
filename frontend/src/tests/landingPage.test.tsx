import React from 'react';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { LandingPage } from '../pages/LandingPage';
import { LoginPage } from '../pages/LoginPage';
import { RegisterPage } from '../pages/RegisterPage';
import { AuthContext } from '../context/AuthContext';
import { LoadingProvider } from '../context/LoadingContext';

type AuthVal = NonNullable<React.ComponentProps<typeof AuthContext.Provider>['value']>;

const mockAuth = (isAuthenticated: boolean): AuthVal => ({
  user: isAuthenticated
    ? {
        id: 'u1',
        supabase_user_id: 'sb1',
        name: 'Developer One',
        username: 'dev1',
        email: 'dev1@example.com',
        status: 'Online',
        created_at: new Date().toISOString(),
      }
    : null,
  session: null,
  supabaseUser: null,
  accessToken: null,
  githubProviderToken: null,
  clearGitHubProviderToken: vi.fn(),
  loading: false,
  isAuthenticated,
  authError: null,
  passwordRecoveryMode: false,
  clearPasswordRecovery: vi.fn(),
  signIn: vi.fn(),
  signUp: vi.fn(),
  signInWithGoogle: vi.fn(),
  signInWithGitHub: vi.fn(),
  logout: vi.fn(),
  refreshUser: vi.fn(),
});

describe('LandingPage', () => {
  afterEach(() => {
    cleanup();
  });

  it('renders Terra navbar, hero IDE visual, and auth links for visitors', async () => {
    render(
      <AuthContext.Provider value={mockAuth(false)}>
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>
      </AuthContext.Provider>
    );

    expect(screen.getByText(/Your Entire Development Team\./i)).toBeInTheDocument();
    expect(screen.getAllByText(/One Intelligent IDE\./i).length).toBeGreaterThan(0);

    const signInLinks = screen.getAllByRole('link', { name: /Sign In/i });
    expect(signInLinks[0]).toHaveAttribute('href', '/login');

    const registerLinks = screen.getAllByRole('link', { name: /^Register$/i });
    expect(registerLinks[0]).toHaveAttribute('href', '/register');

    const startBuilding = screen.getByRole('link', { name: /Start Building$/i });
    expect(startBuilding).toHaveAttribute('href', '/login?redirect=%2Fdashboard');

    // Interactive Cloud/Local hero toggle
    fireEvent.click(screen.getByRole('button', { name: /^Local$/i }));
    expect(screen.getByText(/CodeSync Local Agent Terminal/i)).toBeInTheDocument();

    // Interactive Concurrent Debugging snapshot toggle (lazy-loaded 3D scene)
    const restartBtn = await screen.findByRole(
      'button',
      { name: /Restart With Latest Source/i },
      { timeout: 6000 }
    );
    fireEvent.click(restartBtn);
    expect(screen.getByText(/Debug Revision 25 \(Synced\)/i)).toBeInTheDocument();
  }, 15000);

  it('keeps Sign In and Register visible on the landing page even if a session exists', () => {
    render(
      <AuthContext.Provider value={mockAuth(true)}>
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>
      </AuthContext.Provider>
    );

    expect(screen.queryByRole('link', { name: /Open Dashboard/i })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Start Building$/i })).toHaveAttribute(
      'href',
      '/dashboard'
    );
    expect(screen.getAllByRole('link', { name: /Sign In/i })[0]).toHaveAttribute('href', '/login');
    expect(screen.getAllByRole('link', { name: /^Register$/i })[0]).toHaveAttribute(
      'href',
      '/register'
    );
  });

  it('provides Back to Home and CodeSync logo links to / on LoginPage and RegisterPage', () => {
    render(
      <AuthContext.Provider value={mockAuth(false)}>
        <MemoryRouter initialEntries={['/login']}>
          <LoadingProvider>
            <LoginPage />
          </LoadingProvider>
        </MemoryRouter>
      </AuthContext.Provider>
    );

    const loginBackHome = screen.getByRole('link', { name: /Back to Home/i });
    expect(loginBackHome).toHaveAttribute('href', '/');
    const loginLogoLinks = screen.getAllByRole('link', { name: /CodeSync Home/i });
    expect(loginLogoLinks[0]).toHaveAttribute('href', '/');

    cleanup();

    render(
      <AuthContext.Provider value={mockAuth(false)}>
        <MemoryRouter initialEntries={['/register']}>
          <LoadingProvider>
            <RegisterPage />
          </LoadingProvider>
        </MemoryRouter>
      </AuthContext.Provider>
    );

    const regBackHome = screen.getAllByRole('link', { name: /Back to Home/i });
    expect(regBackHome[regBackHome.length - 1]).toHaveAttribute('href', '/');
  });
});
