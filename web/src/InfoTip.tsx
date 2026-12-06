import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { Info } from 'lucide-react';
import './info-tip.css';

// A small ⓘ that holds a sentence the page does not need to print all the time (how a number is counted, what a status does not mean).
// It opens on hover, on keyboard focus and on a tap (a second tap or Esc closes it), and the bubble is kept inside the window.
// The sentence is still read by screen readers: the button is described by it.

type Props = {
  text: string;
  lang: 'en' | 'ar';
  /** A few words shown next to the ⓘ when it stands on its own under a table or a form ("About this data"). */
  caption?: string;
};

const MARGIN = 8;

export default function InfoTip({ text, lang, caption }: Props) {
  const id = useId();
  const [hover, setHover] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [place, setPlace] = useState<{ top: number; left: number } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const bubble = useRef<HTMLSpanElement>(null);
  const open = hover || pinned;

  // Under the ⓘ (above it when there is no room), centred on it, never outside the window.
  useLayoutEffect(() => {
    if (!open || !button.current || !bubble.current) { setPlace(null); return; }
    const at = button.current.getBoundingClientRect();
    const box = bubble.current.getBoundingClientRect();
    const left = Math.max(MARGIN, Math.min(at.left + at.width / 2 - box.width / 2, window.innerWidth - box.width - MARGIN));
    const below = at.bottom + 6;
    const top = below + box.height + MARGIN <= window.innerHeight ? below : Math.max(MARGIN, at.top - box.height - 6);
    setPlace({ top, left });
  }, [open, text]);

  useEffect(() => {
    if (!open) return;
    const away = () => { setHover(false); setPinned(false); };
    const outside = (event: MouseEvent) => { if (!button.current?.contains(event.target as Node)) setPinned(false); };
    window.addEventListener('scroll', away, true);
    window.addEventListener('resize', away);
    document.addEventListener('mousedown', outside);
    return () => {
      window.removeEventListener('scroll', away, true);
      window.removeEventListener('resize', away);
      document.removeEventListener('mousedown', outside);
    };
  }, [open]);

  return (
    <span className={`nq-tip${caption ? ' block' : ''}`}>
      <button type="button" ref={button} className={`nq-tip-button${caption ? ' with-caption' : ''}`} aria-label={caption ? undefined : (lang === 'en' ? 'More information' : 'معلومات إضافية')}
        aria-describedby={id} aria-expanded={open}
        onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)} onFocus={() => setHover(true)} onBlur={() => { setHover(false); setPinned(false); }}
        onClick={(event) => { event.preventDefault(); event.stopPropagation(); setPinned((v) => !v); }}
        onKeyDown={(event) => { if (event.key === 'Escape' && open) { event.stopPropagation(); setHover(false); setPinned(false); } }}>
        <Info size={15} aria-hidden="true" />{caption && <span>{caption}</span>}
      </button>
      {/* always in the page for screen readers; shown only while open */}
      <span role="tooltip" id={id} ref={bubble} dir={lang === 'ar' ? 'rtl' : 'ltr'} className={`nq-tip-bubble${open ? ' open' : ''}`}
        style={open && place ? { top: place.top, left: place.left } : undefined}>{text}</span>
    </span>
  );
}
