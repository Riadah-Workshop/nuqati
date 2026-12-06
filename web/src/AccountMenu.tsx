import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from 'react';
import { ChevronDown } from 'lucide-react';

// The one account button of the top bar. It shows who is signed in; pressing it opens a short list (my account, tour, language, log out),
// so the top bar itself stays empty of buttons that are used once a day.
// The list is placed under the button with a fixed position and kept inside the window, in both writing directions.
// Click or Enter/Space opens it; ↑ ↓ Home End move, Enter runs the action, Esc or a click elsewhere closes it.

export type AccountMenuItem = {
  id: string;
  label: string;
  icon?: ReactNode;
  /** Set apart from the others by a line (log out). */
  separated?: boolean;
  onSelect: () => void;
};

const MARGIN = 8;

type Props = { name: string; detail: string; items: AccountMenuItem[]; label: string };

/** Two letters for the round badge: the first letters of the first two words ("Riad Ali" → "RA"). */
export function accountInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (!words.length) return '?';
  const letters = words.length === 1 ? Array.from(words[0]).slice(0, 2) : [Array.from(words[0])[0], Array.from(words[1])[0]];
  return letters.join('').toUpperCase();
}

export default function AccountMenu({ name, detail, items, label }: Props) {
  const menuId = useId();
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<{ top: number; left: number } | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    };
    const away = () => setOpen(false);
    document.addEventListener('mousedown', outside);
    window.addEventListener('resize', away);
    window.addEventListener('scroll', away, true);
    return () => {
      document.removeEventListener('mousedown', outside);
      window.removeEventListener('resize', away);
      window.removeEventListener('scroll', away, true);
    };
  }, [open]);

  // Under the button, its far edge on the button's far edge; never outside the window.
  useLayoutEffect(() => {
    if (!open || !trigger.current || !list.current) { setPlace(null); return; }
    const button = trigger.current.getBoundingClientRect();
    const box = list.current.getBoundingClientRect();
    const rtl = getComputedStyle(trigger.current).direction === 'rtl';
    const wanted = rtl ? button.left : button.right - box.width;
    const left = Math.max(MARGIN, Math.min(wanted, window.innerWidth - box.width - MARGIN));
    const top = Math.max(MARGIN, Math.min(button.bottom + 6, window.innerHeight - box.height - MARGIN));
    setPlace({ top, left });
  }, [open]);

  useEffect(() => {
    if (open && place) list.current?.querySelector<HTMLButtonElement>('button')?.focus({ preventScroll: true });
  }, [open, place]);

  function close(refocus: boolean) {
    setOpen(false);
    if (refocus) trigger.current?.focus();
  }

  function onKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    const buttons = Array.from(list.current?.querySelectorAll<HTMLButtonElement>('button') ?? []);
    const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
    let next = -1;
    if (event.key === 'Escape') { event.preventDefault(); close(true); return; }
    if (event.key === 'Tab') { setOpen(false); return; }
    if (event.key === 'ArrowDown') next = at < 0 ? 0 : (at + 1) % buttons.length;
    else if (event.key === 'ArrowUp') next = at <= 0 ? buttons.length - 1 : at - 1;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = buttons.length - 1;
    if (next >= 0) { event.preventDefault(); buttons[next]?.focus(); }
  }

  return (
    <div className="nq-account" ref={root}>
      <button type="button" ref={trigger} className="nq-account-trigger" aria-haspopup="menu" aria-expanded={open} aria-controls={open ? menuId : undefined}
        aria-label={`${label}: ${name}`} onClick={() => setOpen((v) => !v)}>
        <span className="nq-account-badge" aria-hidden="true">{accountInitials(name)}</span>
        <span className="nq-account-name">{name}</span>
        <ChevronDown size={15} aria-hidden="true" className="nq-account-chevron" />
      </button>
      {open && (
        <div className="nq-account-menu" id={menuId} role="menu" aria-label={label} ref={list} onKeyDown={onKeyDown}
          style={place ? { top: place.top, left: place.left } : { top: 0, left: 0, visibility: 'hidden' }}>
          <div className="nq-account-who"><strong>{name}</strong><small>{detail}</small></div>
          {items.map((item) => (
            <button type="button" role="menuitem" key={item.id} data-item={item.id} className={`nq-account-item${item.separated ? ' separated' : ''}`}
              onClick={() => { close(false); item.onSelect(); }}>
              {item.icon && <span className="nq-account-item-icon" aria-hidden="true">{item.icon}</span>}
              <span>{item.label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
