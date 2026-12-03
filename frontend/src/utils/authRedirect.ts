const POST_AUTH_REDIRECT_KEY = 'codesync.post_auth_redirect';

/**
 * Validates that a redirect target is a relative in-app path (never protocol-relative //).
 */
export function sanitizeRedirectPath(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed.startsWith('/') || trimmed.startsWith('//')) {
    return null;
  }
  return trimmed;
}

/**
 * Resolves the post-authentication destination from URL search params or saved OAuth state.
 */
export function getRedirectFromSearch(search: string): string {
  const params = new URLSearchParams(search);
  const direct = sanitizeRedirectPath(params.get('redirect'));
  if (direct) return direct;
  try {
    const stored = sanitizeRedirectPath(sessionStorage.getItem(POST_AUTH_REDIRECT_KEY));
    if (stored) return stored;
  } catch {
    // Ignore storage errors in sandboxed contexts
  }
  return '/dashboard';
}

/**
 * Saves an active ?redirect= query parameter into sessionStorage before triggering external OAuth.
 */
export function persistRedirectForOAuth(search: string): void {
  const params = new URLSearchParams(search);
  const safe = sanitizeRedirectPath(params.get('redirect'));
  try {
    if (safe) {
      sessionStorage.setItem(POST_AUTH_REDIRECT_KEY, safe);
    } else {
      sessionStorage.removeItem(POST_AUTH_REDIRECT_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

/**
 * Consumes and clears any stored post-auth redirect, returning '/dashboard' by default.
 */
export function consumePostAuthRedirect(search: string): string {
  const target = getRedirectFromSearch(search);
  try {
    sessionStorage.removeItem(POST_AUTH_REDIRECT_KEY);
  } catch {
    // Ignore storage errors
  }
  return target;
}

/**
 * Builds an auth link (/login or /register) carrying forward ?redirect= when present.
 */
export function buildAuthRouteWithRedirect(route: '/login' | '/register', search: string): string {
  const params = new URLSearchParams(search);
  const safe = sanitizeRedirectPath(params.get('redirect'));
  return safe ? `${route}?redirect=${encodeURIComponent(safe)}` : route;
}
