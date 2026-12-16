// Editing a geofence on the map (December 2026, the owner: "change the drawing or resize it easily on the map"). The geometry the
// handles need, without Leaflet, so it is tested directly (tests/geofenceEdit.test.ts).
export type Point = [number, number];
const R = 6371000;

/** Metres between two points (haversine). */
export function metres(a: Point, b: Point): number {
  const rad = Math.PI / 180, dLat = (b[0] - a[0]) * rad, dLon = (b[1] - a[1]) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Where the radius handle sits: due east of the centre, the radius away. */
export function radiusHandle(center: Point, radius: number): Point {
  return [center[0], center[1] + (radius / (R * Math.cos(center[0] * Math.PI / 180))) * (180 / Math.PI)];
}

/** A dragged radius handle as a whole radius in metres, kept to the allowed 50 m to 20 km. */
export function radiusFrom(center: Point, handle: Point): number {
  return Math.max(50, Math.min(20000, Math.round(metres(center, handle))));
}

/** The four corners of a rectangle kept as two opposite corners. */
export function rectangleCorners(points: Point[]): Point[] {
  if (points.length < 2) return points;
  const [a, b] = points;
  return [[a[0], a[1]], [a[0], b[1]], [b[0], b[1]], [b[0], a[1]]];
}

/** Dragging corner i of the four: the opposite corner stays, the rectangle is kept as the two. */
export function dragRectangle(points: Point[], corner: number, to: Point): Point[] {
  const corners = rectangleCorners(points);
  if (corners.length < 4) return points;
  return [corners[(corner + 2) % 4], to];
}

/** Moving, adding (between two corners) and removing a corner of a polygon; at least 3 stay, at most 60. */
export const movePoint = (points: Point[], i: number, to: Point): Point[] => points.map((p, k) => k === i ? to : p);
export const midpoints = (points: Point[]): Point[] => points.length < 3 ? [] : points.map((p, i) => { const q = points[(i + 1) % points.length]; return [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]; });
export const insertAfter = (points: Point[], i: number, at: Point): Point[] => points.length >= 60 ? points : [...points.slice(0, i + 1), at, ...points.slice(i + 1)];
export const removePoint = (points: Point[], i: number): Point[] => points.length <= 3 ? points : points.filter((_, k) => k !== i);
