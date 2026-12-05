import React, { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { usePageTransition } from '../../context/PageTransitionContext';

export interface RouteLoadingCopy {
  message: string;
  subtitle: string;
  asyncManaged: boolean;
}

const DEFAULT_SUBTITLE = 'Synchronizing your development environment';

/**
 * Resolve contextual loading copy and readiness behavior for a destination route.
 */
export function resolveRouteLoadingCopy(pathname: string): RouteLoadingCopy {
  if (pathname === '/dashboard' || pathname === '/projects/new') {
    return {
      message: 'Preparing your dashboard...',
      subtitle: DEFAULT_SUBTITLE,
      asyncManaged: true,
    };
  }

  if (/^\/projects\/[^/]+\/(ide|debug|changes)/.test(pathname)) {
    return {
      message: 'Opening your workspace...',
      subtitle: DEFAULT_SUBTITLE,
      asyncManaged: true,
    };
  }

  if (pathname.startsWith('/workspace/team') || pathname.startsWith('/invitations')) {
    return {
      message: 'Connecting to your team...',
      subtitle: DEFAULT_SUBTITLE,
      asyncManaged: true,
    };
  }

  if (
    pathname === '/login' ||
    pathname === '/register' ||
    pathname === '/forgot-password' ||
    pathname === '/auth/callback' ||
    pathname === '/reset-password'
  ) {
    return {
      message: 'Verifying your session...',
      subtitle: DEFAULT_SUBTITLE,
      asyncManaged: false,
    };
  }

  if (pathname === '/settings') {
    return {
      message: 'Loading your settings...',
      subtitle: DEFAULT_SUBTITLE,
      asyncManaged: true,
    };
  }

  return {
    message: 'Loading CodeSync...',
    subtitle: DEFAULT_SUBTITLE,
    asyncManaged: false,
  };
}

function extractProjectId(pathname: string): string | null {
  const m = pathname.match(/^\/projects\/([^/]+)\/(ide|debug|changes)/);
  return m ? m[1] : null;
}

/**
 * Centralized React Router transition listener.
 * Detects route changes (including links, programmatic navigate(), redirects, and
 * browser back/forward navigation) while ignoring hash-only or modal/tab state updates.
 */
export const RouteTransitionHandler: React.FC = () => {
  const location = useLocation();
  const { startNavigation, markRouteReady } = usePageTransition();

  // Track pathname + search (ignore hash-only jumps on the same page)
  const routeKey = `${location.pathname}${location.search}`;
  const prevRouteKeyRef = useRef<string>(routeKey);
  const prevPathnameRef = useRef<string>(location.pathname);

  useEffect(() => {
    if (prevRouteKeyRef.current === routeKey) {
      return;
    }

    const prevPathname = prevPathnameRef.current;
    prevRouteKeyRef.current = routeKey;
    prevPathnameRef.current = location.pathname;

    // Preserve active IDE workspace if only search params changed on the same project IDE route
    const prevProjectId = extractProjectId(prevPathname);
    const nextProjectId = extractProjectId(location.pathname);
    if (
      prevPathname === location.pathname &&
      prevProjectId &&
      nextProjectId &&
      prevProjectId === nextProjectId
    ) {
      return;
    }

    const copy = resolveRouteLoadingCopy(location.pathname);
    startNavigation({
      message: copy.message,
      subtitle: copy.subtitle,
    });

    if (copy.asyncManaged) {
      // Async pages call finishNavigation() / markRouteReady() once data is loaded;
      // PageTransitionProvider's failsafe timeout guarantees cleanup if a fetch hangs.
      return;
    }

    // For synchronous/static routes, wait for React commit + browser paint before marking ready.
    let raf1 = 0;
    let raf2 = 0;
    let timerId: number | null = null;

    if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
      raf1 = window.requestAnimationFrame(() => {
        raf2 = window.requestAnimationFrame(() => {
          markRouteReady();
        });
      });
    } else {
      timerId = window.setTimeout(() => {
        markRouteReady();
      }, 16);
    }

    return () => {
      if (raf1) window.cancelAnimationFrame(raf1);
      if (raf2) window.cancelAnimationFrame(raf2);
      if (timerId !== null) window.clearTimeout(timerId);
    };
  }, [routeKey, location.pathname, startNavigation, markRouteReady]);

  return null;
};
