import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { LoadingProvider, useLoading } from '../context/LoadingContext';
import {
  CODESYNC_LOADING_MESSAGES,
  CodeSyncLoader,
} from '../components/common/CodeSyncLoader';
import { CodeSyncInlineLoader } from '../components/common/CodeSyncInlineLoader';
import {
  ButtonLoader,
  EditorLoading,
  EmptyState,
  ErrorState,
  GitHubLoading,
  PageLoading,
  PageProgressBar,
  SkeletonCard,
  SkeletonProjectExplorer,
  SkeletonTable,
} from '../components/common/LoadingStates';
import { PrimaryButton, SecondaryButton } from '../components/common/TerraUI';
import { ProjectExplorer } from '../components/ide/ProjectExplorer';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const NavigationHarness: React.FC = () => {
  const {
    isNavigating,
    startNavigation,
    finishNavigation,
    showBrandedLoader,
    hideBrandedLoader,
  } = useLoading();
  return (
    <div>
      <span data-testid="nav-state">{isNavigating ? 'navigating' : 'idle'}</span>
      <button type="button" onClick={startNavigation}>
        Start Nav
      </button>
      <button type="button" onClick={finishNavigation}>
        Finish Nav
      </button>
      <button
        type="button"
        onClick={() => showBrandedLoader(CODESYNC_LOADING_MESSAGES.project)}
      >
        Show Branded
      </button>
      <button type="button" onClick={hideBrandedLoader}>
        Hide Branded
      </button>
    </div>
  );
};

