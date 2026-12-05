import React from 'react';
import '@testing-library/jest-dom/vitest';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { LandingPage } from '../pages/LandingPage';
import { AuthContext } from '../context/AuthContext';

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
  it('renders Terra navbar, hero IDE visual, and auth links for visitors', () => {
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

    const getStartedLinks = screen.getAllByRole('link', { name: /Get Started/i });
    expect(getStartedLinks[0]).toHaveAttribute('href', '/register');

    const startBuilding = screen.getByRole('link', { name: /Start Building$/i });
    expect(startBuilding).toHaveAttribute('href', '/register');

    // Interactive Cloud/Local hero toggle
    fireEvent.click(screen.getByRole('button', { name: /^Local$/i }));
    expect(screen.getByText(/CodeSync Local Agent Terminal/i)).toBeInTheDocument();

    // Interactive Concurrent Debugging snapshot toggle
    fireEvent.click(screen.getByRole('button', { name: /Restart With Latest Source/i }));
    expect(screen.getByText(/Debug Revision 25 \(Synced\)/i)).toBeInTheDocument();
  });

  it('shows Open Dashboard for authenticated users without breaking auth', () => {
    render(
      <AuthContext.Provider value={mockAuth(true)}>
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>
      </AuthContext.Provider>
    );

    const dashLink = screen.getByRole('link', { name: /Open Dashboard/i });
    expect(dashLink).toHaveAttribute('href', '/dashboard');
  });
});
