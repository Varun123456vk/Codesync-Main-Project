import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { CodeSyncLoader } from '../components/common/CodeSyncLoader';
import { PageProgressBar } from '../components/common/LoadingStates';

interface LoadingContextValue {
  isNavigating: boolean;
  overlayMessage: string | null;
  startNavigation: () => void;
  finishNavigation: () => void;
  showBrandedLoader: (message?: string) => void;
  hideBrandedLoader: () => void;
}

const LoadingContext = createContext<LoadingContextValue | null>(null);

const FLICKER_DELAY_MS = 120;
const FAILSAFE_TIMEOUT_MS = 8000;

export const LoadingProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const [barActive, setBarActive] = useState(false);
  const [progress, setProgress] = useState(0);
  const [isNavigating, setIsNavigating] = useState(false);
  const [overlayMessage, setOverlayMessage] = useState<string | null>(null);

  const delayTimerRef = useRef<number | null>(null);
  const trickleTimerRef = useRef<number | null>(null);
  const hideTimerRef = useRef<number | null>(null);
  const failsafeTimerRef = useRef<number | null>(null);
  const overlayTimerRef = useRef<number | null>(null);
  const navActiveRef = useRef(false);
  const barActiveRef = useRef(false);

  const clearTimers = useCallback(() => {
    if (delayTimerRef.current !== null) {
      window.clearTimeout(delayTimerRef.current);
      delayTimerRef.current = null;
    }
    if (trickleTimerRef.current !== null) {
      window.clearInterval(trickleTimerRef.current);
      trickleTimerRef.current = null;
    }
    if (hideTimerRef.current !== null) {
      window.clearTimeout(hideTimerRef.current);
      hideTimerRef.current = null;
    }
    if (failsafeTimerRef.current !== null) {
      window.clearTimeout(failsafeTimerRef.current);
      failsafeTimerRef.current = null;
    }
  }, []);

  const hideBrandedLoader = useCallback(() => {
    if (overlayTimerRef.current !== null) {
      window.clearTimeout(overlayTimerRef.current);
      overlayTimerRef.current = null;
    }
    setOverlayMessage(null);
  }, []);

  const showBrandedLoader = useCallback(
    (message = 'Preparing your workspace...') => {
      if (overlayTimerRef.current !== null) {
        window.clearTimeout(overlayTimerRef.current);
      }
      setOverlayMessage(message);
      overlayTimerRef.current = window.setTimeout(() => {
        setOverlayMessage(null);
        overlayTimerRef.current = null;
      }, FAILSAFE_TIMEOUT_MS);
    },
    []
  );

  const finishNavigation = useCallback(() => {
    navActiveRef.current = false;
    setIsNavigating(false);
    hideBrandedLoader();
    clearTimers();

    if (!barActiveRef.current) {
      setBarActive(false);
      setProgress(0);
      return;
    }

    setProgress(100);
    hideTimerRef.current = window.setTimeout(() => {
      barActiveRef.current = false;
      setBarActive(false);
      setProgress(0);
      hideTimerRef.current = null;
    }, 220);
  }, [clearTimers, hideBrandedLoader]);

  const startNavigation = useCallback(() => {
    clearTimers();
    navActiveRef.current = true;
    setIsNavigating(true);

    // Debounce visible bar so instant (<120ms) navigations never flicker
    delayTimerRef.current = window.setTimeout(() => {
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
    }, FLICKER_DELAY_MS);

    // Hard failsafe ensures progress indicator can never remain stuck indefinitely
    failsafeTimerRef.current = window.setTimeout(() => {
      finishNavigation();
    }, FAILSAFE_TIMEOUT_MS);
  }, [clearTimers, finishNavigation]);

  // Complete transition automatically after route switches if no page-level async fetch keeps it open
  useEffect(() => {
    if (!navActiveRef.current) return;
    const settleTimer = window.setTimeout(() => {
      finishNavigation();
    }, 180);
    return () => window.clearTimeout(settleTimer);
  }, [location.pathname, location.search, finishNavigation]);

  useEffect(() => {
    return () => {
      clearTimers();
      if (overlayTimerRef.current !== null) {
        window.clearTimeout(overlayTimerRef.current);
      }
    };
  }, [clearTimers]);

  return (
    <LoadingContext.Provider
      value={{
        isNavigating,
        overlayMessage,
        startNavigation,
        finishNavigation,
        showBrandedLoader,
        hideBrandedLoader,
      }}
    >
      <PageProgressBar active={barActive} progress={progress} />
      {overlayMessage && (
        <CodeSyncLoader overlay fullscreen message={overlayMessage} />
      )}
      {children}
    </LoadingContext.Provider>
  );
};

export function useLoading(): LoadingContextValue {
  const ctx = useContext(LoadingContext);
  if (!ctx) {
    return {
      isNavigating: false,
      overlayMessage: null,
      startNavigation: () => {},
      finishNavigation: () => {},
      showBrandedLoader: () => {},
      hideBrandedLoader: () => {},
    };
  }
  return ctx;
}
