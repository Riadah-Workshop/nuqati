// The colour of a stretch of road by the speed driven on it: the same four bands on every map (Live Tracking, Passenger Trips, the
// Historical map view, and the trip window of Historical Tracking). No imports on purpose: web/tests/speed_bands.test.ts runs it
// with plain Node. LiveFleetMap.tsx draws inside a sandboxed frame and repeats the same numbers there (`function band`); a test
// keeps the two the same.

export type BandPoint = { latitude: number; longitude: number; speed_kmh?: number | null };
export type SpeedRun = { color: string; path: [number, number][] };

/** Under 40 km/h, 40 to 80, 80 to 120, and 120 or more. */
export const SPEED_BANDS = [
  { below: 40, color: '#38bdf8', label: '0–40' },
  { below: 80, color: '#22a565', label: '40–80' },
  { below: 120, color: '#f59e0b', label: '80–120' },
  { below: Infinity, color: '#e11d48', label: '120+' },
] as const;

/** The colour for a speed; a speed that is not known is drawn as the slowest band. */
export function bandColor(kmh: number | null | undefined): string {
  if (typeof kmh !== 'number' || !Number.isFinite(kmh)) return SPEED_BANDS[0].color;
  for (const band of SPEED_BANDS) if (kmh < band.below) return band.color;
  return SPEED_BANDS[SPEED_BANDS.length - 1].color;
}

/** The route cut into runs of one colour, in order. Each piece of road takes the colour of the speed at its end, and a run starts
 *  at the last point of the run before it, so the line has no gaps. Fewer than two points draw nothing. */
export function speedRuns(points: BandPoint[]): SpeedRun[] {
  const runs: SpeedRun[] = [];
  if (points.length < 2) return runs;
  let color = bandColor(points[1].speed_kmh);
  let path: [number, number][] = [[points[0].latitude, points[0].longitude]];
  for (let i = 1; i < points.length; i++) {
    const next = bandColor(points[i].speed_kmh);
    const here: [number, number] = [points[i].latitude, points[i].longitude];
    if (next !== color) {
      if (path.length > 1) runs.push({ color, path });
      path = [path[path.length - 1]];
      color = next;
    }
    path.push(here);
  }
  if (path.length > 1) runs.push({ color, path });
  return runs;
}
