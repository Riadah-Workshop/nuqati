// Company isolation for the dashboard (December 2026).
//
// A Super Admin works in ONE company at a time: the one chosen in the top bar. Every request the dashboard sends states that company in
// the X-Nuqati-Company header ("none" when no company is chosen), and the server limits every list to it. Because the header is added
// here, in one place, to every call to the API, no page, component or export can forget it.
// For every other role the header is not sent, and the server would ignore it anyway: a company account always sees only its own company.

export const COMPANY_HEADER = 'X-Nuqati-Company';

// null = not decided yet (before the signed-in user is known): sent as "none", so nothing from any company can arrive early.
// ''   = a company account: no header.
let scope: string | null = null;

export function companyScopeHeader(): string | null {
  if (scope === '') return null;
  return scope === null ? 'none' : scope;
}

/** A company id, 'none' (Super Admin with no company chosen), '' (company account) or null (signed out). */
export function setCompanyScope(value: string | null): void {
  scope = value;
}

export function storedCompany(userId: number): string {
  try { return localStorage.getItem(`nuqati.company-context.${userId}`) || ''; } catch { return ''; }
}

/** Call the moment the signed-in user is known, before anything is loaded for them. */
export function scopeForUser(user: { id: number; role: string } | null): void {
  if (!user) { scope = null; return; }
  scope = user.role === 'super_admin' ? (storedCompany(user.id) || 'none') : '';
}

let installed = false;
/** Adds the header to every request to the Nuqati API. Installed once, before the dashboard renders. */
export function installCompanyScope(): void {
  if (installed || typeof window === 'undefined' || typeof window.fetch !== 'function') return;
  installed = true;
  const original = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : '';
    const value = companyScopeHeader();
    if (!url || !url.includes('/api/v1/') || value === null) return original(input, init);
    const headers = new Headers(init?.headers);
    headers.set(COMPANY_HEADER, value);
    return original(input, { ...init, headers });
  };
}
