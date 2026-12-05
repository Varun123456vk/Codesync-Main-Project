import React, { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { GlobalPageLoader } from '../components/common/GlobalPageLoader';
import {
  RouteTransitionHandler,
  resolveRouteLoadingCopy,
} from '../components/common/RouteTransitionHandler';
import {
  PageTransitionProvider,
  usePageTransition,
} from '../context/PageTransitionContext';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const NavControls: React.FC = () => {
  const navigate = useNavigate();
  const { finishNavigation, isNavigating } = usePageTransition();
  return (
    <div>
      <span data-testid="transition-state">{isNavigating ? 'navigating' : 'idle'}</span>
      <button type="button" onClick={() => navigate('/dashboard')}>
        Go Dashboard
      </button>
      <button type="button" onClick={() => navigate('/projects/p1/ide')}>
        Go IDE
      </button>
      <button type="button" onClick={() => navigate('/settings')}>
        Go Settings
      </button>
      <button type="button" onClick={() => navigate('/workspace/team')}>
        Go Team
      </button>
      <button type="button" onClick={() => navigate('/login')}>
        Go Login
      </button>
      <button type="button" onClick={() => navigate('/#features')}>
        Go Hash
      </button>
      <button type="button" onClick={() => navigate(-1)}>
        Go Back
      </button>
      <button type="button" onClick={() => finishNavigation()}>
        Mark Ready
      </button>
    </div>
  );
};

const PersistentIdeHarness: React.FC = () => {
  const [tab, setTab] = useState<'editor' | 'terminal'>('editor');
  const navigate = useNavigate();
  return (
    <div>
      <span data-testid="ide-tab">{tab}</span>
      <button type="button" onClick={() => setTab('terminal')}>
        Switch Tab
      </button>
      <button type="button" onClick={() => navigate('/projects/p1/ide?panel=debug')}>
        Update Query Same IDE
      </button>
    </div>
  );
};

describe('GlobalPageLoader & RouteTransitionHandler', () => {
  it('resolves contextual loading messages for all core CodeSync routes', () => {
    expect(resolveRouteLoadingCopy('/').message).toBe('Loading CodeSync...');
    expect(resolveRouteLoadingCopy('/dashboard').message).toBe('Preparing your dashboard...');
    expect(resolveRouteLoadingCopy('/projects/new').message).toBe('Preparing your dashboard...');
    expect(resolveRouteLoadingCopy('/projects/abc/ide').message).toBe('Opening your workspace...');
    expect(resolveRouteLoadingCopy('/projects/abc/debug').message).toBe('Opening your workspace...');
    expect(resolveRouteLoadingCopy('/workspace/team').message).toBe('Connecting to your team...');
    expect(resolveRouteLoadingCopy('/invitations/tok').message).toBe('Connecting to your team...');
    expect(resolveRouteLoadingCopy('/login').message).toBe('Verifying your session...');
    expect(resolveRouteLoadingCopy('/register').message).toBe('Verifying your session...');
    expect(resolveRouteLoadingCopy('/settings').message).toBe('Loading your settings...');
  });

  it('renders GlobalPageLoader with CodeSync logo, accessibility attrs, light/dark themes, and exit fade', () => {
    const { rerender } = render(
      <GlobalPageLoader
        visible
        message="Preparing your workspace..."
        subtitle="Synchronizing your development environment"
        dark={false}
      />
    );

    const loader = screen.getByTestId('global-page-loader');
    expect(loader.getAttribute('role')).toBe('status');
    expect(loader.getAttribute('aria-live')).toBe('polite');
    expect(loader.getAttribute('aria-busy')).toBe('true');
    expect(loader.className).toContain('bg-[#FAF6F0]/94');
    expect(screen.getByAltText('CodeSync logo').getAttribute('src')).toBe('/logo-mark.png');
    expect(screen.getByText('Preparing your workspace...')).toBeTruthy();
    expect(screen.getByText('Synchronizing your development environment')).toBeTruthy();

    rerender(<GlobalPageLoader visible exiting dark={true} />);
    const darkExiting = screen.getByTestId('global-page-loader');
    expect(darkExiting.getAttribute('data-exiting')).toBe('true');
    expect(darkExiting.className).toContain('bg-[#111714]/94');
    expect(darkExiting.className).toContain('opacity-0');
  });

  it('shows contextual loader on async route transitions and fades out cleanly when ready', () => {
    vi.useFakeTimers();

    render(
      <MemoryRouter initialEntries={['/']}>
        <PageTransitionProvider>
          <RouteTransitionHandler />
          <NavControls />
          <Routes>
            <Route path="/" element={<div>Landing</div>} />
            <Route path="/dashboard" element={<div>Dashboard</div>} />
            <Route path="/projects/:projectId/ide" element={<PersistentIdeHarness />} />
            <Route path="/settings" element={<div>Settings</div>} />
            <Route path="/workspace/team" element={<div>Team</div>} />
            <Route path="/login" element={<div>Login</div>} />
          </Routes>
        </PageTransitionProvider>
      </MemoryRouter>
    );

    expect(screen.queryByTestId('global-page-loader')).toBeNull();

    // Navigate to /dashboard (async route) -> appears after 85ms instant-guard debounce
    fireEvent.click(screen.getByText('Go Dashboard'));
    expect(screen.getByTestId('transition-state').textContent).toBe('navigating');
    expect(screen.queryByTestId('global-page-loader')).toBeNull();

    act(() => {
      vi.advanceTimersByTime(100);
    });
    expect(screen.getByTestId('global-page-loader')).toBeTruthy();
    expect(screen.getByText('Preparing your dashboard...')).toBeTruthy();

    // Mark destination ready -> enters exit fade then unmounts
    fireEvent.click(screen.getByText('Mark Ready'));
    expect(screen.getByTestId('transition-state').textContent).toBe('idle');
    expect(screen.getByTestId('global-page-loader').getAttribute('data-exiting')).toBe('true');

    act(() => {
      vi.advanceTimersByTime(260);
    });
    expect(screen.queryByTestId('global-page-loader')).toBeNull();

    // Browser back navigation triggers loader for previous route
    fireEvent.click(screen.getByText('Go IDE'));
    act(() => {
      vi.advanceTimersByTime(100);
    });
    expect(screen.getByText('Opening your workspace...')).toBeTruthy();
    fireEvent.click(screen.getByText('Mark Ready'));
    act(() => {
      vi.advanceTimersByTime(260);
    });

    // Switching internal IDE tabs or updating query on same IDE project does not trigger loader or reset state
    fireEvent.click(screen.getByText('Switch Tab'));
    expect(screen.getByTestId('ide-tab').textContent).toBe('terminal');
    fireEvent.click(screen.getByText('Update Query Same IDE'));
    act(() => {
      vi.advanceTimersByTime(120);
    });
    expect(screen.queryByTestId('global-page-loader')).toBeNull();
    expect(screen.getByTestId('ide-tab').textContent).toBe('terminal');
  });

  it('ignores hash-only anchor jumps and never hangs past failsafe timeout', () => {
    vi.useFakeTimers();

    render(
      <MemoryRouter initialEntries={['/']}>
        <PageTransitionProvider>
          <RouteTransitionHandler />
          <NavControls />
          <Routes>
            <Route path="/" element={<div>Landing</div>} />
            <Route path="/settings" element={<div>Settings</div>} />
          </Routes>
        </PageTransitionProvider>
      </MemoryRouter>
    );

    // Hash-only change on / should not trigger transition
    fireEvent.click(screen.getByText('Go Hash'));
    act(() => {
      vi.advanceTimersByTime(150);
    });
    expect(screen.queryByTestId('global-page-loader')).toBeNull();

    // Slow/hung route clears automatically via 8000ms failsafe
    fireEvent.click(screen.getByText('Go Settings'));
    act(() => {
      vi.advanceTimersByTime(120);
    });
    expect(screen.getByText('Loading your settings...')).toBeTruthy();

    act(() => {
      vi.advanceTimersByTime(8300);
    });
    expect(screen.getByTestId('transition-state').textContent).toBe('idle');
    expect(screen.queryByTestId('global-page-loader')).toBeNull();
  });
});
