import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { GlobalPageLoader } from '../components/common/GlobalPageLoader';
import { PageProgressBar } from '../components/common/LoadingStates';

export interface PageTransitionStartOptions {
  message?: string;
  subtitle?: string;
  immediate?: boolean;
}

export interface PageTransitionContextValue {
  isNavigating: boolean;
  isLoaderVisible: boolean;
  overlayMessage: string | null;
  overlaySubtitle: string;
  startNavigation: (options?: PageTransitionStartOptions) => void;
  finishNavigation: () => void;
  markRouteReady: () => void;
  showBrandedLoader: (message?: string, subtitle?: string) => void;
  hideBrandedLoader: () => void;
  setOverlaySuppressed: (suppressed: boolean) => void;
}

const PageTransitionContext = createContext<PageTransitionContextValue | null>(null);

const DEFAULT_MESSAGE = 'Preparing your workspace...';
const DEFAULT_SUBTITLE = 'Synchronizing your development environment';
const BAR_FLICKER_DELAY_MS = 120;
const OVERLAY_FLICKER_DELAY_MS = 85;
const EXIT_FADE_MS = 240;
const FAILSAFE_TIMEOUT_MS = 8000;

export const PageTransitionProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [barActive, setBarActive] = useState(false);
  const [progress, setProgress] = useState(0);
  const [isNavigating, setIsNavigating] = useState(false);
  const [loaderVisible, setLoaderVisible] = useState(false);
  const [isExiting, setIsExiting] = useState(false);
  const [overlayMessage, setOverlayMessage] = useState<string | null>(null);
  const [overlaySubtitle, setOverlaySubtitle] = useState<string>(DEFAULT_SUBTITLE);
  const [overlaySuppressed, setOverlaySuppressed] = useState(false);

  const barDelayTimerRef = useRef<number | null>(null);
  const overlayDelayTimerRef = useRef<number | null>(null);
  const trickleTimerRef = useRef<number | null>(null);
  const hideBarTimerRef = useRef<number | null>(null);
  const exitFadeTimerRef = useRef<number | null>(null);
  const failsafeTimerRef = useRef<number | null>(null);
  const manualOverlayTimerRef = useRef<number | null>(null);

  const navActiveRef = useRef(false);
  const barActiveRef = useRef(false);
  const loaderVisibleRef = useRef(false);

  const clearTransitionTimers = useCallback(() => {
    if (barDelayTimerRef.current !== null) {
      window.clearTimeout(barDelayTimerRef.current);
      barDelayTimerRef.current = null;
    }
    if (overlayDelayTimerRef.current !== null) {
      window.clearTimeout(overlayDelayTimerRef.current);
      overlayDelayTimerRef.current = null;
    }
    if (trickleTimerRef.current !== null) {
      window.clearInterval(trickleTimerRef.current);
      trickleTimerRef.current = null;
    }
    if (hideBarTimerRef.current !== null) {
      window.clearTimeout(hideBarTimerRef.current);
      hideBarTimerRef.current = null;
    }
    if (exitFadeTimerRef.current !== null) {
      window.clearTimeout(exitFadeTimerRef.current);
      exitFadeTimerRef.current = null;
    }
    if (failsafeTimerRef.current !== null) {
      window.clearTimeout(failsafeTimerRef.current);
      failsafeTimerRef.current = null;
    }
  }, []);

  const hideBrandedLoader = useCallback((immediate = false) => {
    if (manualOverlayTimerRef.current !== null) {
      window.clearTimeout(manualOverlayTimerRef.current);
      manualOverlayTimerRef.current = null;
    }
    if (exitFadeTimerRef.current !== null) {
      window.clearTimeout(exitFadeTimerRef.current);
      exitFadeTimerRef.current = null;
    }
    if (!loaderVisibleRef.current || immediate) {
      loaderVisibleRef.current = false;
      setLoaderVisible(false);
      setOverlayMessage(null);
      setIsExiting(false);
      return;
    }
    setIsExiting(true);
    exitFadeTimerRef.current = window.setTimeout(() => {
      loaderVisibleRef.current = false;
      setLoaderVisible(false);
      setIsExiting(false);
      setOverlayMessage(null);
      exitFadeTimerRef.current = null;
    }, EXIT_FADE_MS);
  }, []);

  const showBrandedLoader = useCallback(
    (message = DEFAULT_MESSAGE, subtitle = DEFAULT_SUBTITLE) => {
      if (manualOverlayTimerRef.current !== null) {
        window.clearTimeout(manualOverlayTimerRef.current);
      }
      if (exitFadeTimerRef.current !== null) {
        window.clearTimeout(exitFadeTimerRef.current);
        exitFadeTimerRef.current = null;
      }
      setOverlayMessage(message);
      setOverlaySubtitle(subtitle);
      setIsExiting(false);
      loaderVisibleRef.current = true;
      setLoaderVisible(true);

      manualOverlayTimerRef.current = window.setTimeout(() => {
        manualOverlayTimerRef.current = null;
        hideBrandedLoader(true);
      }, FAILSAFE_TIMEOUT_MS);
    },
    [hideBrandedLoader]
  );

  const finishNavigation = useCallback(
    (immediate = false) => {
      navActiveRef.current = false;
      setIsNavigating(false);

      if (barDelayTimerRef.current !== null) {
        window.clearTimeout(barDelayTimerRef.current);
        barDelayTimerRef.current = null;
      }
      if (overlayDelayTimerRef.current !== null) {
        window.clearTimeout(overlayDelayTimerRef.current);
        overlayDelayTimerRef.current = null;
      }
      if (trickleTimerRef.current !== null) {
        window.clearInterval(trickleTimerRef.current);
        trickleTimerRef.current = null;
      }
      if (failsafeTimerRef.current !== null) {
        window.clearTimeout(failsafeTimerRef.current);
        failsafeTimerRef.current = null;
      }

      hideBrandedLoader(immediate);

      if (!barActiveRef.current) {
        setBarActive(false);
        setProgress(0);
        return;
      }

      setProgress(100);
      if (hideBarTimerRef.current !== null) {
        window.clearTimeout(hideBarTimerRef.current);
      }
      hideBarTimerRef.current = window.setTimeout(() => {
        barActiveRef.current = false;
        setBarActive(false);
        setProgress(0);
        hideBarTimerRef.current = null;
      }, 220);
    },
    [hideBrandedLoader]
  );

  const startNavigation = useCallback(
    (options?: PageTransitionStartOptions) => {
      clearTransitionTimers();
      navActiveRef.current = true;
      setIsNavigating(true);

      const nextMessage = options?.message || DEFAULT_MESSAGE;
      const nextSubtitle = options?.subtitle || DEFAULT_SUBTITLE;
      setOverlayMessage(nextMessage);
      setOverlaySubtitle(nextSubtitle);
      setIsExiting(false);

      if (options?.immediate) {
        loaderVisibleRef.current = true;
        setLoaderVisible(true);
      } else {
        // Avoid distracting flash for instant cached/static route transitions
        overlayDelayTimerRef.current = window.setTimeout(() => {
          overlayDelayTimerRef.current = null;
          if (!navActiveRef.current) return;
          loaderVisibleRef.current = true;
          setLoaderVisible(true);
        }, OVERLAY_FLICKER_DELAY_MS);
      }

      barDelayTimerRef.current = window.setTimeout(() => {
        barDelayTimerRef.current = null;
        if (!navActiveRef.current) return;
        barActiveRef.current = true;
        setBarActive(true);
        setProgress(22);
        trickleTimerRef.current = window.setInterval(() => {
          setProgress((prev) => {
            if (prev >= 88) return prev;
            return prev + Math.max(2, (88 - prev) * 0.25);
          });
        }, 180);
      }, BAR_FLICKER_DELAY_MS);

      failsafeTimerRef.current = window.setTimeout(() => {
        finishNavigation(true);
      }, FAILSAFE_TIMEOUT_MS);
    },
    [clearTransitionTimers, finishNavigation]
  );

  useEffect(() => {
    return () => {
      clearTransitionTimers();
      if (manualOverlayTimerRef.current !== null) {
        window.clearTimeout(manualOverlayTimerRef.current);
      }
    };
  }, [clearTransitionTimers]);

  return (
    <PageTransitionContext.Provider
      value={{
        isNavigating,
        isLoaderVisible: loaderVisible && !overlaySuppressed,
        overlayMessage,
        overlaySubtitle,
        startNavigation,
        finishNavigation: () => finishNavigation(false),
        markRouteReady: () => finishNavigation(false),
        showBrandedLoader,
        hideBrandedLoader: () => hideBrandedLoader(true),
        setOverlaySuppressed,
      }}
    >
      <PageProgressBar active={barActive} progress={progress} />
      {loaderVisible && !overlaySuppressed && (
        <div data-testid="codesync-loader" className="contents">
          <GlobalPageLoader
            visible
            exiting={isExiting}
            message={overlayMessage || DEFAULT_MESSAGE}
            subtitle={overlaySubtitle}
          />
        </div>
      )}
      {children}
    </PageTransitionContext.Provider>
  );
};

export function usePageTransition(): PageTransitionContextValue {
  const ctx = useContext(PageTransitionContext);
  if (!ctx) {
    return {
      isNavigating: false,
      isLoaderVisible: false,
      overlayMessage: null,
      overlaySubtitle: DEFAULT_SUBTITLE,
      startNavigation: () => {},
      finishNavigation: () => {},
      markRouteReady: () => {},
      showBrandedLoader: () => {},
      hideBrandedLoader: () => {},
      setOverlaySuppressed: () => {},
    };
  }
  return ctx;
}
