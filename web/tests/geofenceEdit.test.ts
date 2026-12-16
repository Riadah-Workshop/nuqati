import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dragRectangle, insertAfter, metres, midpoints, movePoint, radiusFrom, radiusHandle, rectangleCorners, removePoint, type Point } from '../src/geofenceEditUi.ts';

test('the radius handle sits on the edge and dragging it gives the radius back, kept to 50 m – 20 km', () => {
  const c: Point = [26.42, 50.09];
  const h = radiusHandle(c, 500);
  assert.ok(Math.abs(metres(c, h) - 500) < 1);
  assert.equal(radiusFrom(c, h), 500);
  assert.equal(radiusFrom(c, c), 50);
  assert.equal(radiusFrom(c, [27, 51]), 20000);
});

test('rectangle corners drag with the opposite corner fixed; polygon corners move, add and remove', () => {
  const r: Point[] = [[1, 1], [2, 3]];
  assert.deepEqual(rectangleCorners(r), [[1, 1], [1, 3], [2, 3], [2, 1]]);
  assert.deepEqual(dragRectangle(r, 1, [0, 4]), [[2, 1], [0, 4]]);       // corner (1,3) moved: (2,1) stays
  const p: Point[] = [[0, 0], [0, 2], [2, 2]];
  assert.deepEqual(movePoint(p, 1, [0, 3]), [[0, 0], [0, 3], [2, 2]]);
  assert.deepEqual(midpoints(p), [[0, 1], [1, 2], [1, 1]]);
  assert.deepEqual(insertAfter(p, 0, [0, 1]), [[0, 0], [0, 1], [0, 2], [2, 2]]);
  assert.deepEqual(removePoint(p, 0), p, 'a polygon keeps 3 corners');
  assert.deepEqual(removePoint([...p, [2, 0]], 3), p);
  const map = readFileSync(new URL('../src/GeofenceLocationsMap.tsx', import.meta.url), 'utf8');
  assert.match(map, /mid\.on\('dragend'/); assert.match(map, /edge\.on\('dragend'/); assert.match(map, /corner\.on\('contextmenu'/);
  assert.match(map, /if\(z\.id===hiddenId\)continue;/);
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /hiddenId=\{editingZoneId\} onRadius=/);
});
