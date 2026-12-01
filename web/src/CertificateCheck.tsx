import { useEffect, useState } from 'react';
import './certificate-check.css';
import { CHECK_NOTE, checkFailure, checkedAward, checkedStatus, monthTitle, type Bilingual, type CertificateCheck as Checked } from './recognitionUi';

const API = import.meta.env.VITE_API_BASE_URL ?? '';

type State =
  | { phase: 'loading' }
  | { phase: 'failed'; message: Bilingual; tone: 'invalid' | 'missing' | 'busy' | 'error' }
  | { phase: 'done'; result: Checked };

/** The public page a certificate's QR code opens: no sign-in, Arabic and English together. It shows valid or revoked, the award and the month
 *  of the certificate with this number, and nothing about the driver. */
export default function CertificateCheck({ number }: { number: string | null }) {
  const [state, setState] = useState<State>(number ? { phase: 'loading' } : { phase: 'failed', tone: 'invalid', message: checkFailure('invalid') });

  useEffect(() => {
    document.title = 'Nuqati · Certificate check / التحقق من الشهادة';
    // a certificate number is not something a search engine should list
    const meta = document.createElement('meta');
    meta.name = 'robots'; meta.content = 'noindex, nofollow';
    document.head.appendChild(meta);
    return () => { meta.remove(); };
  }, []);

  useEffect(() => {
    if (!number) return;
    const controller = new AbortController();
    setState({ phase: 'loading' });
    fetch(`${API}/api/v1/public/certificates/${encodeURIComponent(number)}`, { cache: 'no-store', signal: controller.signal })
      .then(async (reply) => {
        if (reply.status === 404) return setState({ phase: 'failed', tone: 'missing', message: checkFailure('missing') });
        if (reply.status === 429) return setState({ phase: 'failed', tone: 'busy', message: checkFailure('busy') });
        if (!reply.ok) return setState({ phase: 'failed', tone: 'error', message: checkFailure('error') });
        setState({ phase: 'done', result: await reply.json() });
      })
      .catch((error) => { if (error?.name !== 'AbortError') setState({ phase: 'failed', tone: 'error', message: checkFailure('error') }); });
    return () => controller.abort();
  }, [number]);

  const status = state.phase === 'done' ? checkedStatus(state.result.status) : null;
  const award = state.phase === 'done' ? checkedAward(state.result) : null;
  return <main className="nq-check" data-testid="certificate-check">
    <section className="nq-check-card">
      <h1><span lang="en" dir="ltr">Nuqati · Certificate check</span><span lang="ar" dir="rtl">نقاطي · التحقق من الشهادة</span></h1>
      {number && <p className="nq-check-number" dir="ltr">{number}</p>}
      {state.phase === 'loading' && <p role="status" className="nq-check-wait"><span lang="en" dir="ltr">Checking…</span><span lang="ar" dir="rtl">جارٍ التحقق…</span></p>}
      {state.phase === 'failed' && <div role="alert" className={`nq-check-result is-${state.tone}`}>
        <p lang="en" dir="ltr">{state.message.en}</p>
        <p lang="ar" dir="rtl">{state.message.ar}</p>
      </div>}
      {state.phase === 'done' && status && award && <div role="status" className={`nq-check-result is-${status.tone}`} data-status={status.tone}>
        <div className="nq-check-mark" aria-hidden="true">{status.tone === 'valid' ? '✔' : '✖'}</div>
        <p className="nq-check-status"><span lang="en" dir="ltr">{status.en}</span><span lang="ar" dir="rtl">{status.ar}</span></p>
        <dl>
          <div><dt><span lang="en" dir="ltr">Award</span> · <span lang="ar" dir="rtl">الجائزة</span></dt><dd><span lang="en" dir="ltr">{award.en}</span><span lang="ar" dir="rtl">{award.ar}</span></dd></div>
          <div><dt><span lang="en" dir="ltr">Month</span> · <span lang="ar" dir="rtl">الشهر</span></dt><dd><span lang="en" dir="ltr">{monthTitle(state.result.month, 'en')}</span><span lang="ar" dir="rtl">{monthTitle(state.result.month, 'ar')}</span></dd></div>
        </dl>
      </div>}
      {state.phase !== 'loading' && <p className="nq-check-note"><span lang="en" dir="ltr">{CHECK_NOTE.en}</span><span lang="ar" dir="rtl">{CHECK_NOTE.ar}</span></p>}
    </section>
  </main>;
}
