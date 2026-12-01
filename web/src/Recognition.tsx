import { useEffect, useMemo, useState } from 'react';
import { Award, Ban, RotateCcw, Undo2 } from 'lucide-react';
import RowMenu from './RowMenu';
import CertificateDialog from './Certificate';
import './messages-recognition.css';
import { canIssueCertificate, directionNote, medalEmoji, monthTitle, publishBlocker, reasonText, recentMonths, scoreText, sortEntries, verifyUrl, type Lang } from './recognitionUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;
type Props = { request: Request; lang: Lang; companyId: string; companyName: string };

export default function Recognition({ request, lang, companyId, companyName }: Props) {
  const ar = lang === 'ar';
  const cid = companyId ? Number(companyId) : null;
  const months = useMemo(() => recentMonths(new Date(), 12), []);
  const [month, setMonth] = useState(months[0]);
  const [preview, setPreview] = useState<any | null>(null);
  const [result, setResult] = useState<any | null>(null);
  const [text, setText] = useState<{ title: string; body: string; hidden: boolean; defaults: { title: string; body: string } } | null>(null);
  const [audience, setAudience] = useState<'all' | 'winners'>('all');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [logo, setLogo] = useState<{ company: number; data: string } | null>(null);
  const [cert, setCert] = useState<{ award: any; logo: string } | null>(null);
  const [note, setNote] = useState('');
  const query = cid ? `?company_id=${cid}` : '';
  const fail = (e: unknown) => setNote(e instanceof Error ? e.message : String(e));
  const when = (value: string | null) => (value ? new Date(value).toLocaleString(ar ? 'ar-SA' : 'en-GB') : '');

  async function load() {
    setPreview(null); setResult(null); setText(null); setCert(null);
    if (!cid) return;
    setLoading(true);
    try {
      const data = await request(`/api/v1/recognition/preview?month=${month}${cid ? `&company_id=${cid}` : ''}`);
      setPreview(data);
      if (data.published) {
        const [published, draft] = await Promise.all([request(`/api/v1/recognition/${month}${query}`), request(`/api/v1/recognition/${month}/announce-draft${query}`)]);
        setResult(published);
        setText({ title: draft.title, body: draft.body, hidden: !!draft.names_hidden, defaults: { title: draft.title, body: draft.body } });
      }
    } catch (e) { fail(e); } finally { setLoading(false); }
  }
  useEffect(() => { setNote(''); void load(); }, [cid, month]);

  async function act(path: string, body: unknown, done: string) {
    setBusy(true); setNote('');
    try {
      await request(path, { method: 'POST', body: JSON.stringify(body) });
      await load();
      setNote(done);
    } catch (e) { fail(e); } finally { setBusy(false); }
  }

  function exclude(driverId: number) {
    const reason = window.prompt(ar ? 'سبب استبعاد السائق من ترتيب هذا الشهر (مطلوب)' : 'Why is this driver removed from this month\'s ranking? (required)');
    if (!reason || !reason.trim()) return;
    void act(`/api/v1/recognition/${month}/exclude${query}`, { driver_id: driverId, reason: reason.trim() }, ar ? 'تم استبعاد السائق' : 'Driver removed from the ranking');
  }
  const include = (driverId: number) => void act(`/api/v1/recognition/${month}/include${query}`, { driver_id: driverId }, ar ? 'أُعيد السائق إلى الترتيب' : 'Driver put back in the ranking');

  function publish() {
    if (!preview || !window.confirm(ar ? `نشر نتائج ${monthTitle(month, lang)}؟ لا يمكن تغييرها بعد النشر (يمكن سحب جائزة بسبب مكتوب).` : `Publish the result for ${monthTitle(month, lang)}? It cannot be changed afterwards (an award can be revoked with a reason).`)) return;
    void act(`/api/v1/recognition/${month}/publish${query}`, { fingerprint: preview.fingerprint }, ar ? 'تم نشر النتائج' : 'Result published');
  }

  // The company's own logo (set under Companies) goes on the certificate. A missing or unreadable logo never blocks the certificate.
  async function openCertificate(award: any) {
    if (!canIssueCertificate(award)) return;
    let data = logo && logo.company === cid ? logo.data : '';
    if (!(logo && logo.company === cid)) {
      try { data = (await request(`/api/v1/companies/${cid}/driver-logo`)).logo_data || ''; } catch { data = ''; }
      setLogo({ company: cid as number, data });
    }
    setCert({ award, logo: data });
  }

  function revoke(awardId: number) {
    const reason = window.prompt(ar ? 'سبب سحب الجائزة (مطلوب)' : 'Why is this award revoked? (required)');
    if (!reason || !reason.trim()) return;
    void act(`/api/v1/recognition/awards/${awardId}/revoke`, { reason: reason.trim() }, ar ? 'تم سحب الجائزة' : 'Award revoked');
  }

  function announce() {
    if (!text) return;
    const custom = text.title !== text.defaults.title || text.body !== text.defaults.body;
    const to = audience === 'all' ? (ar ? 'جميع السائقين' : 'all drivers') : (ar ? 'الفائزين فقط' : 'the winners only');
    if (!window.confirm(ar ? `إرسال إعلان أفضل سائق إلى ${to}؟` : `Announce the best driver to ${to}?`)) return;
    void act(`/api/v1/recognition/${month}/announce${query}`, audience === 'all' && custom ? { audience, title: text.title, body: text.body } : { audience },
      ar ? 'تم إرسال الإعلان' : 'Announcement sent');
  }

  if (!cid) return <section className="panel nq-rec" dir={ar ? 'rtl' : 'ltr'}><p>{ar ? 'اختر الشركة أولاً' : 'Select a company first.'}</p></section>;

  const entries = preview ? sortEntries<any>((preview.entries || []).map((e: any) => ({ ...e }))) : [];
  const eligible = entries.filter((e: any) => e.eligible);
  const blocker = preview ? publishBlocker({ published: !!preview.published, can_publish: !!preview.can_publish, publishable_from: preview.publishable_from || '', eligibleCount: eligible.length }, lang) : '';
  const awards: any[] = result ? result.awards || [] : [];
  const ranked = awards.filter((a) => a.kind === 'rank');
  const improved = awards.filter((a) => a.kind === 'most_improved');
  const podium = ranked.filter((a) => a.rank !== null && a.rank <= 3 && !a.revoked_at);

  return <section className="panel nq-rec" dir={ar ? 'rtl' : 'ltr'}>
    <div className="nq-msg-heading">
      <div><h3>{ar ? 'تكريم السائقين الشهري' : 'Monthly driver recognition'}</h3>
        <p>{ar ? 'ترتيب السائقين حسب نتيجة الشركة الرسمية. راجع الترتيب، ثم انشره، ثم أعلن أفضل سائق.' : 'Drivers ranked by the company\'s official score. Review the ranking, publish it, then announce the best driver.'}</p></div>
      <label className="nq-rec-month">{ar ? 'الشهر' : 'Month'}
        <select value={month} onChange={(e) => setMonth(e.target.value)}>{months.map((m) => <option key={m} value={m}>{monthTitle(m, lang)}</option>)}</select></label>
    </div>
    {note && <div className="notice" role="status">{note}</div>}
    {loading && <p>{ar ? 'جارٍ التحميل…' : 'Loading…'}</p>}

    {preview && <p className="nq-msg-hint">
      {directionNote(preview.score_direction, lang)} · {ar ? `الحد الأدنى ${preview.rules.min_distance_km} كم و${preview.rules.min_active_days} أيام نشاط` : `Minimum ${preview.rules.min_distance_km} km and ${preview.rules.min_active_days} active days`}
      {' · '}{ar ? 'أشهر UTC مثل تقرير الأسطول الشهري' : 'Months are UTC, like the monthly fleet report'}
    </p>}

    {preview && !preview.published && <>
      <div className="table-wrap"><table>
        <thead><tr><th>#</th><th>{ar ? 'السائق' : 'Driver'}</th><th>{ar ? 'النتيجة' : 'Score'}</th><th>{ar ? 'المسافة (كم)' : 'Distance (km)'}</th><th>{ar ? 'أيام النشاط' : 'Active days'}</th><th>{ar ? 'الرحلات' : 'Trips'}</th><th>{ar ? 'الحالة' : 'Status'}</th><th></th></tr></thead>
        <tbody>
          {entries.map((e: any) => <tr key={e.driver_id} className={e.eligible ? '' : 'nq-rec-out'}>
            <td>{e.eligible ? <>{medalEmoji(e.rank)} {e.rank}</> : '—'}</td><td dir="auto">{e.name}</td><td>{scoreText(e.score)}</td>
            <td>{Math.round(e.distance_km * 10) / 10}</td><td>{e.active_days}</td><td>{e.trip_count}</td>
            <td>{e.eligible ? (ar ? 'مؤهل' : 'Eligible') : reasonText(e.reason, lang)}{e.exclusion_reason ? <small dir="auto"> — {e.exclusion_reason}</small> : null}</td>
            <td><RowMenu lang={lang} label={ar ? 'إجراءات السائق' : 'Driver actions'} items={e.reason === 'excluded'
              ? [{ id: 'include', label: ar ? 'إعادة إلى الترتيب' : 'Put back in the ranking', icon: <RotateCcw size={15} />, onSelect: () => include(e.driver_id) }]
              : [{ id: 'exclude', label: ar ? 'استبعاد من الترتيب…' : 'Remove from the ranking…', icon: <Ban size={15} />, danger: true, onSelect: () => exclude(e.driver_id) }]} /></td>
          </tr>)}
          {entries.length === 0 && <tr><td colSpan={8}>{ar ? 'لا يوجد سائقون' : 'No drivers'}</td></tr>}
        </tbody>
      </table></div>
      {(preview.most_improved || []).length > 0 && <p className="nq-rec-improved">🚀 {ar ? 'الأكثر تحسناً: ' : 'Most improved: '}{(preview.most_improved as any[]).map((e) => e.name).join(', ')}</p>}
      <div className="nq-msg-actions">
        <button type="button" className="primary" disabled={!!blocker || busy} onClick={publish}>{ar ? 'نشر النتائج' : 'Publish the result'}</button>
        {blocker && <span className="nq-msg-hint" role="status">{blocker}</span>}
      </div>
    </>}

    {preview && preview.published && result && <>
      <p className="nq-msg-hint">{ar ? 'نُشر في ' : 'Published '}{when(result.published_at)}{result.announced_at ? ` · ${ar ? 'أُعلن في' : 'announced'} ${when(result.announced_at)}` : ''}</p>
      <div className="nq-rec-podium">
        {podium.map((a) => <div key={a.id} className={`nq-rec-medal nq-rec-${a.medal}`}>
          <span className="nq-rec-emoji" aria-hidden="true">{medalEmoji(a.rank)}</span>
          <strong dir="auto">{a.name}</strong><span>{scoreText(a.score)}</span>
          <small>{a.certificate_no}</small>
          <button type="button" className="refresh" onClick={() => void openCertificate(a)}>{ar ? 'الشهادة' : 'Certificate'}</button>
        </div>)}
      </div>
      <div className="table-wrap"><table>
        <thead><tr><th>#</th><th>{ar ? 'السائق' : 'Driver'}</th><th>{ar ? 'النتيجة' : 'Score'}</th><th>{ar ? 'المسافة (كم)' : 'Distance (km)'}</th><th>{ar ? 'أيام النشاط' : 'Active days'}</th><th>{ar ? 'رقم الشهادة' : 'Certificate'}</th><th>{ar ? 'الحالة' : 'Status'}</th><th></th></tr></thead>
        <tbody>
          {[...ranked, ...improved].map((a) => <tr key={a.id} className={a.revoked_at ? 'nq-rec-out' : ''}>
            <td>{a.kind === 'rank' ? <>{medalEmoji(a.rank)} {a.rank}</> : '🚀'}</td>
            <td dir="auto">{a.name}{a.hide_name ? <small> · {ar ? 'يخفي اسمه عن السائقين' : 'name hidden from drivers'}</small> : null}</td>
            <td>{scoreText(a.score)}</td><td>{Math.round(a.distance_km * 10) / 10}</td><td>{a.active_days}</td>
            <td>{a.certificate_no || '—'}</td>
            <td>{a.revoked_at ? <>{ar ? 'مسحوبة' : 'Revoked'}<small dir="auto"> — {a.revoke_reason}</small></> : a.kind === 'most_improved' ? (ar ? 'الأكثر تحسناً' : 'Most improved') : (ar ? 'منشورة' : 'Published')}</td>
            <td><RowMenu lang={lang} label={ar ? 'إجراءات الجائزة' : 'Award actions'} items={[
              { id: 'certificate', label: ar ? 'فتح الشهادة / طباعة' : 'Open certificate / print', icon: <Award size={15} />, disabled: !canIssueCertificate(a), onSelect: () => { void openCertificate(a); } },
              { id: 'revoke', label: ar ? 'سحب الجائزة…' : 'Revoke the award…', icon: <Undo2 size={15} />, danger: true, disabled: !!a.revoked_at, onSelect: () => revoke(a.id) },
            ]} /></td>
          </tr>)}
        </tbody>
      </table></div>

      {cert && <CertificateDialog lang={lang} onClose={() => setCert(null)} award={cert.award} month={month} direction={result.score_direction} company={companyName} logo={cert.logo} issuedAt={result.published_at} verifyUrl={cert.award.certificate_no ? verifyUrl(window.location.origin, cert.award.certificate_no) : null} />}

      {text && <div className="nq-rec-announce">
        <h4>{ar ? 'إعلان أفضل سائق' : 'Announce the best driver'}</h4>
        <p className="nq-msg-hint">{ar ? 'يصل كرسالة في صندوق السائقين. يمكنك الإرسال في أي وقت وأكثر من مرة.' : 'It arrives as a message in the drivers\' inbox. You can send it any time, more than once.'}
          {text.hidden ? (ar ? ' أحد الفائزين طلب عدم ذكر اسمه، لذلك لا يذكر النص أحداً، ويصله إشعار شخصي.' : ' A winner asked not to be named, so the text names nobody and that winner is told personally.') : ''}</p>
        <label>{ar ? 'المستلمون' : 'Send to'}
          <select value={audience} onChange={(e) => setAudience(e.target.value === 'winners' ? 'winners' : 'all')}>
            <option value="all">{ar ? 'جميع السائقين' : 'All drivers'}</option><option value="winners">{ar ? 'الفائزون فقط' : 'The winners only'}</option>
          </select></label>
        {audience === 'all' && <>
          <label>{ar ? 'العنوان' : 'Title'}<input value={text.title} dir="auto" onChange={(e) => setText({ ...text, title: e.target.value })} /></label>
          <label>{ar ? 'النص' : 'Text'}<textarea rows={8} value={text.body} dir="auto" onChange={(e) => setText({ ...text, body: e.target.value })} /></label>
        </>}
        <button type="button" className="primary" disabled={busy} onClick={announce}>{ar ? 'إرسال الإعلان' : 'Send the announcement'}</button>
      </div>}
    </>}
  </section>;
}
