// Company features of the driver app: one switch per feature. Used twice: in the "Add company" form (the switches are sent right
// after the company is made) and in the company's editor (its own Save button). Words and rules: companyFeaturesUi.ts.
import { useEffect, useState } from 'react';
import { FEATURE_KEYS, type Features, SCORE_PERIODS, type ScorePeriod, allOn, featureHides, featureName, featuresBody, featuresHelp, featuresSummary, readFeatures, readScorePeriod, sameFeatures, scorePeriodLabel, scorePeriodName, withFeature } from './companyFeaturesUi';
import './company-features.css';

type Lang = 'en' | 'ar';
type Request = (path: string, options?: RequestInit) => Promise<any>;

export function FeatureSwitches({ lang, value, onChange, disabled = false }: { lang: Lang; value: Features; onChange: (next: Features) => void; disabled?: boolean }) {
  return <div className="nq-cf-list">{FEATURE_KEYS.map(key => <label key={key} className={'nq-cf-item' + (value[key] ? ' is-on' : '')}>
    <input type="checkbox" checked={value[key]} disabled={disabled} onChange={e => onChange(withFeature(value, key, e.target.checked))}/>
    <span><strong>{featureName(key, lang)}</strong><small>{featureHides(key, lang)}</small></span>
  </label>)}</div>;
}

export function ScorePeriodChoice({ lang, value, onChange, disabled = false }: { lang: Lang; value: ScorePeriod; onChange: (next: ScorePeriod) => void; disabled?: boolean }) {
  return <label className="nq-cf-period">{scorePeriodLabel(lang)}
    <select value={value} disabled={disabled} onChange={e => onChange(readScorePeriod(e.target.value))}>
      {SCORE_PERIODS.map(period => <option key={period} value={period}>{scorePeriodName(period, lang)}</option>)}
    </select></label>;
}

export default function CompanyAppFeatures({ companyId, lang, request }: { companyId: number; lang: Lang; request: Request }) {
  const en = lang === 'en';
  const [saved, setSaved] = useState<Features | null>(null);
  const [draft, setDraft] = useState<Features>(allOn());
  const [savedPeriod, setSavedPeriod] = useState<ScorePeriod>('weekly');
  const [period, setPeriod] = useState<ScorePeriod>('weekly');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    let alive = true;
    setSaved(null); setNote(''); setError('');
    request(`/api/v1/companies/${companyId}/app-features`)
      .then(result => { if (!alive) return; const features = readFeatures(result.features); setSaved(features); setDraft(features);
        const chosen = readScorePeriod(result.score_period); setSavedPeriod(chosen); setPeriod(chosen); })
      .catch(reason => { if (alive) setError(String(reason)); });
    return () => { alive = false; };
  }, [companyId]);
  async function save() {
    setBusy(true); setNote(''); setError('');
    try {
      const result = await request(`/api/v1/companies/${companyId}/app-features`, { method: 'PUT', body: JSON.stringify(featuresBody(draft, period)) });
      const features = readFeatures(result.features); setSaved(features); setDraft(features);
      const chosen = readScorePeriod(result.score_period); setSavedPeriod(chosen); setPeriod(chosen);
      setNote(en ? 'App features saved. Drivers see the change within a few minutes.' : 'حُفظت ميزات التطبيق. يرى السائقون التغيير خلال دقائق.');
    } catch (reason) { setError(String(reason)); } finally { setBusy(false); }
  }
  const changed = saved !== null && (!sameFeatures(saved, draft) || period !== savedPeriod);
  return <section className="panel nq-cf" aria-label={en ? 'Driver app features' : 'ميزات تطبيق السائق'}>
    <div className="panel-heading"><div><h3>{en ? 'Driver app features' : 'ميزات تطبيق السائق'}</h3><p>{featuresHelp(lang)}</p></div></div>
    {saved === null && !error ? <p>{en ? 'Loading…' : 'جارٍ التحميل…'}</p> : saved !== null && <>
      <FeatureSwitches lang={lang} value={draft} onChange={setDraft} disabled={busy}/>
      <ScorePeriodChoice lang={lang} value={period} onChange={setPeriod} disabled={busy}/>
      <div className="nq-cf-footer"><span>{featuresSummary(draft, lang)}</span>
        <button type="button" className="primary" disabled={!changed || busy} onClick={save}>{busy ? (en ? 'Saving…' : 'جارٍ الحفظ…') : (en ? 'Save app features' : 'حفظ ميزات التطبيق')}</button></div>
    </>}
    {note && <p role="status" className="nq-cf-note">{note}</p>}
    {error && <p role="alert" className="nq-cf-error">{error}</p>}
  </section>;
}
