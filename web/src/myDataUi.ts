// A copy of one's own data, "Download my data" (December 2026): small rules, no imports on purpose, so they are tested with plain
// Node (tests/myData.test.ts). Server: backend/app/features/account_export.py.

/** The file name the server gives the copy of one's data, for browsers that ignore the header. */
export function exportFileName(now: Date): string {
  const y = now.getUTCFullYear();
  const m = String(now.getUTCMonth() + 1).padStart(2, '0');
  const d = String(now.getUTCDate()).padStart(2, '0');
  return `nuqati-my-data-${y}${m}${d}.json`;
}
