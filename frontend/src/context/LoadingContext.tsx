import React from 'react';
import {
  PageTransitionProvider,
  usePageTransition,
} from './PageTransitionContext';

interface LoadingContextValue {
  isNavigating: boolean;
  overlayMessage: string | null;
  startNavigation: () => void;
  finishNavigation: () => void;
  showBrandedLoader: (message?: string) => void;
  hideBrandedLoader: () => void;
}

export const LoadingProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  return <PageTransitionProvider>{children}</PageTransitionProvider>;
};

export function useLoading(): LoadingContextValue {
  const ctx = usePageTransition();
  return {
    isNavigating: ctx.isNavigating,
    overlayMessage: ctx.overlayMessage,
    startNavigation: () => ctx.startNavigation(),
    finishNavigation: ctx.finishNavigation,
    showBrandedLoader: (message?: string) => ctx.showBrandedLoader(message),
    hideBrandedLoader: ctx.hideBrandedLoader,
  };
}