describe('Global Loading States & Reusable Loading Components', () => {
  it('avoids flickering on instant navigation and auto-completes via failsafe timeout', () => {
    vi.useFakeTimers();

    render(
      <MemoryRouter>
        <LoadingProvider>
          <NavigationHarness />
        </LoadingProvider>
      </MemoryRouter>
    );

    expect(screen.queryByRole('progressbar')).toBeNull();
    expect(screen.getByTestId('nav-state').textContent).toBe('idle');

    // Start then finish before 120ms debounce -> progressbar stays hidden (no flicker)
    fireEvent.click(screen.getByText('Start Nav'));
    expect(screen.getByTestId('nav-state').textContent).toBe('navigating');
    act(() => {
      vi.advanceTimersByTime(60);
    });
    expect(screen.queryByRole('progressbar')).toBeNull();
    fireEvent.click(screen.getByText('Finish Nav'));
    expect(screen.getByTestId('nav-state').textContent).toBe('idle');
    expect(screen.queryByRole('progressbar')).toBeNull();

    // Start and hold past 120ms -> progressbar appears, then clears via 8000ms failsafe
    fireEvent.click(screen.getByText('Start Nav'));
    act(() => {
      vi.advanceTimersByTime(140);
    });
    const bar = screen.getByRole('progressbar');
    expect(bar).toBeTruthy();

    act(() => {
      vi.advanceTimersByTime(8250);
    });
    expect(screen.getByTestId('nav-state').textContent).toBe('idle');
    expect(screen.queryByRole('progressbar')).toBeNull();
  });

  it('disables buttons and prevents duplicate submissions when loading', () => {
    const onPrimary = vi.fn();
    const onSecondary = vi.fn();

    const { rerender } = render(
      <div>
        <PrimaryButton loading={false} loadingText="Signing in..." onClick={onPrimary}>
          Sign In
        </PrimaryButton>
        <SecondaryButton loading={false} loadingText="Saving..." onClick={onSecondary}>
          Save
        </SecondaryButton>
      </div>
    );

    const signInBtn = screen.getByRole('button', { name: 'Sign In' }) as HTMLButtonElement;
    expect(signInBtn.disabled).toBe(false);
    fireEvent.click(signInBtn);
    expect(onPrimary).toHaveBeenCalledTimes(1);

    rerender(
      <div>
        <PrimaryButton loading={true} loadingText="Signing in..." onClick={onPrimary}>
          Sign In
        </PrimaryButton>
        <SecondaryButton loading={true} loadingText="Saving..." onClick={onSecondary}>
          Save
        </SecondaryButton>
      </div>
    );

    const loadingPrimary = screen.getByRole('button', { name: /Signing in/i }) as HTMLButtonElement;
    const loadingSecondary = screen.getByRole('button', { name: /Saving/i }) as HTMLButtonElement;
    expect(loadingPrimary.disabled).toBe(true);
    expect(loadingPrimary.getAttribute('aria-busy')).toBe('true');
    expect(loadingSecondary.disabled).toBe(true);
    expect(loadingSecondary.getAttribute('aria-busy')).toBe('true');

    fireEvent.click(loadingPrimary);
    fireEvent.click(loadingSecondary);
    expect(onPrimary).toHaveBeenCalledTimes(1);
    expect(onSecondary).toHaveBeenCalledTimes(0);
  });

  it('renders ButtonLoader, PageLoading, EditorLoading, GitHubLoading, and Skeletons with ARIA attributes', () => {
    render(
      <div>
        <PageProgressBar active={true} progress={45} />
        <PageLoading message="Restoring workspace..." fullScreen={false} />
        <EditorLoading message="Opening app.py..." dark />
        <GitHubLoading />
        <SkeletonCard lines={3} />
        <SkeletonTable rows={2} columns={4} />
        <SkeletonProjectExplorer />
        <ButtonLoader loading={true} loadingText="Creating project...">
          Create Project
        </ButtonLoader>
      </div>
    );

    const progress = screen.getByRole('progressbar');
    expect(progress.getAttribute('aria-valuenow')).toBe('45');
    expect(screen.getByText('Restoring workspace...')).toBeTruthy();
    expect(screen.getByText('Opening app.py...')).toBeTruthy();
    expect(screen.getByText('Fetching your repositories...')).toBeTruthy();
    expect(screen.getByText('Loading files...')).toBeTruthy();
    expect(screen.getByText('Creating project...')).toBeTruthy();

    const busyRegions = document.querySelectorAll('[aria-busy="true"]');
    expect(busyRegions.length).toBeGreaterThanOrEqual(5);
  });

  it('renders ErrorState with accessible alert + Retry action and EmptyState', () => {
    const onRetry = vi.fn();
    render(
      <div>
        <ErrorState
          title="Load Error"
          message="Unable to load file."
          onRetry={onRetry}
        />
        <EmptyState
          title="No projects yet"
          description="Create your first collaborative workspace."
        />
      </div>
    );

    const alert = screen.getByRole('alert');
    expect(alert.textContent).toContain('Unable to load file.');
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
    expect(screen.getByText('No projects yet')).toBeTruthy();
  });

  it('renders ProjectExplorer skeleton tree while loading files', () => {
    render(
      <ProjectExplorer
        projectName="Demo Workspace"
        files={[]}
        activeFileId={null}
        onSelectFile={vi.fn()}
        loading={true}
      />
    );

    expect(screen.getByText('Loading files...')).toBeTruthy();
  });

  it('renders branded CodeSyncLoader and CodeSyncInlineLoader with official logo, wordmark, and dynamic messages', () => {
    const { rerender } = render(
      <div>
        <CodeSyncLoader
          fullscreen={true}
          size="lg"
          message={CODESYNC_LOADING_MESSAGES.startup}
        />
        <CodeSyncInlineLoader
          size="sm"
          message={CODESYNC_LOADING_MESSAGES.import}
        />
      </div>
    );

    const loaderRoot = screen.getByTestId('codesync-loader');
    expect(loaderRoot.className).toContain('min-h-screen');
    expect(loaderRoot.getAttribute('aria-busy')).toBe('true');

    const logos = screen.getAllByAltText('CodeSync logo') as HTMLImageElement[];
    expect(logos.length).toBe(2);
    expect(logos[0].getAttribute('src')).toBe('/logo-mark.png');
    expect(logos[1].getAttribute('src')).toBe('/logo-mark.png');

    expect(loaderRoot.textContent).toContain('CodeSync');
    expect(screen.getByText('Initializing CodeSync...')).toBeTruthy();
    expect(screen.getByText('Importing repository...')).toBeTruthy();

    rerender(
      <div>
        <CodeSyncLoader
          fullscreen={false}
          dark={true}
          size={60}
          message={CODESYNC_LOADING_MESSAGES.debug}
        />
        <CodeSyncInlineLoader
          size="md"
          message={CODESYNC_LOADING_MESSAGES.collaboration}
        />
      </div>
    );

    expect(screen.getByTestId('codesync-loader').className).toContain('bg-[#111714]');
    expect(screen.getByText('Initializing debugging session...')).toBeTruthy();
    expect(screen.getByText('Synchronizing shared documents...')).toBeTruthy();
  });

  it('shows and auto-clears branded overlay loader from LoadingProvider without getting stuck', () => {
    vi.useFakeTimers();

    render(
      <MemoryRouter>
        <LoadingProvider>
          <NavigationHarness />
        </LoadingProvider>
      </MemoryRouter>
    );

    expect(screen.queryByTestId('codesync-loader')).toBeNull();
    fireEvent.click(screen.getByText('Show Branded'));
    expect(screen.getByTestId('codesync-loader')).toBeTruthy();
    expect(screen.getByText('Preparing your project...')).toBeTruthy();

    fireEvent.click(screen.getByText('Hide Branded'));
    expect(screen.queryByTestId('codesync-loader')).toBeNull();

    // Failsafe clears overlay even if hideBrandedLoader is never called
    fireEvent.click(screen.getByText('Show Branded'));
    expect(screen.getByTestId('codesync-loader')).toBeTruthy();
    act(() => {
      vi.advanceTimersByTime(8100);
    });
    expect(screen.queryByTestId('codesync-loader')).toBeNull();
  });
});
