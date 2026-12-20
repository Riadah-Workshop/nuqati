// Every table on the dark dashboard has light text (20 December 2026, the owner: "the font is not clear at all").
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const styles = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8');

test('tables outside .table-wrap are no longer dark grey on dark', () => {
  const last = (sel: string) => { const all = [...styles.matchAll(new RegExp(`(?:^|[}\\n])${sel}\\{([^}]*)\\}`, 'g'))]; return all.at(-1)?.[1] ?? ''; };
  assert.match(last('td'), /color:#e3eef3/);
  assert.match(last('th'), /background:#1c2a35/);
  assert.ok(styles.lastIndexOf('td{color:#e3eef3') > styles.indexOf('td{color:#31425b}'), 'the dark rule comes after the old light one');
});
