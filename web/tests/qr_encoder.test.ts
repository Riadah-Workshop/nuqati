// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/qrEncoder.ts (the QR code on the printed certificate), which has no imports on purpose.
// The golden file tests/qr_golden.json holds the matrices of three texts; each was decoded back to its text with an independent decoder
// (OpenCV) when the file was made, so a change that breaks the code cannot pass by accident.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { QR_MAX_VERSION, capacityBytes, eccBytes, encodeQr, qrPath, qrRows, qrSide } from '../src/qrEncoder.ts';

const golden: Record<string, { version: number; mask: number; rows: string[] }> = JSON.parse(readFileSync(new URL('./qr_golden.json', import.meta.url), 'utf8'));

test('Reed-Solomon bytes match the worked examples printed in the standard and in the usual tutorials', () => {
  // ISO/IEC 18004 Annex I: "01234567" in version 1-M, 10 error-correction codewords
  assert.deepEqual(eccBytes([16, 32, 12, 86, 97, 128, 236, 17, 236, 17, 236, 17, 236, 17, 236, 17], 10), [165, 36, 212, 193, 237, 54, 199, 135, 44, 85]);
  // "HELLO WORLD" in version 1-M
  assert.deepEqual(eccBytes([32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17], 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]);
});

test('capacity grows with the version and matches the standard for level M', () => {
  // byte-mode capacities of level M: 14, 26, 42, 62, 84, 106, 122, 152, 180, 213 (versions 1 to 10)
  assert.deepEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(capacityBytes), [14, 26, 42, 62, 84, 106, 122, 152, 180, 213]);
  for (let version = 2; version <= QR_MAX_VERSION; version++) assert.ok(capacityBytes(version) > capacityBytes(version - 1));
});

test('the smallest version that fits is chosen, and the size is 17 + 4 x version', () => {
  for (const [length, version] of [[1, 1], [14, 1], [15, 2], [26, 2], [27, 3], [62, 4], [63, 5], [213, 10], [214, 11]] as const) {
    const code = encodeQr('x'.repeat(length));
    assert.equal(code.version, version, `${length} bytes`);
    assert.equal(code.size, 17 + 4 * version);
    assert.equal(code.modules.length, code.size);
    assert.ok(code.modules.every((row) => row.length === code.size));
  }
});

test('too much text is refused instead of producing a broken code', () => {
  assert.doesNotThrow(() => encodeQr('x'.repeat(capacityBytes(QR_MAX_VERSION))));
  assert.throws(() => encodeQr('x'.repeat(capacityBytes(QR_MAX_VERSION) + 1)), /do not fit/);
});

test('the three finder patterns, the timing lines and the dark module are where the standard puts them', () => {
  for (const text of ['A', 'https://fleet.example.com/?certificate=NQ-7KQ2-M9XD-R4TN', 'x'.repeat(120)]) {
    const { modules, size } = encodeQr(text);
    const finder = (x0: number, y0: number) => {
      for (let y = 0; y < 7; y++) for (let x = 0; x < 7; x++) {
        const ring = Math.max(Math.abs(x - 3), Math.abs(y - 3));
        assert.equal(modules[y0 + y][x0 + x], ring !== 2, `finder at ${x0},${y0} module ${x},${y}`);
      }
    };
    finder(0, 0); finder(size - 7, 0); finder(0, size - 7);
    for (let i = 8; i < size - 8; i++) { assert.equal(modules[6][i], i % 2 === 0); assert.equal(modules[i][6], i % 2 === 0); }
    assert.equal(modules[size - 8][8], true, 'the always-dark module');
    // the light separators around the finders
    for (let i = 0; i < 8; i++) { assert.equal(modules[7][i], false); assert.equal(modules[i][7], false); }
  }
});

