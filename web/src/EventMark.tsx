// The mark of one kind of violation as a small picture (see eventMarks.ts), for lists, legends and timelines. It is an <img> of the
// ready-made SVG, so no HTML is injected into the page.
import { MARKS, markOf, markSvg, type MarkGroup } from './eventMarks';

const cache = new Map<string, string>();
function source(group: MarkGroup, severe: boolean, size: number): string {
  const key = `${group}|${severe}|${size}`;
  let url = cache.get(key);
  if (!url) { url = 'data:image/svg+xml;utf8,' + encodeURIComponent(markSvg(group, severe, size)); cache.set(key, url); }
  return url;
}

export default function EventMark({ type, group, severe, size = 18, lang = 'en' }: { type?: string; group?: MarkGroup; severe?: boolean; size?: number; lang?: 'en' | 'ar' }) {
  const mark = type ? markOf(type) : { group: group || 'other', severe: Boolean(severe) };
  const px = Math.round(mark.severe ? size * 1.25 : size);
  return <img className="nq-event-mark" src={source(mark.group, mark.severe, size)} width={px} height={px} alt={MARKS[mark.group][lang]} title={MARKS[mark.group][lang]} draggable={false}/>;
}
