import { useEffect, useState } from 'react';
import './billing.css';
import { bannerFor, type Lang, type View } from './billingUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;

/** One line at the top of every page for a manager whose trial is ending, whose payment is late, or whose changes are paused. Nothing is shown otherwise. */
export default function BillingBanner({ request, lang, refreshKey, onOpen }: { request: Request; lang: Lang; refreshKey: number; onOpen: () => void }) {
  const [view, setView] = useState<View | null>(null);
  useEffect(() => {
    let current = true;
    // a banner is a courtesy: when the status cannot be read (offline, or a role without it) it simply is not shown
    request('/api/v1/billing/status').then((loaded: View) => { if (current) setView(loaded); }).catch(() => { if (current) setView(null); });
    return () => { current = false; };
  }, [refreshKey]);
  const banner = bannerFor(view, lang);
  if (!banner) return null;
  return <div className={`nq-bill-banner nq-bill-banner-${banner.tone}`} role={banner.tone === 'bad' ? 'alert' : 'status'} data-testid="billing-banner">
    <span>{banner.text}</span>
    <button type="button" className="refresh" onClick={onOpen}>{lang === 'ar' ? 'فتح الاشتراك' : 'Open subscription'}</button>
  </div>;
}