test('the format information is a valid BCH code word for level M and the chosen mask, in both copies', () => {
  const FORMATS = new Map<number, number>();
  for (let data = 0; data < 32; data++) {
    let remainder = data;
    for (let i = 0; i < 10; i++) remainder = (remainder << 1) ^ ((remainder >>> 9) * 0x537);
    FORMATS.set(((data << 10) | remainder) ^ 0x5412, data);
  }
  for (const text of ['A', 'https://fleet.example.com/?certificate=NQ-7KQ2-M9XD-R4TN', 'مرحبا']) {
    const { modules, size, mask } = encodeQr(text);
    const bit = (x: number, y: number) => (modules[y][x] ? 1 : 0);
    let first = 0;
    for (let i = 0; i <= 5; i++) first |= bit(8, i) << i;
    first |= bit(8, 7) << 6; first |= bit(8, 8) << 7; first |= bit(7, 8) << 8;
    for (let i = 9; i < 15; i++) first |= bit(14 - i, 8) << i;
    let second = 0;
    for (let i = 0; i < 8; i++) second |= bit(size - 1 - i, 8) << i;
    for (let i = 8; i < 15; i++) second |= bit(8, size - 15 + i) << i;
    assert.equal(first, second, 'both copies are the same');
    const data = FORMATS.get(first);
    assert.notEqual(data, undefined, 'a valid code word');
    assert.equal((data as number) >> 3, 0, 'level M');
    assert.equal((data as number) & 7, mask, 'the mask that was applied');
  }
});

test('the same text always gives the same picture, and different text gives a different one', () => {
  const a = qrRows(encodeQr('https://fleet.example.com/?certificate=NQ-7KQ2-M9XD-R4TN')).join('/');
  assert.equal(qrRows(encodeQr('https://fleet.example.com/?certificate=NQ-7KQ2-M9XD-R4TN')).join('/'), a);
  assert.notEqual(qrRows(encodeQr('https://fleet.example.com/?certificate=NQ-7KQ2-M9XD-R4TM')).join('/'), a);
});

test('golden matrices (each one was read back to its text by an independent decoder)', () => {
  const texts = Object.keys(golden);
  assert.equal(texts.length, 3);
  for (const text of texts) {
    const code = encodeQr(text);
    assert.equal(code.version, golden[text].version, text);
    assert.equal(code.mask, golden[text].mask, text);
    assert.deepEqual(qrRows(code), golden[text].rows, text);
  }
});

test('a forced mask is the one stored in the format bits, and the eight masks give eight different pictures', () => {
  const pictures = new Set<string>();
  for (let mask = 0; mask < 8; mask++) {
    const code = encodeQr('NQ-7KQ2-M9XD-R4TN', mask); // 17 bytes: version 2
    assert.equal(code.mask, mask);
    assert.equal(code.version, 2);
    pictures.add(qrRows(code).join('/'));
  }
  assert.equal(pictures.size, 8);
});

test('the SVG path draws exactly the dark modules, inside a quiet zone of four modules', () => {
  const code = encodeQr('https://fleet.example.com/?certificate=NQ-7KQ2-M9XD-R4TN');
  assert.equal(qrSide(code), code.size + 8);
  const path = qrPath(code, 4);
  // read the path back into a grid
  const grid = Array.from({ length: code.size }, () => new Array<boolean>(code.size).fill(false));
  for (const match of path.matchAll(/M(\d+) (\d+)h(\d+)v1h-(\d+)z/g)) {
    const [x, y, width, back] = [Number(match[1]) - 4, Number(match[2]) - 4, Number(match[3]), Number(match[4])];
    assert.equal(back, width, 'the rectangle closes');
    for (let i = 0; i < width; i++) grid[y][x + i] = true;
  }
  assert.deepEqual(grid, code.modules);
  assert.ok(!/[^MhvzM0-9 \-]/.test(path), 'only path commands and numbers');
  for (const match of path.matchAll(/M(\d+) (\d+)/g)) assert.ok(Number(match[1]) >= 4 && Number(match[2]) >= 4, 'nothing is drawn in the quiet zone');
});

test('the code is balanced enough to scan: neither almost all dark nor almost all light', () => {
  const code = encodeQr('https://fleet.example.com/?certificate=NQ-7KQ2-M9XD-R4TN');
  const dark = code.modules.flat().filter(Boolean).length;
  const share = dark / (code.size * code.size);
  assert.ok(share > 0.35 && share < 0.65, `${Math.round(share * 100)} % dark`);
});
