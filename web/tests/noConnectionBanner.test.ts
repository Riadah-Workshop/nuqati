// The "Connection lost" banner above every page was removed on the owner's request (12 December 2026): it crowded the pages.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('no page carries the connection-lost banner, and the dashboard no longer asks for it', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  for (const gone of ['Connection lost ·', 'انقطاع الاتصال ·', 'connectionAlerts', '/api/v1/fleet/connection-alerts']) assert.equal(app.includes(gone), false, gone);
  assert.ok(app.includes("request('/api/v1/tracking-heartbeats')"));      // App Diagnostics still gets its heartbeats
});
