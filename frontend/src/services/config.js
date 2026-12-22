/**
 * Shared API configuration.
 *
 * Set VITE_API_BASE_URL in frontend/.env (copied from frontend/.env.example)
 * or in your CI / hosting environment before building. No fallback URL is
 * hardcoded so a misconfigured build fails immediately instead of silently
 * calling a developer machine from a user's browser.
 */
const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');

if (!rawBaseUrl) {
  throw new Error(
    '[Config] Missing VITE_API_BASE_URL. Copy frontend/.env.example to frontend/.env and set VITE_API_BASE_URL.'
  );
}

export const API_BASE_URL = rawBaseUrl;

/** Turn a backend photo path into a URL the browser can request on this host or a split API host. */
export function resolveApiUrl(url) {
  if (!url || url.startsWith('data:') || /^https?:\/\//i.test(url)) return url;
  if (!url.startsWith('/')) return url;
  if (API_BASE_URL.startsWith('http')) {
    const origin = API_BASE_URL.replace(/\/api\/?$/, '');
    return `${origin}${url}`;
  }
  return url;
}

export function isApiPhotoUrl(url) {
  if (!url) return false;
  return url.includes('/org-hierarchy/photos/') || url.startsWith('/api/');
}
