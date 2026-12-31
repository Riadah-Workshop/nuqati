import VehicleHandover from './VehicleHandover';
import VehicleEditPage, { type NewVehicle, type VehicleUpdate } from './VehicleEditPage';
import AppDownload from './AppDownload';
import CompanyEditPage, { type CompanyUpdate } from './CompanyEditPage';
import DriverEditPage, { type DriverDeviceSession, type DriverUpdate, type NewDriver } from './DriverEditPage';
import UserEditPage, { type UserUpdate } from './UserEditPage';
import GuidedTour, { markTourSeen, tourSeen } from './GuidedTour';
import RowMenu from './RowMenu';
import VehicleStatusCard from './VehicleStatusCard';
import { STATUS_COLOUR, VEHICLE_STATUSES, asksToActivateParked, readStatus, statusName } from './vehicleStatusUi';
import UsersAccess from './UsersAccess';
import type { NewUser } from './UserEditPage';
import { TwoStepPanel, TwoStepSignIn } from './TwoStep';
import LifecyclePrivacyAudit from './LifecyclePrivacyAudit';
import {FlexibleRagSettings,FlexibleRagReports} from './FlexibleRag';
import GeofenceReport from './GeofenceReport';
import ReportSubscriptions from './ReportSubscriptions';
import Messages from './Messages';
import Recognition from './Recognition';
import Billing from './Billing';
import BillingBanner from './BillingBanner';
import { lockedMessage } from './billingUi';
import ReportSuite, {type ReportId} from './ReportSuite';
import ConceptFleetReports, {type ConceptReportKind} from './ConceptFleetReports';
import HardwareDevices from './HardwareDevices';
import SmartOilEstimator from './SmartOilEstimator';
import ServiceRecords from './ServiceRecords';
import { sendPhoto } from './photoApi';
import { photoWords } from './photoUi';
import LiveFleetMap, { liveMapHasSatellite, type LiveReplayPoint, type LiveTrail } from './LiveFleetMap';
import { distanceKm, distanceText } from './liveTrackingUi';
import { MARKS, MARK_GROUPS, countByGroup, type MarkGroup } from './eventMarks';
import EventMark from './EventMark';
import { eventLabel as liveEventLabel, eventValueText as liveEventValue } from './tripDialogUi';
import LiveVehiclePanel from './LiveVehiclePanel';
import HistoryExplorer from './HistoryExplorer';
import VehicleTrips from './VehicleTrips';
import PassengerTrips from './PassengerTrips';
import AttendanceSheet from './AttendanceSheet';
import RolesAccess from './RolesAccess';
import EventRules from './EventRules';
import InVehicleAlerts from './InVehicleAlerts';
import TruckBans from './TruckBans';
import ClassTiles from './ClassTiles';
import ClassEventSwitches from './ClassEventSwitches';
import { isTruck, keepTab, tabText, tabsFor, type RuleTab } from './rulesByClassUi';
import ServiceReminders from './ServiceReminders';
import WorkshopTickets from './WorkshopTickets';
import OverviewInsights from './OverviewInsights';
import GeofenceImport from './GeofenceImport';
import RecognitionChallenges from './RecognitionChallenges';
import AppErrors from './AppErrors';
import { emptyPhonePeriod, periodProblem, phoneUseCounts, phoneUseInPeriod, phoneUseKindText, phoneUseText, quickPeriod, type PhonePeriod } from './phoneUseUi';
import { ZONE_KINDS, filterZones, kindColour, kindCounts, kindIcon, kindText, limitProblem, limitText, zoneColour, zoneKind, zoneKindText } from './geofenceZonesUi';
import { cleanName, nameProblem, passwordProblem, problemText, serverText } from './accountUi';
import { MyData } from './MyData';
import { SENSITIVITIES, matchPreset, presetValues, sensitivityText, toKmhs, typeOfClass, typeText } from './eventRulesUi';
import CompanyAppFeatures, { CompanyOwnSwitches, FeatureSwitches, ScorePeriodChoice } from './CompanyAppFeatures';
import WalletCardDesk from './WalletCardDesk';
import { conditionSummary, eventName } from './eventConditionsUi';
import './event-switches.css';
import AssignmentBoard from './AssignmentBoard';
import DrivingHours from './DrivingHours';
import Journeys from './Journeys';
import RoadSpeed from './RoadSpeed';
import VideoGallery from './VideoGallery';
import { sourceLabel } from './vehicleTripsUi';
import LiveVideo from './LiveVideo';
import VehicleChecks from './VehicleChecks';
import { APPEARANCE_KEY, appearanceLabel, lookOf, nextAppearance, readAppearance, type Appearance } from './appearanceUi';
import WalletSettings from './WalletSettings';
import { allOn as allFeaturesOn, featuresBody, featuresSummary, offKeys as featuresOff, type Features, type ScorePeriod } from './companyFeaturesUi';
import { VEHICLE_CLASSES, classCovers, classLabel, className as vehicleClassName, type VehicleClass } from './vehicleClasses';
import { ROLE_PAGES, can, viewOnly, type Permissions } from './accessUi';
import VehicleCleaning from './VehicleCleaning';
import SosAlerts from './SosAlerts';
import { bannerText, sortAlerts, type SosAlert } from './attendanceUi';
import { Fragment, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import TripDialog from './TripDialog';
import TripsTable from './TripsTable';
import { DEFAULT_SORT, canAddCompare, chronologicalIds, eventCountOf, neighbour, riyadhDate, sortTrips, type SortKey } from './tripDialogUi';
import GeofenceLocationsMap from './GeofenceLocationsMap';
import CertificateCheck from './CertificateCheck';
import { certificateNumberFromSearch } from './recognitionUi';
import GeofenceVisits from './GeofenceVisits';
import { accountAddedMessage, accountNameLabel, accountTypeHint, accountTypeLabel, accountTypeOf, addAccountLabel, countByType, countsText, createBody, isIndividual, siteRequired, type AccountType } from './accountTypeUi';
import { Activity, CarFront, Users, Route, Gauge, Wrench, Plus, Search, RefreshCw, ShieldCheck, LogOut, Building2, UserCog, Trash2, Shield, MapPin, Clock3, X, ChevronDown, Globe2, Compass, Pencil, Eye, EyeOff, Mail, UserX, Play, ChevronsLeft, ChevronsRight } from 'lucide-react';
import AccountMenu from './AccountMenu';
import InfoTip from './InfoTip';
import ChangeLog from './ChangeLog';
import { OverviewHero, VehicleUseCard } from './OverviewHero';
import { scopeForUser, setCompanyScope, storedCompany } from './companyScope';
import { canSendResetLink, canUnlock, mustChooseOwnPassword, resetSentText, unlockedText } from './accountHelpUi';

const API = import.meta.env.VITE_API_BASE_URL ?? '';
type Vehicle = {id:number; company_id:number; plate_number:string; make_model:string; year:number|null; door_number:string|null; odometer_km:number|null; assigned_driver_id?:number|null; vehicle_class:VehicleClass; status?:string};
const ADMIN_TABS=['companies','users','roles'] as const;   // the Super Admin's dashboard (20 December 2026)
type Driver = {id:number; company_id:number; full_name:string; phone:string; status:string; kind?:string; city?:string|null};
type Company = {id:number; name:string; account_type?:AccountType; country?:string};
// data-tour names of the six menu groups, in menu order; tourSteps.ts points at them.
const TOUR_NAV_GROUPS=['nav-home','nav-fleet','nav-safety','nav-maintenance','nav-reports','nav-admin'] as const;
// A role in words, for the account menu (the server's code is never shown raw).
const ROLE_WORDS:Record<string,{en:string;ar:string}>={super_admin:{en:'Super admin',ar:'مشرف عام'},company_admin:{en:'Company admin',ar:'مدير الشركة'},fleet_manager:{en:'Fleet manager',ar:'مدير الأسطول'},representative:{en:'Representative',ar:'مندوب'},workshop_staff:{en:'Workshop staff',ar:'فريق الورشة'}};
type Me = {id:number;email:string;full_name:string;role:string;company_id:number|null;is_root?:boolean;impersonated_by?:{id:number;full_name:string}|null;custom_role_id?:number|null;custom_role_name?:string|null;permissions?:Permissions|null;must_change_password?:boolean};
type LiveMotionFilter = 'all' | 'moving' | 'stationary' | 'offline';
type LiveSort = 'moving' | 'recent' | 'plate';
// "12 s", "4 min", "3 h", "2 d": how old a position is, short enough for a list row.
function liveAgeText(seconds:number|null,lang:'en'|'ar'){
  if(seconds==null||!Number.isFinite(seconds))return '—';
  const en=lang==='en';
  if(seconds<60)return `${Math.max(0,Math.round(seconds))} ${en?'s':'ث'}`;
  if(seconds<3600)return `${Math.round(seconds/60)} ${en?'min':'د'}`;
  if(seconds<86400)return `${Math.round(seconds/3600)} ${en?'h':'س'}`;
  return `${Math.round(seconds/86400)} ${en?'d':'ي'}`;
}
type LivePosition = {source?:'tracker'|'dashcam'|'phone';ignition?:boolean|null;vehicle_id:number;plate:string;vehicle_class?:VehicleClass;driver_name:string|null;driver_id:number|null;recorded_at:string|null;speed_kmh:number|null;age_seconds:number|null;state:string;trip_active:boolean;geofences:{id:string;name:string;status:string;speed_limit_kmh?:number|null}[];latitude:number|null;longitude:number|null;accuracy_m:number|null};

type OverviewSeries={key:string;label:string;color:string};
function OverviewBars({title,rows,series}:{title:string;rows:any[];series:OverviewSeries[]}){
 const max=Math.max(1,...rows.flatMap(r=>series.map(s=>Math.max(0,Number(r[s.key]||0)))));
 return <article className="nuqati-chart-card"><h3>{title}</h3><div className="nuqati-chart-legend">{series.map(s=><span key={s.key}><i style={{background:s.color}}/>{s.label}</span>)}</div><div className="nuqati-chart-bars">{rows.map((r,i)=><div key={r.date||i} className="nuqati-bar-column" title={`${r.date}: ${series.map(s=>`${s.label} ${Number(r[s.key]||0).toFixed(1)}`).join(' · ')}`}><div className="nuqati-bar-track">{series.map(s=><div key={s.key} style={{height:`${100*Math.max(0,Number(r[s.key]||0))/max}%`,background:s.color}}/>)}</div><small>{String(r.date||'').slice(5)}</small></div>)}</div></article>;
}



type OrganizedPageSection={id:string;en:string;ar:string};
function OrganizedPageHeader({lang,titleEn,titleAr,sections,active,onChange}:{
 lang:'en'|'ar';titleEn:string;titleAr:string;
 sections:OrganizedPageSection[];active:string;onChange:(section:string)=>void;
}){
 return <header className="nq-privacy-header nq-organized-header" dir={lang==='ar'?'rtl':'ltr'}>
   <nav className="nq-privacy-nav" aria-label={lang==='en'?`${titleEn} sections`:`أقسام ${titleAr}`}>
    {sections.map((section,index)=><button key={section.id} type="button" className={active===section.id?'is-active':''}
       aria-pressed={active===section.id} onClick={()=>onChange(section.id)}>
      <strong>{lang==='en'?section.en:section.ar}</strong>
    </button>)}
   </nav>
 </header>;
}

type DiagnosticRow={event_id:string;occurred_at:string;received_at:string;severity:string;category:string;code:string;detail:string;driver_name:string|null;plate_number:string|null};
function MobileDiagnostics({token,lang}:{token:string;lang:'en'|'ar'}){
 const [plate,setPlate]=useState('');const [driver,setDriver]=useState('');
 const [severity,setSeverity]=useState('');const [category,setCategory]=useState('');
 const [section,setSection]=useState<'all'|'gps'|'app'|'errors'>('all');
 const [rows,setRows]=useState<DiagnosticRow[]>([]);const [error,setError]=useState('');const [loading,setLoading]=useState(false);
 async function refresh(){setLoading(true);try{
  const q=new URLSearchParams({plate,driver,severity,category,limit:'300'});
  const r=await fetch(`${API}/api/v1/maintenance/mobile-diagnostics?${q}`,{headers:{Authorization:`Bearer ${token}`}});
  if(!r.ok)throw Error(`HTTP ${r.status}`);
  const result=await r.json();setRows(Array.isArray(result)?result:[]);setError('');
 }catch(e){setError(String(e));}finally{setLoading(false);}}
 useEffect(()=>{void refresh();const timer=window.setInterval(()=>void refresh(),30000);return()=>window.clearInterval(timer);},[token,plate,driver,severity,category]);
 const filteredRows=rows.filter(r=>section==='all'||
   (section==='gps'&&['GPS','TRIP'].includes(r.category.toUpperCase()))||
   (section==='app'&&['APP','SYNC','PERMISSION','OTHER'].includes(r.category.toUpperCase()))||
   (section==='errors'&&['ERROR','CRASH'].includes(r.severity.toUpperCase())));
 const clearFilters=()=>{setPlate('');setDriver('');setSeverity('');setCategory('');};
 const ar=lang==='ar';
 return <>
  <OrganizedPageHeader lang={lang}
   titleEn="App Diagnostics" titleAr="تشخيص التطبيق"
   active={section} onChange={value=>setSection(value as typeof section)}
   sections={[{id:'all',en:'All diagnostic events',ar:'جميع سجلات التشخيص'},
    {id:'gps',en:'GPS & trip detection',ar:'GPS واكتشاف الرحلات'},
    {id:'app',en:'App & synchronization',ar:'التطبيق والمزامنة'},
    {id:'errors',en:'Errors & crashes',ar:'الأخطاء وتعطل التطبيق'}]}/>
  <section className="panel nq-privacy-panel nq-organized-panel">
   <div className="panel-heading"><div><h3>{ar?'سجلات تشخيص التطبيق':'Mobile Diagnostics & GPS Trip Detection'}</h3>
    <p>{ar?'تحديث تلقائي كل 30 ثانية. تُرسل السجلات عند توفر اتصال بالإنترنت على الهاتف.':'Auto-refreshes every 30 seconds. Device events are uploaded when the phone has internet access.'}</p></div>
    <button type="button" className="refresh" disabled={loading} onClick={()=>void refresh()}><RefreshCw size={15}/>{loading?(ar?'جارٍ التحديث…':'Refreshing…'):(ar?'تحديث الآن':'Refresh now')}</button></div>
   <div className="entry-form nq-organized-filters">
    <label>{ar?'رقم اللوحة':'Plate'}<input type="search" value={plate} onChange={e=>setPlate(e.target.value)} placeholder={ar?'ابحث برقم اللوحة':'Filter by plate'}/></label>
    <label>{ar?'السائق':'Driver'}<input type="search" value={driver} onChange={e=>setDriver(e.target.value)} placeholder={ar?'ابحث باسم السائق':'Filter by driver'}/></label>
    <label>{ar?'مستوى الخطورة':'Severity'}<select value={severity} onChange={e=>setSeverity(e.target.value)}>
      {['','INFO','WARNING','ERROR','CRASH'].map(x=><option key={x} value={x}>{x||(ar?'جميع المستويات':'All severities')}</option>)}</select></label>
    <label>{ar?'الفئة':'Category'}<select value={category} onChange={e=>setCategory(e.target.value)}>
      {['','GPS','TRIP','APP','SYNC','PERMISSION','OTHER'].map(x=><option key={x} value={x}>{x||(ar?'جميع الفئات':'All categories')}</option>)}</select></label>
    <button type="button" className="refresh" onClick={clearFilters}>{ar?'مسح الفلاتر':'Clear filters'}</button>
   </div>
   {error&&<div className="notice" role="alert">{ar?'تعذر تحميل سجلات التشخيص: ':'Could not load diagnostics: '}{error}</div>}
   <div className="nq-organized-meta" role="status"><span><strong>{filteredRows.length}</strong> {ar?'سجل معروض':'matching events'}</span>
    <span>{ar?'آخر 300 سجل كحد أقصى':'Latest 300 events maximum'}</span></div>
   <div className="table-wrap"><table><thead><tr>
    {(ar?['الوقت','اللوحة','السائق','الخطورة','الفئة','الرمز','التفاصيل']:['Time','Plate','Driver','Severity','Category','Code','Details']).map(h=><th key={h}>{h}</th>)}
   </tr></thead><tbody>{filteredRows.map(r=><tr key={r.event_id}>
    <td>{new Date(r.occurred_at).toLocaleString(ar?'ar-SA':'en-GB')}</td><td>{r.plate_number||'—'}</td><td>{r.driver_name||'—'}</td>
    <td><span className={`nq-diagnostic-level nq-diagnostic-${r.severity.toLowerCase()}`}>{r.severity}</span></td>
    <td>{r.category}</td><td>{r.code}</td><td className="nq-diagnostic-detail">{r.detail||'—'}</td>
   </tr>)}</tbody></table>
   {!filteredRows.length&&!loading&&!error&&<div className="nq-selection-empty">{ar?'لا توجد سجلات مطابقة لهذا القسم والفلاتر.':'No diagnostics match this section and its filters.'}</div>}</div>
  </section>
 </>;
}

// Choosing another company starts the dashboard again from empty (a new key), so nothing loaded for the previous company can stay on
// screen. The signed-in user and the open page are kept.
export default function App() {
  const [epoch,setEpoch]=useState(0);
  const kept=useRef<Me|null>(null);
  return <Dashboard key={epoch} initialMe={kept.current} onCompanyChanged={user=>{kept.current=user;setEpoch(e=>e+1);}}/>;
}

function Dashboard({initialMe,onCompanyChanged}:{initialMe:Me|null;onCompanyChanged:(user:Me)=>void}) {
  const [lang,setLang]=useState<'en'|'ar'>(()=>localStorage.getItem('nuqati_lang')==='en'?'en':'ar');
  const [branding,setBranding]=useState<{logo_data:string;labels:Record<string,Record<string,string>>}>({logo_data:'',labels:{}});
  const [defaults,setDefaults]=useState<Record<string,Record<string,string>>>({});
  const [inviteToken]=useState(()=>new URLSearchParams(window.location.search).get('invite')||'');
  const [invitePassword,setInvitePassword]=useState('');
  const [inviteStatus,setInviteStatus]=useState('');
  const label=(key:string,en:string,ar:string)=>(lang==='en'?((branding.labels[key]?.en && !/[\u0600-\u06FF]/.test(branding.labels[key].en))?branding.labels[key].en:en):(branding.labels[key]?.ar||defaults[key]?.ar||ar));
  const logo=branding.logo_data||'/solutions-logo.png';
  useEffect(()=>{fetch(`${API}/api/v1/public/branding`).then(r=>r.json()).then(setBranding).catch(()=>{});fetch(`${API}/api/v1/public/label-defaults`).then(r=>r.json()).then(setDefaults).catch(()=>{});},[]);
  useEffect(()=>{document.documentElement.lang=lang;document.documentElement.dir=lang==='ar'?'rtl':'ltr';},[lang]);
  // Appearance: the current dark style, Day, or Auto with the device's own light and dark (appearanceUi.ts, appearance.css).
  const [appearance,setAppearance]=useState<Appearance>(()=>{try{return readAppearance(localStorage.getItem(APPEARANCE_KEY));}catch{return 'current';}});
  useEffect(()=>{
    const device=typeof window.matchMedia==='function'?window.matchMedia('(prefers-color-scheme: light)'):null;
    const apply=()=>{document.documentElement.dataset.nqAppearance=lookOf(appearance,Boolean(device&&device.matches));};
    apply();
    if(appearance!=='auto'||!device)return;
    device.addEventListener('change',apply);
    return ()=>device.removeEventListener('change',apply);
  },[appearance]);
  function chooseAppearance(next:Appearance){setAppearance(next);try{localStorage.setItem(APPEARANCE_KEY,next);}catch{/* a browser that keeps nothing still changes for this visit */}}
  function switchLang(next:'en'|'ar'){setLang(next);localStorage.setItem('nuqati_lang',next);document.documentElement.lang=next;document.documentElement.dir=next==='ar'?'rtl':'ltr';}
  async function acceptInvite(e:React.FormEvent){e.preventDefault();const weak=passwordProblem(invitePassword);if(weak){setInviteStatus(problemText(weak,lang));return;}try{const r=await fetch(`${API}/api/v1/invitations/accept`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:inviteToken,password:invitePassword})});const d=await r.json();if(!r.ok)throw Error(d.detail||'Activation failed');setInviteStatus('Account activated. Return to the login page.');setInvitePassword('');}catch(err){setInviteStatus(String(err));}}
  async function resendInvite(id:number){try{await request(`/api/v1/invitations/${id}/resend`,{method:'POST'});setMessage('Invitation resent.');}catch(err){setMessage(String(err));}}
  async function saveBranding(){try{await request('/api/v1/admin/branding',{method:'PUT',body:JSON.stringify(branding)});setMessage('Branding saved.');}catch(err){setMessage(String(err));}}
  async function chooseLogo(file:File|undefined){if(!file)return;if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>220000){setMessage('Choose PNG, JPEG or WebP under 220 KB');return;}const reader=new FileReader();reader.onload=()=>setBranding(b=>({...b,logo_data:String(reader.result)}));reader.readAsDataURL(file);}
  const [token,setToken]=useState(()=>sessionStorage.getItem('nuqati_token')||'');
  const [me,setMe]=useState<Me|null>(initialMe);
  // The company scope of every request is set the moment the user is known, before anything is loaded for them (companyScope.ts).
  function adoptUser(user:Me){scopeForUser(user);setMe(user);}
  // "Keep me signed in": the server keeps an HttpOnly cookie (up to 30 days, ends after 7 days without use, on sign-out, on a
  // password change or a reset). Opening the dashboard trades it for a new access token, so no password is needed meanwhile.
  const [keepSignedIn,setKeepSignedIn]=useState(()=>{try{return localStorage.getItem('nuqati.keep')!=='0';}catch{return true;}});
  const [restoring,setRestoring]=useState(()=>!sessionStorage.getItem('nuqati_token'));
  async function resumeKeptSession():Promise<string|null>{
    try{
      const r=await fetch(`${API}/api/v1/auth/web/refresh`,{method:'POST',credentials:'same-origin',headers:{'X-Nuqati-Web':'1'}});
      if(!r.ok)return null;
      const data=await r.json();
      // the kept session is the Super Admin's own: a "signed in as another user" session that ran out ends here
      sessionStorage.removeItem('nuqati_admin_token');
      sessionStorage.setItem('nuqati_token',data.access_token);setToken(data.access_token);adoptUser(data.user);
      return data.access_token as string;
    }catch{return null;}
  }
  useEffect(()=>{if(!restoring)return;void resumeKeptSession().finally(()=>setRestoring(false));},[]);
  // First-login tour: opens once per user and browser, right after the first sign-in; “Tour” in the account menu replays it.
  const [tourOpen,setTourOpen]=useState(false);
  // The side menu folds to a strip of icons (more room for maps and tables); the choice is kept on this computer.
  const [navFolded,setNavFolded]=useState(()=>{try{return localStorage.getItem('nuqati.nav-folded')==='1';}catch{return false;}});
  function toggleNav(){setNavFolded(v=>{try{localStorage.setItem('nuqati.nav-folded',v?'0':'1');}catch{/* private browsing: the choice lasts until the page is closed */}return !v;});}
  useEffect(()=>{
    if(!me||tourSeen(me.id))return;
    const timer=window.setTimeout(()=>setTourOpen(true),800);
    return()=>window.clearTimeout(timer);
  },[me?.id]);
  // The tour opens the page each step talks about, but only a page this person has in the menu (role, custom role, plan); when
  // it ends, the page the person was on comes back.
  const tourStartTab=useRef<string|null>(null);
  function tourOpenPage(page:string){
    if(tourStartTab.current===null)tourStartTab.current=tab;
    if(document.querySelector(`[data-nav="${page}"]`))setTab(page as typeof tab);
  }
  function closeTour(){if(me)markTourSeen(me.id);setTourOpen(false);if(tourStartTab.current!==null){setTab(tourStartTab.current as typeof tab);tourStartTab.current=null;}}
  const [email,setEmail]=useState(''); const [password,setPassword]=useState('');
  const [loginError,setLoginError]=useState('');
  const [showLoginPassword,setShowLoginPassword]=useState(false);
  const [signingIn,setSigningIn]=useState(false);
  // Two-step sign-in: set after a right password when the account (or its role) needs a code or must set it up first.
  const [mfaChallenge,setMfaChallenge]=useState<{kind:'code'|'setup';token:string}|null>(null);
  const [resetToken]=useState(()=>new URLSearchParams(window.location.search).get('reset')||'');
  const [verifyEmailToken]=useState(()=>new URLSearchParams(window.location.search).get('confirm_email')||'');
  // E-mail link tokens are read once into state above, then removed from the address bar so they do not stay in history or screenshots.
  useEffect(()=>{try{const u=new URL(window.location.href);let changed=false;for(const k of ['invite','reset','confirm_email']){if(u.searchParams.has(k)){u.searchParams.delete(k);changed=true;}}if(changed)window.history.replaceState(null,'',u.pathname+u.search+u.hash);}catch{/* History API unavailable */}},[]);
  const [recoveryEmail,setRecoveryEmail]=useState('');
  const [recoveryPassword,setRecoveryPassword]=useState('');
  const [recoveryConfirm,setRecoveryConfirm]=useState('');
  const [recoveryStatus,setRecoveryStatus]=useState('');
  const [showRecovery,setShowRecovery]=useState(false);
  const [accountPassword,setAccountPassword]=useState({current:'',next:'',confirm:''});
  const [accountNewEmail,setAccountNewEmail]=useState('');
  const [accountEmailPassword,setAccountEmailPassword]=useState('');
  const [accountStatus,setAccountStatus]=useState('');
  const [accountName,setAccountName]=useState('');
  async function recoveryPost(path:string,body:unknown){
    const res=await fetch(`${API}${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data=await res.json().catch(()=>({}));
    if(!res.ok)throw new Error(data.detail||'Request failed');
    return data;
  }
  async function requestRecovery(e:React.FormEvent){e.preventDefault();setRecoveryStatus('');try{
    const result=await recoveryPost('/api/v1/auth/password-reset/request',{email:recoveryEmail});
    setRecoveryStatus(result.message||'If an account exists, we sent a reset link.');
  }catch(e){setRecoveryStatus(String(e));}}
  async function completeRecovery(e:React.FormEvent){e.preventDefault();
    const weak=passwordProblem(recoveryPassword,'',recoveryConfirm);if(weak){setRecoveryStatus(problemText(weak,lang));return;}
    try{await recoveryPost('/api/v1/auth/password-reset/confirm',{token:resetToken,new_password:recoveryPassword});
      setRecoveryStatus(lang==='en'?'Password updated. Return to login. We emailed you a notice of the change.':'تم تحديث كلمة المرور. عد إلى تسجيل الدخول. أرسلنا إليك إشعاراً بالتغيير.');setRecoveryPassword('');setRecoveryConfirm('');
    }catch(e){setRecoveryStatus(serverText(String(e),lang));}}
  async function completeEmailVerification(){setRecoveryStatus('');try{
    await recoveryPost('/api/v1/auth/email-change/confirm',{token:verifyEmailToken});
    sessionStorage.removeItem('nuqati_token');setToken('');setMe(null);
    setRecoveryStatus('Email verified. Sign in again using the new email address.');
  }catch(e){setRecoveryStatus(String(e));}}
  async function updateOwnPassword(e:React.FormEvent){e.preventDefault();setAccountStatus('');
    const weak=passwordProblem(accountPassword.next,me?.email||'',accountPassword.confirm);if(weak){setAccountStatus(problemText(weak,lang));return;}
    try{await request('/api/v1/account/password',{method:'POST',body:JSON.stringify({current_password:accountPassword.current,new_password:accountPassword.next})});
      setAccountPassword({current:'',next:'',confirm:''});signOut();setLoginError(lang==='en'?'Password changed and every session signed out. Sign in with your new password.':'تم تغيير كلمة المرور وتسجيل الخروج من كل الجلسات. سجّل الدخول بكلمة المرور الجديدة.');
    }catch(e){setAccountStatus(serverText(String(e),lang));}}
  // The name the account is shown by (PATCH /api/v1/account/profile). A driver's name belongs to the company's driver record.
  async function updateOwnName(e:React.FormEvent){e.preventDefault();setAccountStatus('');
    if(nameProblem(accountName)){setAccountStatus(lang==='en'?'Enter your name (2 to 160 characters).':'اكتب اسمك (من 2 إلى 160 حرفاً).');return;}
    try{const user=await request('/api/v1/account/profile',{method:'PATCH',body:JSON.stringify({full_name:cleanName(accountName)})});
      if(me)setMe({...me,full_name:user.full_name});setAccountName('');setAccountStatus(lang==='en'?'Name saved.':'تم حفظ الاسم.');
    }catch(e){setAccountStatus(serverText(String(e),lang));}}
  async function updateOwnEmail(e:React.FormEvent){e.preventDefault();setAccountStatus('');
    try{await request('/api/v1/account/email/request',{method:'POST',body:JSON.stringify({current_password:accountEmailPassword,new_email:accountNewEmail})});
      setAccountEmailPassword('');setAccountStatus(lang==='en'?'Confirmation link sent to the new email address. Your current address will be told when the change is made.':'تم إرسال رابط التأكيد إلى البريد الجديد. سيصل إشعار إلى بريدك الحالي عند إتمام التغيير.');
    }catch(e){setAccountStatus(serverText(String(e),lang));}}

  const [users,setUsers]=useState<(Me&{is_active:boolean})[]>([]);
  const [editingUserId,setEditingUserId]=useState<number|null>(null);
  const [creatingUser,setCreatingUser]=useState(false);

  const [activeCompany,setActiveCompany]=useState(()=>initialMe?.role==='super_admin'?storedCompany(initialMe.id):'');
  const activeCompanyId=me?.role==='super_admin'?activeCompany:String(me?.company_id||'');
  function chooseActiveCompany(companyId:string){
    if(me?.role!=='super_admin'||companyId===activeCompany)return;
    try{localStorage.setItem(`nuqati.company-context.${me.id}`,companyId);}catch{/* Storage unavailable */}
    // From this moment every request names the new company (or none), and the dashboard starts again from empty.
    setCompanyScope(companyId||'none');
    setActiveCompany(companyId);
    onCompanyChanged(me);
  }
  useEffect(()=>{
    if(!me){setActiveCompany('');return;}
    if(me.role==='super_admin'){
      try{setActiveCompany(localStorage.getItem(`nuqati.company-context.${me.id}`)||'');}
      catch{setActiveCompany('');}
    }else setActiveCompany(String(me.company_id||''));
  },[me?.id,me?.role,me?.company_id]);
  async function signIn(e:React.FormEvent){e.preventDefault();if(signingIn)return;setSigningIn(true);try{
    try{localStorage.setItem('nuqati.keep',keepSignedIn?'1':'0');}catch{/* Storage unavailable */}
    const r=await fetch(`${API}/api/v1/auth/login`,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password,remember:keepSignedIn})});
    const data=await r.json();if(!r.ok)throw new Error(data.detail||'Login failed');
    if(data.mfa_required||data.mfa_setup_required){setMfaChallenge({kind:data.mfa_required?'code':'setup',token:data.mfa_token});setPassword('');setLoginError('');return;}
    finishSignIn(data);
  }catch(err){setLoginError(String(err));}finally{setSigningIn(false);}}
  function finishSignIn(data:{access_token:string;user:Me}){
    sessionStorage.setItem('nuqati_token',data.access_token);setToken(data.access_token);adoptUser(data.user);setPassword('');setLoginError('');setMfaChallenge(null);
  }
  function signOut(){sessionStorage.removeItem('nuqati_token');sessionStorage.removeItem('nuqati_admin_token');try{sessionStorage.removeItem('nuqati.tab');}catch{/* nothing to clear */}setCompanyScope(null);setToken('');setMe(null);setCompanies([]);setDrivers([]);setVehicles([]);}
  // Log out button: clear the local session first, then tell the server so the token stops working (best effort).
  // Sign in as a company's user (Super Admin only; backend/app/impersonation.py): 30 minutes, with a written reason, recorded under
  // the Super Admin's name. The Super Admin's own token waits in this tab; the page is loaded again so that nothing of one account
  // stays on screen for the other.
  async function signInAsUser(u:{id:number;full_name:string}){
    const reason=window.prompt(lang==='en'?`Sign in as ${u.full_name} for 30 minutes?\n\nEverything you do is recorded under YOUR name. Their password, e-mail, two-step sign-in and other users cannot be changed.\n\nWrite the reason (it is recorded):`:`تسجيل الدخول باسم ${u.full_name} لمدة ٣٠ دقيقة؟\n\nكل ما تفعله يُسجَّل باسمك أنت. لا يمكن تغيير كلمة المرور أو البريد أو التحقق بخطوتين أو المستخدمين الآخرين.\n\nاكتب السبب (يُسجَّل):`,'');
    if(reason===null)return;
    try{
      const data=await request('/api/v1/admin/impersonate',{method:'POST',body:JSON.stringify({user_id:u.id,reason})});
      sessionStorage.setItem('nuqati_admin_token',token);sessionStorage.setItem('nuqati_token',data.access_token);
      try{sessionStorage.setItem('nuqati.tab','overview');}catch{/* the first page is the default anyway */}
      window.location.reload();
    }catch(e){setMessage(String(e));}
  }
  async function returnToOwnAccount(){
    const own=sessionStorage.getItem('nuqati_admin_token');
    try{await fetch(`${API}/api/v1/admin/impersonate/stop`,{method:'POST',headers:{Authorization:`Bearer ${token}`}});}catch{/* it ends by itself after 30 minutes */}
    sessionStorage.removeItem('nuqati_admin_token');
    if(own)sessionStorage.setItem('nuqati_token',own);else sessionStorage.removeItem('nuqati_token');
    try{sessionStorage.setItem('nuqati.tab','users');}catch{/* not remembered */}
    window.location.reload();
  }
  // Signing out while signed in as someone else signs the Super Admin out: that ends both sessions on the server.
  function logout(){const t=sessionStorage.getItem('nuqati_admin_token')||token;signOut();if(t){fetch(`${API}/api/v1/auth/logout`,{method:'POST',credentials:'same-origin',headers:{Authorization:`Bearer ${t}`}}).catch(()=>{/* the local session is already cleared */});}}

  const [tab,setTab] = useState<'overview'|'vehicles'|'drivers'|'maintenance'|'mobile-diagnostics'|'companies'|'users'|'reports'|'settings'|'privacy-audit'|'safety'|'configuration'|'assistance'|'trips'|'live-tracking'|'live-video'|'video-gallery'|'historical-tracking'|'passenger-trips'|'attendance'|'sos-alerts'|'passengers'|'documents'|'vehicle-cleaning'|'roles'|'my-account'|'handover'|'messages'|'recognition'|'billing'|'change-log'|'assignment-board'|'driving-hours'|'journeys'|'road-speed'>(()=>{try{return (sessionStorage.getItem('nuqati.tab') as any)||'overview';}catch{return 'overview';}});
  useEffect(()=>{try{sessionStorage.setItem('nuqati.tab',tab);}catch{/* the page is simply not remembered */}},[tab]);
  const [companies,setCompanies] = useState<Company[]>([]);
  // bumped when the server says a company's changes are paused (402) or the Subscription page changed something, so the banner asks again
  const [billingTick,setBillingTick] = useState(0);
  // The account the screens are about (a person has no sites or departments, so some fields are left out for them).
  const activeAccount=companies.find(c=>String(c.id)===activeCompanyId);
  // the company's country (set by the Super Admin) and its cities: the City of each driver in the drivers list (20 December 2026)
  const [companyPlace,setCompanyPlace]=useState<{company_id:number;country_en:string;country_ar:string;cities:{code:string;en:string;ar:string}[]}|null>(null);
  useEffect(()=>{
    if((tab!=='drivers'&&tab!=='passengers')||!activeCompanyId){return;}
    let alive=true;
    request(`/api/v1/fleet/company-place?company_id=${activeCompanyId}`).then(d=>{if(alive)setCompanyPlace(d as typeof companyPlace);}).catch(()=>{if(alive)setCompanyPlace(null);});
    return ()=>{alive=false;};
  },[tab,activeCompanyId]);
  const canSetCity=me?.role==='super_admin'||me?.role==='company_admin';
  useEffect(()=>{
    if(me?.role==='super_admin'&&activeCompany&&companies.length&&!companies.some(c=>String(c.id)===activeCompany)){
      chooseActiveCompany('');
    }
  },[activeCompany,companies,me?.id,me?.role]);
  const [vehicles,setVehicles] = useState<Vehicle[]>([]);
  // Vehicle single-page editor state; retained alongside Company and Driver editors.
  const [editingVehicleId,setEditingVehicleId] = useState<number|null>(null);
  const [creatingVehicle,setCreatingVehicle] = useState(false);
  const [vehicleSaving,setVehicleSaving] = useState(false);
  const [drivers,setDrivers] = useState<Driver[]>([]);
  const [editingDriver,setEditingDriver]=useState<number|null>(null);
  const [creatingDriver,setCreatingDriver]=useState(false);
  const [driverEditorLoading,setDriverEditorLoading]=useState(false);
  const [driverDetails,setDriverDetails]=useState<Record<string,{id_number:string;site_name:string;vehicle_id:number|null;kind?:string}>>({});
  const [driverLogins,setDriverLogins]=useState<Record<string,string>>({});
  const [driverSession,setDriverSession]=useState<DriverDeviceSession|null>(null);
  async function loadDriverExtras(){
    try{const [details,acks]=await Promise.all([request('/api/v1/drivers/details'),request('/api/v1/drivers/login-acknowledgments')]);setDriverDetails(details.drivers||{});setDriverLogins(acks.last_logins||{});}catch(err){setMessage(String(err));}
  }
  async function beginDriverEdit(d:Driver){
    setCreatingDriver(false);setTab(d.kind==='passenger'?'passengers':'drivers');setDriverEditorLoading(true);setMessage('');setEditingDriver(d.id);setDriverSession(null);
    if(me?.role==='super_admin'||me?.role==='company_admin')void loadDriverSession(d.id);
    try{
      // Refresh identity, site and assignment from backend rather than relying on stale list metadata.
      const [details,acks]=await Promise.all([request('/api/v1/drivers/details'),request('/api/v1/drivers/login-acknowledgments')]);
      setDriverDetails(details.drivers||{});setDriverLogins(acks.last_logins||{});
      if(!details.drivers?.[String(d.id)])throw Error('Driver details not found');
    }catch(err){setEditingDriver(null);setMessage(String(err));}finally{setDriverEditorLoading(false);}
  }
  async function loadDriverSession(id:number){
    try{setDriverSession(await request(`/api/v1/drivers/${id}/device-session`));}catch(err){setDriverSession(null);setMessage(String(err));}
  }
  async function releaseDriverDevice(){
    if(editingDriver===null)throw Error('No driver selected');
    await request(`/api/v1/drivers/${editingDriver}/release-device-session`,{method:'POST'});
    await loadDriverSession(editingDriver);
  }
  async function resetDriverPassword(options:{newPassword?:string;releaseDevice:boolean}){
    if(editingDriver===null)throw Error('No driver selected');
    const result=await request(`/api/v1/drivers/${editingDriver}/reset-password`,{method:'POST',body:JSON.stringify({...(options.newPassword?{new_password:options.newPassword}:{}),release_device:options.releaseDevice})});
    await loadDriverSession(editingDriver);
    return result;
  }
  async function unlockDriverSignIn():Promise<number>{
    if(editingDriver===null)throw Error('No driver selected');
    const result=await request(`/api/v1/drivers/${editingDriver}/unlock-sign-in`,{method:'POST'});
    return Number(result.cleared)||0;
  }
  async function saveDriverEdit(changes:DriverUpdate){
    if(editingDriver===null)return;
    // a company admin changes only the city (20 December 2026); everything else is the Super Admin's
    if(me?.role!=='super_admin'){if(changes.city!==undefined)await request(`/api/v1/drivers/${editingDriver}/city`,{method:'PUT',body:JSON.stringify({city:changes.city||null})});}
    else await request(`/api/v1/drivers/${editingDriver}`,{method:'PATCH',body:JSON.stringify(changes)});
    setEditingDriver(null);await load();await loadDriverExtras();
    setMessage(lang==='en'?'All driver changes saved successfully.':'تم حفظ جميع تعديلات السائق بنجاح.');
  }
  // Adding a driver opens the same page that edits one, with nothing filled in (src/DriverEditPage.tsx, rules in src/driverFormUi.ts).
  function beginDriverCreate(){
    if(!Number(me?.role==='super_admin'?activeCompanyId:me?.company_id)){setMessage(lang==='en'?'Select a company in the top bar first':'اختر شركة من الشريط العلوي أولاً');return;}
    setEditingDriver(null);setCreatingDriver(true);setTab(tab==='passengers'?'passengers':'drivers');setMessage('');
  }
  // The photo chosen on the add page is sent once the driver or vehicle exists. If it cannot be saved the record is still added and the
  // message says so, because adding it again would create a second record.
  async function sendNewPhoto(kind:'drivers'|'vehicles',ownerId:unknown,photo:Blob|null|undefined):Promise<string>{
    if(!photo||!token||typeof ownerId!=='number')return '';
    try{await sendPhoto(API,token,kind,ownerId,photo,photoWords(kind,lang,false).couldNotSave);return '';}
    catch(err){return ' '+(lang==='en'?'The photo was NOT saved: ':'لم تُحفظ الصورة: ')+(err instanceof Error?err.message:'')+' '+(lang==='en'?'Open it and add the photo again.':'افتح السجل وأضف الصورة مرة أخرى.');}
  }
  async function createDriverFromEditor(driver:NewDriver,photo?:Blob|null){
    const created=await request('/api/v1/drivers/onboard',{method:'POST',body:JSON.stringify(driver)});
    const photoNote=await sendNewPhoto('drivers',created?.driver_id,photo);
    setCreatingDriver(false);await load();await loadDriverExtras();
    setMessage((driver.kind==='passenger'
      ?(lang==='en'?'Passenger account created. Share the private temporary password securely. No vehicle is linked.':'تم إنشاء حساب الراكب. سلّم كلمة المرور المؤقتة الخاصة بشكل آمن. لا تُربط به مركبة.')
      :driver.vehicle_id!==null
      ?(lang==='en'?'Driver account and vehicle link created. Share the private temporary password securely.':'تم إنشاء حساب السائق وربطه بالمركبة. سلّم كلمة المرور المؤقتة الخاصة بشكل آمن.')
      :(lang==='en'?'Driver account created without a vehicle. Driver will select a company plate in My Vehicle after login.':'تم إنشاء حساب السائق بدون مركبة. سيختار السائق لوحة الشركة من التطبيق بعد الدخول.'))+photoNote);
  }

  // The manager's switch between driver and passenger. A passenger stays one until a manager makes him a driver here.
  const canSwitchKind=me?['super_admin','company_admin','fleet_manager'].includes(me.role):false;
  async function switchDriverKind(d:Driver){
    const to=d.kind==='passenger'?'driver':'passenger';
    const question=to==='passenger'
      ?(lang==='en'?`Make ${d.full_name} a passenger? His vehicle is unlinked and the app shows him the passenger page only.`:`تحويل ${d.full_name} إلى راكب؟ يُفك ربط مركبته ويعرض له التطبيق صفحة الراكب فقط.`)
      :(lang==='en'?`Make ${d.full_name} a driver? He can then be linked to a vehicle and the app records his trips.`:`تحويل ${d.full_name} إلى سائق؟ يمكن بعدها ربطه بمركبة ويسجل التطبيق رحلاته.`);
    if(!window.confirm(question))return;
    try{
      await request(`/api/v1/drivers/${d.id}/kind`,{method:'PUT',body:JSON.stringify({kind:to})});
      await load();await loadDriverExtras();
      setMessage(to==='passenger'?(lang==='en'?`${d.full_name} is now a passenger.`:`أصبح ${d.full_name} راكباً.`):(lang==='en'?`${d.full_name} is now a driver. Link a vehicle when ready.`:`أصبح ${d.full_name} سائقاً. اربط مركبة عند الجاهزية.`));
    }catch(e){setMessage(String(e));}
  }

  const [listSearch,setListSearch]=useState('');
  const [listCompany,setListCompany]=useState('all');
  const [listStatus,setListStatus]=useState('all');
  // Selection-first UI: no table rows on initial navigation, without changing API permissions.
  const [companyViewId,setCompanyViewId]=useState('');
  const [usersViewCompany,setUsersViewCompany]=useState('');
  // Super Admins: the platform accounts (root, Super Admins, workshop staff) belong to no company, so they have their own view.
  const [vehicleViewCompany,setVehicleViewCompany]=useState('');
  const [vehicleViewSearch,setVehicleViewSearch]=useState('');
  const [vehicleViewStatus,setVehicleViewStatus]=useState('all');
  const [vehicleViewClass,setVehicleViewClass]=useState('all');
  const [vehicleViewState,setVehicleViewState]=useState('all');   // the vehicle's status (December 2026)
  const [driverViewCompany,setDriverViewCompany]=useState('');
  const [driverViewSearch,setDriverViewSearch]=useState('');
  const [driverViewStatus,setDriverViewStatus]=useState('all');
  const [configCompany,setConfigCompany]=useState('');
  const [configSection,setConfigSection]=useState('');
  const [assistanceSection,setAssistanceSection]=useState<'requests'|'wallet'|'contacts'>('requests');
  // The odometer pages live inside Maintenance Alerts: three of its sections show them.
  const [maintenanceSection,setMaintenanceSection]=useState<'reminders'|'alerts'|'schedule'|'history'|'oil'|'service-records'|'odometer-current'|'odometer-history'|'odometer-record'>('reminders');
  const maintenanceGroup=maintenanceSection==='reminders'||maintenanceSection==='alerts'||maintenanceSection==='schedule'?'reminders':maintenanceSection.startsWith('odometer-')?'odometers':maintenanceSection==='oil'?'oil':'records';
  const odometerSection=maintenanceSection==='odometer-current'?'current':maintenanceSection==='odometer-history'?'history':maintenanceSection==='odometer-record'?'record':null;
  const [maintenanceSearch,setMaintenanceSearch]=useState('');
  const [maintenanceStatus,setMaintenanceStatus]=useState('all');
  useLayoutEffect(()=>{
    if(tab==='companies'){setExpandedCompany(null);}
    if(tab==='vehicles'){setVehicleViewSearch('');setVehicleViewStatus('all');}
    if(tab==='drivers'||tab==='passengers'){setDriverViewSearch('');setDriverViewStatus('all');}
    if(tab==='assistance'){setAssistSearch('');setAssistStatus('all');setAssistFrom('');setAssistTo('');}
    if(tab==='configuration'){setConfigSection('');setScorePolicy(null);setPolicyAcks([]);setEventConditions([]);}
  },[tab,me?.id]);
  const [inlineEdit,setInlineEdit]=useState<{kind:'users'|'companies'|'drivers'|'vehicles';id:number;field:string;value:string}|null>(null);
  const [overviewDays,setOverviewDays]=useState(7);
  const todayOverview=()=>new Date().toISOString().slice(0,10);
  const [overviewFrom,setOverviewFrom]=useState(()=>{const d=new Date();d.setUTCDate(d.getUTCDate()-6);return d.toISOString().slice(0,10)});
  const [overviewTo,setOverviewTo]=useState(todayOverview);
  const [overviewFromTime,setOverviewFromTime]=useState('00:00');
  const [overviewToTime,setOverviewToTime]=useState('23:59');
  const [overviewApplied,setOverviewApplied]=useState({from:overviewFrom,to:overviewTo,fromTime:'00:00',toTime:'23:59'});
  const [overviewCustomize,setOverviewCustomize]=useState(false);
  const overviewWidgetOptions=[
    {id:'kpis',en:'Fleet KPI cards',ar:'مؤشرات الأسطول'},
    {id:'distance',en:'Daily distance',ar:'المسافة اليومية'},
    {id:'violations',en:'Driving violations',ar:'مخالفات القيادة'},
    {id:'vehicleUse',en:'Vehicle use (idle and busiest)',ar:'استخدام المركبات (المتوقفة والأكثر استخداماً)'},
    {id:'insights',en:'Fleet insights',ar:'ملخص الأسطول'},
  ];
  const [overviewVisible,setOverviewVisible]=useState<Record<string,boolean>>({});
  useEffect(()=>{if(!me)return;try{setOverviewVisible(JSON.parse(localStorage.getItem(`nuqati_overview_widgets_${me.id}`)||'{}'));}catch{setOverviewVisible({});}},[me?.id]);
  function setOverviewWidget(id:string,enabled:boolean){setOverviewVisible(old=>{const next={...old,[id]:enabled};if(me)localStorage.setItem(`nuqati_overview_widgets_${me.id}`,JSON.stringify(next));return next;});}
  const showOverviewWidget=(id:string)=>overviewVisible[id]!==false;
  function applyOverviewRange(){setOverviewDays(0);const a=`${overviewFrom}T${overviewFromTime}:00Z`,b=`${overviewTo}T${overviewToTime}:59Z`;if(!overviewFrom||!overviewTo||new Date(a)>new Date(b)){setOverviewError(lang==='en'?'Select a valid start and end date/time.':'اختر تاريخ ووقت بداية ونهاية صحيحين.');return;}if((new Date(b).getTime()-new Date(a).getTime())>366*86400000){setOverviewError(lang==='en'?'Maximum range is 366 days.':'أقصى فترة 366 يوماً.');return;}setOverviewApplied({from:overviewFrom,to:overviewTo,fromTime:overviewFromTime,toTime:overviewToTime});}
  function overviewPreset(days:number){const end=new Date(),start=new Date();start.setUTCDate(end.getUTCDate()-(days-1));const from=start.toISOString().slice(0,10),to=end.toISOString().slice(0,10);setOverviewDays(days);setOverviewFrom(from);setOverviewTo(to);setOverviewFromTime('00:00');setOverviewToTime('23:59');setOverviewApplied({from,to,fromTime:'00:00',toTime:'23:59'});}

  const [overviewCompany,setOverviewCompany]=useState('');
  const [overviewData,setOverviewData]=useState<any>(null);
  const [overviewError,setOverviewError]=useState('');
  const [overviewMotionError,setOverviewMotionError]=useState('');
  const overviewReportVersion=useRef(0);
  type AssistTicket={id:number;company_id:number;driver_name:string;plate_number:string|null;category:string;description:string;latitude:number|null;longitude:number|null;status:string;resolution_note:string;created_at:string};
  const [assistTickets,setAssistTickets]=useState<AssistTicket[]>([]);
  const [assistPhones,setAssistPhones]=useState({manager:'',mechanic:'',electrician:'',towing:''});
  const [assistSearch,setAssistSearch]=useState('');
  const [assistStatus,setAssistStatus]=useState('all');
  const [assistCompany,setAssistCompany]=useState('');
  const [assistFrom,setAssistFrom]=useState('');
  const [assistTo,setAssistTo]=useState('');
  async function loadAssistance(){
    if(!assistCompany){setAssistTickets([]);return;}
    try{
      const filters=new URLSearchParams({company_id:assistCompany});
      if(assistFrom)filters.set('from_date',assistFrom);
      if(assistTo)filters.set('to_date',assistTo);
      const tickets=await request('/api/v1/workshop/assistance/requests?'+filters);
      setAssistTickets(tickets);
    }catch(e){setMessage(String(e));setAssistTickets([]);}
  }
  async function saveAssistPhones(){try{setAssistPhones(await request('/api/v1/workshop/assistance/contacts',{method:'PUT',body:JSON.stringify(assistPhones)}));setMessage('Workshop contacts saved');}catch(e){setMessage(String(e));}}
  async function updateAssistTicket(ticket:AssistTicket){try{await request(`/api/v1/workshop/assistance/requests/${ticket.id}`,{method:'PATCH',body:JSON.stringify({status:ticket.status,resolution_note:ticket.resolution_note})});setMessage('Request updated');await loadAssistance();}catch(e){setMessage(String(e));}}
  // (the list of requests is read by the ticket desk itself since December 2026: WorkshopTickets.tsx)
  useEffect(()=>{if(tab==='assistance'&&me?.role==='super_admin')void request('/api/v1/workshop/assistance/contacts').then(setAssistPhones).catch(e=>setMessage(String(e)));},[tab,me?.id]);
  const [stats,setStats] = useState({companies:0,drivers:0,vehicles:0,trips_active:0});
  const [message,setMessage] = useState('');
  const [monthlyReport,setMonthlyReport]=useState<any>(null);
  const [reportMonth,setReportMonth]=useState(()=>new Date().toISOString().slice(0,7));
  const [monthlyBusy,setMonthlyBusy]=useState(false);
  const [reportPeriod,setReportPeriod]=useState('daily');
  const [reportSuiteSelected,setReportSuiteSelected]=useState<ReportId|null>(null);
  const [reportDriver,setReportDriver]=useState('');
  const [reportCompany,setReportCompany]=useState('');
  const [report,setReport]=useState<any>(null);
  const [selectedRoute,setSelectedRoute]=useState<any>(null);
  const [selectedTripId,setSelectedTripId]=useState<number|null>(null);
  const [routeLoading,setRouteLoading]=useState(false);
  const [tripSearch,setTripSearch]=useState('');
  const [historyDriverId,setHistoryDriverId]=useState('');
  const [historyVehicleId,setHistoryVehicleId]=useState('');
  const [videoVehicleId,setVideoVehicleId]=useState('');   // the vehicle the two video pages open on, when one is opened from the other
  const [historySite,setHistorySite]=useState('');
  const [tripFrom,setTripFrom]=useState('');
  const [tripTo,setTripTo]=useState('');
  const [preciseTrips,setPreciseTrips]=useState<any[]|null>(null);
  const [rangePlaying,setRangePlaying]=useState(false);
  const [rangeQueue,setRangeQueue]=useState<number[]>([]);
  const [rangeCursor,setRangeCursor]=useState(0);
  const [rangeSearching,setRangeSearching]=useState(false);
  const [fleetDriverSearch,setFleetDriverSearch]=useState('');
  const [fleetVehicleSearch,setFleetVehicleSearch]=useState('');
  const [trackingList,setTrackingList]=useState<'vehicles'|'drivers'>('vehicles');
  const [fleetDriverFocus,setFleetDriverFocus]=useState('');
  const [tripStatusFilter,setTripStatusFilter]=useState('all');
  const [historyEventsOnly,setHistoryEventsOnly]=useState(false);
  const [tripSort,setTripSort]=useState<{key:SortKey;dir:'asc'|'desc'}>(DEFAULT_SORT);
  const [historyLayers,setHistoryLayers]=useState({route:true,events:true,labels:true,direction:true});
  const [historyRoutes,setHistoryRoutes]=useState<Record<number,any>>({});
  const [historyBusy,setHistoryBusy]=useState<number[]>([]);
  const historyRouteRequestRef=useRef(0);
  async function toggleHistoryTrip(id:number){
    if(!historyRoutes[id]&&Object.keys(historyRoutes).length>=8){setMessage('Show at most 8 additional trips at once for map performance.');return;}
    if(historyRoutes[id]){setHistoryRoutes(old=>{const next={...old};delete next[id];return next;});return;}
    setHistoryBusy(old=>[...old,id]);
    try{const route=await request(`/api/v1/fleet/trips/${id}/route`);setHistoryRoutes(old=>({...old,[id]:route}));}
    catch(e){setMessage(String(e));}finally{setHistoryBusy(old=>old.filter(x=>x!==id));}
  }
  function clearHistoryRoutes(){setHistoryRoutes({});setSelectedRoute(null);setSelectedTripId(null);stopRangePlayback();}
  function exportHistoryKml(route:any){
    if(!route?.points?.length)return;
    const coords=route.points.filter((p:any)=>Number.isFinite(p.latitude)&&Number.isFinite(p.longitude)).map((p:any)=>`${p.longitude},${p.latitude},0`).join(' ');
    const xml=`<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Nuqati Trip ${Number(route.trip_id)}</name><Placemark><name>Recorded GPS route</name><LineString><tessellate>1</tessellate><coordinates>${coords}</coordinates></LineString></Placemark></Document></kml>`;
    const url=URL.createObjectURL(new Blob([xml],{type:'application/vnd.google-earth.kml+xml'}));
    const link=document.createElement('a');link.href=url;link.download=`nuqati-trip-${route.trip_id}.kml`;link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1500);
  }

  const [companyLogos,setCompanyLogos]=useState<Record<number,string>>({});
  const [expandedCompany,setExpandedCompany]=useState<number|null>(null);
  // December 2026: Companies has two tabs, the accounts and the wallet cards' settings (WalletSettings.tsx)
  const [companiesView,setCompaniesView]=useState<'list'|'wallet'>('list');
  const [editingCompany,setEditingCompany]=useState<number|null>(null);
  const [companyEditorLoading,setCompanyEditorLoading]=useState(false);
  const [companyEditLogo,setCompanyEditLogo]=useState('');

  // Company editor combines existing name and Android driver-app logo into one save.
  async function openCompanyEdit(c:Company){
    setEditingCompany(c.id);setCompanyEditorLoading(true);setMessage('');
    try{const result=await request(`/api/v1/companies/${c.id}/driver-logo`);setCompanyEditLogo(result.logo_data||'');}
    catch(err){setEditingCompany(null);setMessage(String(err));}
    finally{setCompanyEditorLoading(false);}
  }
  // the countries a company can be in (20 December 2026); a stable function so the company editor asks once
  const loadCountries=useCallback(async()=>((await request('/api/v1/fleet/places')) as {countries:{code:string;en:string;ar:string}[]}).countries,[token]);
  async function saveCompanyEdit(changes:CompanyUpdate){
    if(editingCompany===null)return;
    await request(`/api/v1/companies/${editingCompany}`,{method:'PATCH',body:JSON.stringify(changes)});
    if(changes.logo_data!==undefined)setCompanyLogos(old=>({...old,[editingCompany]:changes.logo_data||''}));
    setEditingCompany(null);await load();
    setMessage(lang==='en'?'All company changes saved successfully.':'تم حفظ جميع تعديلات الشركة بنجاح.');
  }
  function beginVehicleEdit(v:Vehicle){setCreatingVehicle(false);setEditingVehicleId(v.id);setTab('vehicles');setMessage('');}
  // Adding a vehicle opens the same page that edits one, with nothing filled in (src/VehicleEditPage.tsx, rules in src/vehicleFormUi.ts).
  function beginVehicleCreate(){
    if(!activeCompanyId){setMessage(lang==='en'?'Add a company first.':'أضف شركة أولًا.');return;}
    setEditingVehicleId(null);setCreatingVehicle(true);setTab('vehicles');setMessage('');
  }
  async function createVehicleFromEditor(vehicle:NewVehicle,photo?:Blob|null){
    if(vehicleSaving)return;
    setVehicleSaving(true);
    try{
      const created=await request('/api/v1/vehicles',{method:'POST',body:JSON.stringify(vehicle)});
      const photoNote=await sendNewPhoto('vehicles',created?.id,photo);
      await load();setCreatingVehicle(false);
      setMessage((lang==='en'?'Vehicle added.':'تمت إضافة السيارة.')+photoNote);
    }finally{setVehicleSaving(false);}
  }
  async function saveVehicleEdit(changes:VehicleUpdate){
    if(editingVehicleId===null||vehicleSaving)return;
    setVehicleSaving(true);
    try{
      // One PATCH commits the vehicle fields and, if provided, an audited odometer correction.
      try{await request(`/api/v1/vehicles/${editingVehicleId}`,{method:'PATCH',body:JSON.stringify(changes)});}
      catch(err){
        // a Parked vehicle given a driver: the manager is asked "Make it Active?" (December 2026)
        if(!asksToActivateParked(String(err))||!window.confirm(lang==='en'?'This vehicle is Parked. Make it Active and give it the driver?':'هذه المركبة متوقفة. تحويلها إلى نشطة وإعطاؤها السائق؟'))throw err;
        await request(`/api/v1/vehicles/${editingVehicleId}?activate_parked=true`,{method:'PATCH',body:JSON.stringify(changes)});
      }
      await load();setEditingVehicleId(null);
      setMessage(lang==='en'?'All vehicle changes saved successfully.':'تم حفظ جميع تعديلات المركبة بنجاح.');
    }finally{setVehicleSaving(false);}
  }

  async function loadPreciseTrips(){
    if(!tripFrom||!tripTo||new Date(tripTo)<=new Date(tripFrom)){setMessage('Choose a valid From and To date/time');return;}
    setRangeSearching(true);
    try{
      const q=new URLSearchParams({start_at:new Date(tripFrom).toISOString(),end_at:new Date(tripTo).toISOString(),limit:'1000'});
      if(me?.role==='super_admin')q.set('company_id',reportCompany);
      if(historyDriverId)q.set('driver_id',historyDriverId);
      if(historyVehicleId)q.set('vehicle_id',historyVehicleId);
      const result=await request(`/api/v1/fleet/trips/search?${q}`);
      setPreciseTrips(result.trips);setSelectedTripId(null);setSelectedRoute(null);setHistoryRoutes({});setRangePlaying(false);
      if(result.truncated)setMessage('Showing first 1000 trips; narrow the date range');
    }catch(e){setMessage(String(e));}finally{setRangeSearching(false)}
  }
  async function startRangePlayback(ids:number[]){
    if(!ids.length)return;
    setRangeQueue(ids);setRangeCursor(0);setRangePlaying(true);await viewTripRoute(ids[0]);
  }
  function stopRangePlayback(){setRangePlaying(false);setRangeQueue([]);setRangeCursor(0);}
  async function nextRangeTrip(){
    if(!rangePlaying)return;
    const next=rangeCursor+1;
    if(next>=rangeQueue.length){stopRangePlayback();return;}
    setRangeCursor(next);await viewTripRoute(rangeQueue[next]);
  }
  async function viewTripRoute(id:number){const requestId=++historyRouteRequestRef.current;setSelectedTripId(id);setRouteLoading(true);try{const route=await request(`/api/v1/fleet/trips/${id}/route`);if(requestId===historyRouteRequestRef.current)setSelectedRoute(route);}catch(e){if(requestId===historyRouteRequestRef.current)setMessage(String(e));}finally{if(requestId===historyRouteRequestRef.current)setRouteLoading(false);}}
  const canDeleteTrip=me?.role==='super_admin'||me?.role==='company_admin';
  // The driver forgot the Passenger button: a manager turns the driving trip into a passenger trip (no score, no odometer); it then
  // leaves this table and is listed under Passenger Trips.
  async function markTripPassenger(tripId:number){
    if(!window.confirm(lang==='en'?`Mark trip #${tripId} as a passenger trip? It will no longer count for the driver's score or the vehicle, and it moves to Passenger Trips.`:`تحديد الرحلة #${tripId} كرحلة راكب؟ لن تُحتسب في تقييم السائق أو المركبة وستنتقل إلى رحلات الراكب.`))return;
    try{
      await request(`/api/v1/fleet/trips/${tripId}/passenger`,{method:'POST',body:JSON.stringify({passenger:true})});
      setPreciseTrips(prev=>prev?.filter(t=>t.id!==tripId)||null);
      if(selectedTripId===tripId){setSelectedTripId(null);setSelectedRoute(null);stopRangePlayback();}
      setMessage(lang==='en'?`Trip #${tripId} is now a passenger trip. It is under Passenger Trips.`:`أصبحت الرحلة #${tripId} رحلة راكب وهي الآن ضمن رحلات الراكب.`);
      if(report)await fetchReport(reportPeriod,'',reportCompany);
    }catch(e){setMessage(String(e));}
  }
  async function deleteTripFromWeb(tripId:number,status:string){
    if(!canDeleteTrip||status==='active'){setMessage(lang==='en'?'Only completed trips can be removed.':'يمكن حذف الرحلات المكتملة فقط.');return;}
    const confirmation=window.prompt(lang==='en'?`Permanently delete trip #${tripId} and all its events and GPS points? Type the trip number to confirm.`:`حذف الرحلة #${tripId} نهائياً مع المخالفات ونقاط GPS؟ اكتب رقم الرحلة للتأكيد.`);
    if(confirmation!==String(tripId))return;
    const reason=window.prompt(lang==='en'?'Reason for deletion (minimum 8 characters):':'سبب الحذف (8 أحرف على الأقل):');
    if(!reason||reason.trim().length<8)return;
    try{
      await request(`/api/v1/fleet/trips/${tripId}`,{method:'DELETE',body:JSON.stringify({confirm_trip_id:tripId,reason:reason.trim()})});
      setPreciseTrips(prev=>prev?.filter(t=>t.id!==tripId)||null);
      setHistoryRoutes(prev=>{const copy={...prev};delete copy[tripId];return copy;});
      if(selectedTripId===tripId){setSelectedTripId(null);setSelectedRoute(null);stopRangePlayback();}
      setMessage(lang==='en'?`Trip #${tripId} was permanently deleted.`:`تم حذف الرحلة #${tripId} نهائياً.`);
      await load();if(report)await fetchReport(reportPeriod,'',reportCompany);
    }catch(e){setMessage(String(e));}
  }
  async function deleteTripEvent(tripId:number,eventId:number){
    if(!canDeleteTrip)return;
    const reason=window.prompt(lang==='en'?`Delete event #${eventId} from trip #${tripId}? Provide a reason (minimum 8 characters).`:`حذف المخالفة #${eventId} من الرحلة #${tripId}؟ أدخل السبب (8 أحرف على الأقل).`);
    if(!reason||reason.trim().length<8)return;
    try{
      await request(`/api/v1/fleet/trips/${tripId}/events/${eventId}`,{method:'DELETE',body:JSON.stringify({confirm_trip_id:tripId,reason:reason.trim()})});
      if(selectedTripId===tripId)await viewTripRoute(tripId);
      setPreciseTrips(prev=>prev?.map(t=>t.id===tripId?{...t,event_count:Math.max(0,Number(t.event_count||0)-1)}:t)||null);
      setMessage(lang==='en'?'Event permanently deleted.':'تم حذف المخالفة نهائياً.');
      await load();if(report)await fetchReport(reportPeriod,'',reportCompany);
    }catch(e){setMessage(String(e));}
  }

  useEffect(()=>{if(tab!=='historical-tracking'||!selectedTripId||selectedRoute?.status!=='active')return;
    let alive=true;const refresh=async()=>{try{const r=await request(`/api/v1/fleet/trips/${selectedTripId}/route`);if(alive)setSelectedRoute(r);}catch{/* keep last known route */}};
    const timer=window.setInterval(refresh,15000);return()=>{alive=false;window.clearInterval(timer)};
  },[tab,selectedTripId,selectedRoute?.status]);
  async function loadCompanyLogo(id:number){try{const r=await request(`/api/v1/companies/${id}/driver-logo`);setCompanyLogos(old=>({...old,[id]:r.logo_data||''}));}catch(e){setMessage(String(e));}}
  async function uploadCompanyLogo(id:number,file?:File){if(!file)return;if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>220000){setMessage('PNG/JPEG/WebP only, maximum 220 KB');return;}const reader=new FileReader();reader.onload=async()=>{try{const logo_data=String(reader.result);await request(`/api/v1/companies/${id}/driver-logo`,{method:'PUT',body:JSON.stringify({logo_data})});setCompanyLogos(old=>({...old,[id]:logo_data}));setMessage('Company driver logo saved');}catch(e){setMessage(String(e));}};reader.readAsDataURL(file);}

  const [reportLoading,setReportLoading]=useState(false);
  const [speedSessions,setSpeedSessions]=useState<any[]>([]);
  const [speedSessionsLoading,setSpeedSessionsLoading]=useState(false);
  async function loadSpeedSessions(){
    const cid=configCid;
    if(!cid){setMessage(lang==='en'?'Select a company':'اختر شركة');return;}
    setSpeedSessionsLoading(true);
    try{const result=await request('/api/v1/fleet/speeding-sessions?company_id='+cid+'&limit=200');setSpeedSessions(result.sessions||[]);}
    catch(e){setMessage(String(e));}finally{setSpeedSessionsLoading(false);}
  }

  const [speedThreshold,setSpeedThreshold]=useState('100');
  const [accelThreshold,setAccelThreshold]=useState('3');
  const [aggressiveAccel,setAggressiveAccel]=useState('16.2');
  const [aggressiveBrake,setAggressiveBrake]=useState('16.2');
  const [brakeThreshold,setBrakeThreshold]=useState('3');
  // Which vehicles the event values are for: all, or one class (motorcycle, light vehicle, medium truck, heavy truck, bus).
  const [thresholdScope,setThresholdScope]=useState<'all'|VehicleClass>('all');
  const [ruleTab,setRuleTab]=useState<RuleTab>('sensitivity');   // inside Company default or a class (20 December 2026)
  const [thresholdSettings,setThresholdSettings]=useState<any>(null);
  const [eventRulesRefresh,setEventRulesRefresh]=useState(0);
  // Vehicle Handover holds two views since December 2026: the handover records, and the daily cleaning photos
  const [handoverView,setHandoverView]=useState<'handover'|'cleaning'|'checks'>('handover');
  const [recognitionView,setRecognitionView]=useState<'challenges'|'monthly'|'cleanest'>('challenges');
  const [geoView,setGeoView]=useState<'zones'|'time'>('zones');
  const [zoneFormOpen,setZoneFormOpen]=useState(false);
  function fillThresholds(s:any,scope:'all'|VehicleClass){
    const v=scope==='all'?s:(s?.classes?.[scope]||s);if(!v)return;
    setSpeedThreshold(String(v.speeding_kmh));
    setAccelThreshold(String(Number((Number(v.harsh_accel_ms2)*3.6).toFixed(2))));
    setBrakeThreshold(String(Number((Number(v.harsh_brake_ms2)*3.6).toFixed(2))));
    setAggressiveAccel(String(Number((Number(v.aggressive_accel_ms2)*3.6).toFixed(2))));
    setAggressiveBrake(String(Number((Number(v.aggressive_brake_ms2)*3.6).toFixed(2))));
  }
  type EventCondition = {event_type:string;max_gps_age_seconds:number;max_hdop:number|null;min_satellites:number|null;max_accuracy_m:number;gps_age_operator?:string;hdop_operator?:string;satellites_operator?:string;accuracy_operator?:string};
  const eventKinds=['speeding','excessive_speeding','harsh_acceleration','excessive_harsh_acceleration','harsh_braking','excessive_harsh_braking','harsh_cornering','geofence_entry','geofence_exit','geofence_restricted'];
  const [eventConditions,setEventConditions]=useState<EventCondition[]>([]);
  const [openEvent,setOpenEvent]=useState<string|null>(null);
  const [eventPolicy,setEventPolicy]=useState<{enabled:Record<string,boolean>;enforce_gps_conditions:boolean}>({enabled:{speeding:true,harsh_acceleration:true,excessive_harsh_acceleration:true,harsh_braking:true,excessive_harsh_braking:true,excessive_speeding:true,harsh_cornering:true,geofence_entry:true,geofence_exit:true,geofence_restricted:true},enforce_gps_conditions:true});
  type GeoZone = {id:string;name:string;latitude:number;longitude:number;radius_m:number;mode:string;shape?:'circle'|'rectangle'|'polygon';polygon_points?:number[][]|null;speed_limit_kmh:number|null;vehicle_ids?:number[]|null;kind?:string|null;kind_label?:string|null;max_visit_minutes?:number|null};
  type RiskDriver = {driver_id:number;driver_name:string;distance_km:number;score:number|null;risk:string;event_count:number};
  const [phase4Zones,setPhase4Zones]=useState<GeoZone[]>([]);
  const [phase4Risk,setPhase4Risk]=useState<RiskDriver[]>([]);
  const [policyAcks,setPolicyAcks]=useState<{driver_id:number;driver_name:string;vehicle_class?:VehicleClass|null;status:string;received_at:string|null}[]>([]);
  const [scorePolicy,setScorePolicy]=useState<any>(null);
  const [scorePolicyCompany,setScorePolicyCompany]=useState('');
  const [phase4Settings,setPhase4Settings]=useState({cornering_ms2:4,min_cornering_speed_kmh:25,camera_use_speed_kmh:20,risk_medium_below:85,risk_high_below:70,risk_critical_below:50,motion_sensor_check:false,crash_detection:'trial' as 'off'|'trial'|'on',road_speed:'off' as 'off'|'trial'|'on'});
  const [phase4Company,setPhase4Company]=useState('');
  const [phase4Period,setPhase4Period]=useState('weekly');
  const [selectedGeoId,setSelectedGeoId]=useState<string|null>(null);
  const [showGeoDetails,setShowGeoDetails]=useState(false);
  const [geoSelection,setGeoSelection]=useState<number[]|null>(null);
  const [liveZones,setLiveZones]=useState<GeoZone[]>([]);
  const [liveSnapshot,setLiveSnapshot]=useState<any|null>(null);
  const [liveError,setLiveError]=useState('');
  const [liveVehicleId,setLiveVehicleId]=useState<number|null>(null);
  const [liveMotionFilter,setLiveMotionFilter]=useState<LiveMotionFilter>('all');
  const [liveShowZones,setLiveShowZones]=useState(true);
  const [liveView,setLiveView]=useState<'map'|'phones'>('map');
  const [liveSort,setLiveSort]=useState<LiveSort>('moving');
  const [liveListFolded,setLiveListFolded]=useState(false);
  const [liveFollow,setLiveFollow]=useState(false);
  const [liveTrailOn,setLiveTrailOn]=useState(true);
  const [liveTrail,setLiveTrail]=useState<LiveTrail|null>(null);
  const [liveReplay,setLiveReplay]=useState<LiveReplayPoint>(null);
  const [liveBase,setLiveBase]=useState<'streets'|'satellite'>('streets');
  const [liveLabels,setLiveLabels]=useState(false);
  const [livePicking,setLivePicking]=useState(false);
  const [livePin,setLivePin]=useState<[number,number]|null>(null);
  const [liveFocus,setLiveFocus]=useState<{latitude:number;longitude:number;key:string}|null>(null);
  const [liveListView,setLiveListView]=useState<'vehicles'|'events'>('vehicles');
  const [liveWall,setLiveWall]=useState(false);
  // Historical Tracking has two views: the trips table, and the map (a vehicle's day, violation hotspots, who was here).
  const [historyView,setHistoryView]=useState<'trips'|'vehicles'|'map'>('trips');
  const [historyDay,setHistoryDay]=useState('');   // the day the map opens on, when it is opened from a vehicle's trip
  // Kinds of violation switched off in the map's legend (the legend is also the filter).
  const [liveHiddenMarks,setLiveHiddenMarks]=useState<MarkGroup[]>([]);
  const liveSection=useRef<HTMLElement>(null);
  // Wall screen: the page itself goes full screen (an operations-room display). Esc leaves it, as in any browser.
  useEffect(()=>{
    const changed=()=>setLiveWall(Boolean(liveSection.current)&&document.fullscreenElement===liveSection.current);
    document.addEventListener('fullscreenchange',changed);
    return ()=>document.removeEventListener('fullscreenchange',changed);
  },[]);
  const toggleLiveWall=()=>{
    if(document.fullscreenElement){void document.exitFullscreen();return;}
    try{void liveSection.current?.requestFullscreen?.()?.catch(()=>{});}catch{/* a browser without full screen: the button does nothing */}
  };
  const [liveFetchedAt,setLiveFetchedAt]=useState<number|null>(null);
  const [liveNow,setLiveNow]=useState(()=>Date.now());
  const [liveShowActive,setLiveShowActive]=useState(true);
  const [liveShowPassive,setLiveShowPassive]=useState(false);
  const [liveRequestMessage,setLiveRequestMessage]=useState('');
  const [liveActiveKinds,setLiveActiveKinds]=useState<string[]>([]);
  const [zoneForm,setZoneForm]=useState({name:'',latitude:'',longitude:'',radius_m:'200',mode:'restricted',speed_limit_kmh:'',shape:'circle' as 'circle'|'rectangle'|'polygon',kind:'restricted',kind_label:'',max_visit_minutes:''});
  const [zoneKindFilter,setZoneKindFilter]=useState('');
  const [zonePoints,setZonePoints]=useState<[number,number][]>([]);
  // A zone being changed: its values are in the same form that creates one, and saving replaces it in place (it keeps its id, so
  // the crossings already recorded stay with it).
  const [editingZoneId,setEditingZoneId]=useState<string|null>(null);
  const blankZoneForm={name:'',latitude:'',longitude:'',radius_m:'200',mode:'restricted',speed_limit_kmh:'',shape:'circle' as 'circle'|'rectangle'|'polygon',kind:'restricted',kind_label:'',max_visit_minutes:''};
  // A change of company is applied once to every fleet workspace, not on tab navigation.
  useEffect(()=>{
    if(!me)return;
    const cid=activeCompanyId;
    setListCompany(cid||'none');setOverviewCompany(cid);
    setCompanyViewId(cid);setUsersViewCompany(cid);setVehicleViewCompany(cid);
    setDriverViewCompany(cid);setAssistCompany(cid);setConfigCompany(cid);
    setPhase4Company(cid);setReportCompany(cid);
    setPrivacyFilter({company:cid,driver:'',action:'all'});
    setNotificationFilter({company:cid,driver:'',action:'all'});
    setPhonePeriod({...emptyPhonePeriod});
    setPrivacyApplied(null);setNotificationApplied(null);setPhoneApplied(null);
    setReport(null);setMonthlyReport(null);setReportDriver('');
    setLiveSnapshot(null);setLiveVehicleId(null);
    setSelectedTripId(null);setSelectedRoute(null);setPreciseTrips(null);
    setHistoryDriverId('');setHistoryVehicleId('');setHistoryRoutes({});
    setConfigSection('');setScorePolicy(null);setEventConditions([]);
    setPolicyAcks([]);setPhase4Zones([]);setSelectedGeoId(null);
    setAssistTickets([]);setOdometerRecords([]);setOdometerHistorySearched(false);
  },[activeCompanyId,me?.id]);
  const phase4Cid=me?.role==='super_admin'?(tab==='configuration'?configCompany:phase4Company):String(me?.company_id||'');
  async function loadPhase4(){if(!phase4Cid)return;try{
    const config=await request(`/api/v1/fleet/phase4?company_id=${phase4Cid}`);
    setPhase4Zones(config.zones||[]);setPhase4Settings(config.settings);
  }catch(e){setMessage(String(e));}}
  async function addZone(e:React.FormEvent){e.preventDefault();if(!phase4Cid)return;try{
    const shape=zoneForm.shape;
    const points=shape==='rectangle'&&zonePoints.length===2?[
      zonePoints[0], [zonePoints[0][0],zonePoints[1][1]],zonePoints[1], [zonePoints[1][0],zonePoints[0][1]]
    ]:zonePoints;
    if(shape==='circle' && (!zoneForm.latitude||!zoneForm.longitude))throw Error(lang==='ar'?'حدد مركز الدائرة أولاً':'Select the circle center first');
    if(shape!=='circle' && (points.length<3 || (shape==='rectangle' && zonePoints.length!==2)))throw Error(lang==='ar'?'حدد زوايا المنطقة أولاً':'Choose the zone corners first');
    const wrongLimit=limitProblem(zoneForm.max_visit_minutes,lang);if(wrongLimit)throw Error(wrongLimit);
    if(zoneForm.kind==='custom'&&!zoneForm.kind_label.trim())throw Error(lang==='ar'?'اكتب اسم النوع':'Name the type');
    const lat=shape==='circle'?Number(zoneForm.latitude):points.reduce((a,p)=>a+p[0],0)/points.length;
    const lon=shape==='circle'?Number(zoneForm.longitude):points.reduce((a,p)=>a+p[1],0)/points.length;
    const body={name:zoneForm.name,latitude:lat,longitude:lon,radius_m:Number(zoneForm.radius_m)||200,shape,polygon_points:shape==='circle'?null:points,mode:zoneForm.mode,speed_limit_kmh:zoneForm.speed_limit_kmh?Number(zoneForm.speed_limit_kmh):null,
      kind:zoneForm.kind,kind_label:zoneForm.kind==='custom'?zoneForm.kind_label.trim():null,max_visit_minutes:zoneForm.max_visit_minutes.trim()?Number(zoneForm.max_visit_minutes):null};
    if(editingZoneId){
      // the vehicles the zone applies to are kept as they are (they are changed in the zone's own window)
      const vehicleIds=phase4Zones.find(z=>z.id===editingZoneId)?.vehicle_ids??null;
      await request(`/api/v1/fleet/phase4/zones/${editingZoneId}?company_id=${phase4Cid}`,{method:'PUT',body:JSON.stringify({...body,vehicle_ids:vehicleIds})});
      setEditingZoneId(null);setZoneForm(blankZoneForm);setZonePoints([]);await loadPhase4();
      setMessage(lang==='en'?'Geofence updated. The new boundary applies from now on.':'تم تحديث المنطقة. يُطبَّق الحد الجديد من الآن.');
      return;
    }
    await request(`/api/v1/fleet/phase4/zones?company_id=${phase4Cid}`,{method:'POST',body:JSON.stringify(body)});
    setZoneForm({...zoneForm,name:''});setZonePoints([]);await loadPhase4();
  }catch(e){setMessage(String(e));}}
  async function deleteZone(id:string){if(!phase4Cid)return;try{await request(`/api/v1/fleet/phase4/zones/${id}?company_id=${phase4Cid}`,{method:'DELETE'});await loadPhase4();}catch(e){setMessage(String(e));}}
  async function savePhase4Settings(){if(!phase4Cid)return;try{const {road_speed:_roadSpeed,...settings}=phase4Settings;await request(`/api/v1/fleet/phase4/settings?company_id=${phase4Cid}`,{method:'PUT',body:JSON.stringify(settings)});await loadPhase4();setMessage(lang==='en'?'Safety policy saved':'تم حفظ سياسة السلامة');}catch(e){setMessage(String(e));}}
  useEffect(()=>{if(tab==='safety'&&phase4Cid)void loadPhase4();},[tab,phase4Cid]);
  useEffect(()=>{const cid=me?.role==='super_admin'?reportCompany:String(me?.company_id||'');if(tab!=='live-tracking'||!cid){setLiveZones([]);return;}request(`/api/v1/fleet/phase4?company_id=${cid}`).then(v=>setLiveZones(v.zones||[])).catch(()=>setLiveZones([]));},[tab,reportCompany,me?.company_id,me?.role]);
  async function saveZoneVehicles(){if(!phase4Cid||!selectedGeoId)return;try{await request(`/api/v1/fleet/phase4/zones/${selectedGeoId}/vehicles?company_id=${phase4Cid}`,{method:'PUT',body:JSON.stringify({vehicle_ids:geoSelection})});await loadPhase4();setShowGeoDetails(false);setMessage(lang==='en'?'Vehicle assignments saved':'تم حفظ المركبات المرتبطة بالمنطقة');}catch(e){setMessage(String(e));}}
  function beginZoneEdit(zone:GeoZone){
    const shape=zone.shape||'circle';
    const stored=(zone.polygon_points||[]).map(p=>[p[0],p[1]] as [number,number]);
    setEditingZoneId(zone.id);
    setZoneForm({name:zone.name,latitude:zone.latitude.toFixed(6),longitude:zone.longitude.toFixed(6),radius_m:String(Math.round(zone.radius_m)),mode:zone.mode,speed_limit_kmh:zone.speed_limit_kmh==null?'':String(zone.speed_limit_kmh),shape,kind:zoneKind(zone),kind_label:zone.kind_label||'',max_visit_minutes:zone.max_visit_minutes==null?'':String(zone.max_visit_minutes)});
    // a rectangle is drawn from two opposite corners; it is stored as four
    setZonePoints(shape==='rectangle'&&stored.length===4?[stored[0],stored[2]]:shape==='circle'?[]:stored);
    setShowGeoDetails(false);
    window.setTimeout(()=>document.getElementById('nq-zone-form')?.scrollIntoView({behavior:'smooth',block:'center'}),50);
  }
  function cancelZoneEdit(){setEditingZoneId(null);setZoneForm(blankZoneForm);setZonePoints([]);}
  function openGeo(zone:GeoZone){setSelectedGeoId(zone.id);setGeoSelection(zone.vehicle_ids??null);setShowGeoDetails(true);}
  async function loadEventPolicy(cid:string|number){if(!cid)return;try{setEventPolicy(await request('/api/v1/fleet/event-policy?company_id='+cid));}catch(e){setMessage(String(e));}}
  const configCid=String(me?.role==='super_admin'?configCompany:(me?.company_id||''));
  async function loadConfiguration(){
    if(!configCid)return;
    try{
      const [settings,policyAck,phase]=await Promise.all([
        request('/api/v1/fleet/settings?company_id='+configCid),
        request('/api/v1/fleet/driving-policy/ack?company_id='+configCid),
        request('/api/v1/fleet/phase4?company_id='+configCid)]);
      setThresholdSettings(settings);fillThresholds(settings,thresholdScope);
      setPolicyAcks(policyAck.drivers||[]);
      setPhase4Settings(phase.settings);
      await Promise.all([loadEventPolicy(configCid),loadScorePolicy(configCid),loadEventConditions(configCid)]);
    }catch(e){setMessage(String(e));}
  }
  useEffect(()=>{if(tab==='configuration'&&configCid)void loadConfiguration();},[tab,configCid]);
  useEffect(()=>{
    if(tab!=='configuration'||!configCid)return;
    const refresh=()=>{void request('/api/v1/fleet/driving-policy/ack?company_id='+configCid).then((r:any)=>setPolicyAcks(r.drivers||[])).catch(()=>{});};
    const interval=window.setInterval(refresh,30000);
    return ()=>window.clearInterval(interval);
  },[tab,configCid]);
  async function loadScorePolicy(cid:string){if(!cid)return;try{const p=await request('/api/v1/fleet/safety-score/policy?company_id='+cid);setScorePolicy(p);setScorePolicyCompany(cid);}catch(e){setMessage(String(e));}}
  async function saveScorePolicy(){try{const cid=configCid;if(!cid||!scorePolicy)throw Error('Select company and load policy');const weights=scorePolicy.weights; if(Object.values(weights).reduce((a:number,b:any)=>a+Number(b),0)!==100)throw Error('Weights must total 100%');await request('/api/v1/fleet/safety-score/policy?company_id='+cid,{method:'PUT',body:JSON.stringify({weights,excessive_speed_margin_kmh:Number(scorePolicy.excessive_speed_margin_kmh),events_per_100km_full_penalty:Number(scorePolicy.events_per_100km_full_penalty),minimum_distance_km:Number(scorePolicy.minimum_distance_km)})});setMessage(lang==='en'?'Safety score policy saved':'تم حفظ سياسة نقاط السلامة');if(reportCompany===String(cid))await fetchReport();}catch(e){setMessage(String(e));}}
  async function saveEventPolicy(){try{const cid=configCid;if(!cid)throw Error('Select company');await request('/api/v1/fleet/event-policy?company_id='+cid,{method:'PUT',body:JSON.stringify({enabled:eventPolicy.enabled,enforce_gps_conditions:eventPolicy.enforce_gps_conditions})});setMessage(lang==='en'?'Event policy saved':'تم حفظ سياسة الأحداث');await loadEventPolicy(cid);setEventRulesRefresh(n=>n+1);}catch(e){setMessage(String(e));}}

  useEffect(()=>{if(tab==='configuration'&&(!configSection||configSection==='cfg-thresholds')&&configCid)void loadEventConditions(configCid);},[tab,configSection,configCid]);
  async function loadEventConditions(cid:string|number){
    if(!cid)return;
    try{const r=await request('/api/v1/fleet/event-conditions?company_id='+cid);setEventConditions(r.events||[]);}catch(e){setMessage(String(e));}
  }
  function editCondition(kind:string,key:keyof EventCondition,value:any){setEventConditions(old=>old.map(c=>c.event_type===kind?{...c,[key]:value}:c));}
  async function saveEventCondition(c:EventCondition){
    try{const cid=configCid;if(!cid)throw Error('Select company');
      await request('/api/v1/fleet/event-conditions/'+c.event_type+'?company_id='+cid,{method:'PUT',body:JSON.stringify({max_gps_age_seconds:Number(c.max_gps_age_seconds),max_hdop:c.max_hdop===null?null:Number(c.max_hdop),min_satellites:c.min_satellites===null?null:Number(c.min_satellites),max_accuracy_m:Number(c.max_accuracy_m),gps_age_operator:c.gps_age_operator||'<',hdop_operator:c.hdop_operator||'<',satellites_operator:c.satellites_operator||'>',accuracy_operator:c.accuracy_operator||'<'})});
      setMessage(lang==='en'?'Event conditions saved':'تم حفظ شروط الحدث');await loadEventConditions(cid);
    }catch(e){setMessage(String(e));}
  }
  const [driverLinks,setDriverLinks]=useState<{driver_id:number;user_id:number;email:string;vehicle_id:number|null}[]>([]);
  const [linkSelection,setLinkSelection]=useState<Record<number,{user_id:string;vehicle_id:string}>>({});
  const [driverAccount,setDriverAccount]=useState({driver_id:'',email:'',full_name:'',password:''});
  async function fetchReport(period=reportPeriod,driver=reportDriver,company=reportCompany){
    setReportLoading(true);try{
      const cid=me?.role==='super_admin'?(company||activeCompanyId):me?.company_id;
      if(!cid)throw new Error('Select a company');
      const qs=new URLSearchParams({period,company_id:String(cid)});if(driver)qs.set('driver_id',driver);
      const data=await request('/api/v1/fleet/report?'+qs);setReport(data);await loadEventPolicy(cid);setMessage('');
      const settings=await request('/api/v1/fleet/settings?company_id='+cid);setThresholdSettings(settings);fillThresholds(settings,thresholdScope);
    }catch(err){setMessage(String(err));}finally{setReportLoading(false);}
  }
  useEffect(()=>{if((tab==='live-tracking'||tab==='historical-tracking')&&me&&(me.role!=='super_admin'||reportCompany))void fetchReport(tab==='live-tracking'?'daily':reportPeriod,'',reportCompany);},[tab,reportCompany,me?.id]);
  async function loadMonthlyReport(){
    setMonthlyBusy(true);
    try{
      const cid=me?.role==='super_admin'?reportCompany:me?.company_id;
      if(!cid)throw Error('Select a company first');
      const [year,month]=reportMonth.split('-').map(Number);
      const params=new URLSearchParams({company_id:String(cid),year:String(year),month:String(month)});
      if(reportDriver)params.set('driver_id',reportDriver);
      setMonthlyReport(await request('/api/v1/fleet/monthly-reports?'+params));setMessage('');
    }catch(err){setMessage(String(err));}finally{setMonthlyBusy(false);}
  }
  async function downloadMonthlyReport(kind:string,format:'pdf'|'csv'|'xlsx'){
    try{
      const cid=me?.role==='super_admin'?reportCompany:me?.company_id;
      if(!cid)throw Error('Select a company first');
      const [year,month]=reportMonth.split('-').map(Number);
      const params=new URLSearchParams({company_id:String(cid),year:String(year),month:String(month),kind,format});
      if(reportDriver)params.set('driver_id',reportDriver);
      const res=await fetch(`${API}/api/v1/fleet/monthly-reports/export?${params}`,{headers:{Authorization:`Bearer ${token}`}});
      if(!res.ok)throw Error(`Export failed (${res.status}): ${await res.text()}`);
      const blob=await res.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');
      a.href=url;a.download=`nuqati-${kind}-${reportMonth}.${format}`;document.body.appendChild(a);a.click();a.remove();
      window.setTimeout(()=>URL.revokeObjectURL(url),2000);
    }catch(err){setMessage(String(err));}
  }
  async function createDriverAccount(e:React.FormEvent){e.preventDefault();try{
    await request('/api/v1/driver-accounts',{method:'POST',body:JSON.stringify({...driverAccount,driver_id:Number(driverAccount.driver_id)})});
    setDriverAccount({driver_id:'',email:'',full_name:'',password:''});setMessage('Driver app account created. Give credentials to the driver securely.');
  }catch(err){setMessage(String(err));}}
  async function saveSpeed(){try{const cid=configCid;if(!cid)throw Error('Select company');const speed=Number(speedThreshold),accel=Number(accelThreshold),brake=Number(brakeThreshold);if(!Number.isFinite(speed)||speed<20||speed>200||!Number.isFinite(accel)||accel<3.6||accel>36||!Number.isFinite(brake)||brake<3.6||brake>36)throw Error('Speed: 20–200 km/h; acceleration and braking: 3.6–36 km/h/s');await request('/api/v1/fleet/settings?company_id='+cid,{method:'PUT',body:JSON.stringify({speeding_kmh:speed,harsh_accel_ms2:accel/3.6,harsh_brake_ms2:brake/3.6,aggressive_brake_ms2:Number(aggressiveBrake)/3.6,aggressive_accel_ms2:Number(aggressiveAccel)/3.6,apply_to:thresholdScope})});await loadConfiguration();setEventRulesRefresh(n=>n+1);setMessage(thresholdScope==='all'?'Driving policy saved for all vehicles of the selected company':`Driving policy saved for ${thresholdScope==='LV'?'light vehicles (LV)':'heavy vehicles (HV)'} only`);}catch(err){setMessage(String(err));}}
  function exportReport(){if(!report)return;const lines=[['Driver','Trips','Score','Speeding','Harsh braking','Harsh acceleration','Harsh cornering'],...report.drivers.map((d:any)=>[d.driver_name,d.trips,d.score??'',d.violations.speeding,d.violations.harsh_braking,d.violations.harsh_acceleration,d.violations.harsh_cornering??0])];const csv=lines.map(r=>r.map((v:any)=>'"'+String(v).replace(/ /g,'_')+'"').join(',')).join('\r\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));a.download=`nuqati-${report.period}-${report.company_id}.csv`;a.click();URL.revokeObjectURL(a.href);}

  const [companyName,setCompanyName] = useState('حلول الريادة - تجربة');const [companyType,setCompanyType] = useState<AccountType>('company');
  const [readingVehicle,setReadingVehicle] = useState('');
  type OdometerRecord = {id:number;company_id:number;vehicle_id:number;reading_km:number;source:string;note:string;created_at:string};
  const [odometerRecords,setOdometerRecords]=useState<OdometerRecord[]>([]);
  type PrivacyAuditRow = {event_id:string;company_id:number;driver_id:number;vehicle_id:number|null;privacy_enabled:boolean;selected_at:string;received_at:string};
  type NotificationAuditRow = {event_id:string;company_id:number;driver_id:number;vehicle_id:number|null;notifications_enabled:boolean;selected_at:string;received_at:string};
  type SafetyObservationRow = {event_id:string;company_id:number;driver_id:number;vehicle_id:number|null;event_type:string;speed_kmh:number|null;observed_at:string;received_at:string};
  const [safetyObservations,setSafetyObservations]=useState<SafetyObservationRow[]>([]);
  const [notificationAudit,setNotificationAudit]=useState<NotificationAuditRow[]>([]);
  type TrackingHeartbeatRow = {driver_id:number;company_id:number;vehicle_id:number|null;screen_state:'locked'|'unlocked'|'unknown';trip_active:boolean;gps_fix_age_s:number|null;captured_at:string;received_at:string;queued_gps_points:number|null;queued_safety_events:number|null;queued_trips:number|null};
  const [trackingHeartbeats,setTrackingHeartbeats]=useState<TrackingHeartbeatRow[]>([]);
  useEffect(()=>{
    if(!me||!token||!activeCompanyId||(!can(me.permissions,'mobile-diagnostics')&&!can(me.permissions,'overview'))){setTrackingHeartbeats([]);return;}
    let active=true;
    const refresh=async()=>{
      // Each feed is independent; a failed read must not imply recovery or erase
      // the last confirmed queue snapshot and heartbeat timestamp.
      // The "Connection lost" banner that stood above every page was removed (12 December 2026): it crowded the pages. Who is
      // out of contact is still on Live Tracking and App Diagnostics.
      const [heartbeats]=await Promise.allSettled([request('/api/v1/tracking-heartbeats')]);
      if(!active)return;
      if(heartbeats.status==='fulfilled'&&Array.isArray(heartbeats.value))setTrackingHeartbeats(heartbeats.value);
    };
    void refresh();
    const interval=window.setInterval(()=>void refresh(),30000);
    return ()=>{active=false;window.clearInterval(interval);};
  },[token,me?.id,activeCompanyId]);
  useEffect(()=>{
    if(tab==='documents')setTab('vehicles');
    if(tab==='vehicle-cleaning'){setHandoverView('cleaning');setTab('handover');}
  },[tab]);
  // A custom role: a page it leaves out is never the page in view (a remembered tab, a link from another page). Go to the first
  // page the role includes, or to the person's own account when it includes none.
  useEffect(()=>{
    if(!me?.permissions||can(me.permissions,tab))return;
    const first=ROLE_PAGES.map(([page])=>page).find(page=>can(me.permissions,page));
    setTab((first||'my-account') as typeof tab);
  },[me?.permissions,tab]);
  // SOS: the open alerts of the company in view, read every 20 seconds, for the red strip at the top of every page.
  const [openSos,setOpenSos]=useState<SosAlert[]>([]);
  const [sosTick,setSosTick]=useState(0);
  useEffect(()=>{
    if(!me||!token||!activeCompanyId||!['super_admin','company_admin','fleet_manager','representative'].includes(me.role)||!can(me.permissions,'sos-alerts')){setOpenSos([]);return;}
    let active=true;
    const read=()=>{
      if(document.hidden)return;
      request(`/api/v1/fleet/sos-alerts?open_only=true&company_id=${encodeURIComponent(activeCompanyId)}`)
        .then(result=>{if(active)setOpenSos(sortAlerts((result as {alerts?:SosAlert[]}).alerts||[]));}).catch(()=>{/* the last list read stays */});
    };
    read();
    const interval=window.setInterval(read,20000);
    return ()=>{active=false;window.clearInterval(interval);};
  },[token,me?.id,activeCompanyId,sosTick]);
  // Queues are measured on the phone at the instant of the latest *successful*
  // heartbeat. They are NOT live estimates while the device is disconnected.
  function lastReportedQueue(row:TrackingHeartbeatRow|undefined,key:'queued_gps_points'|'queued_safety_events'|'queued_trips'){
    if(!row||row[key]==null)return '—';
    const fresh=Date.now()-new Date(row.received_at).getTime()<=90000;
    return `${row[key]}${fresh?'':' *'}`;
  }
  const [privacyAudit,setPrivacyAudit]=useState<PrivacyAuditRow[]>([]);
  type PrivacyRequestRow={id:number;company_id:number;driver_id:number;company_name:string;driver_name:string;status:string;reason:string;requested_at:string;decided_at:string|null};
  const [privacyRequests,setPrivacyRequests]=useState<PrivacyRequestRow[]>([]);
  async function loadPrivacyRequests(){try{const rows=await request('/api/v1/fleet/privacy-requests');setPrivacyRequests(Array.isArray(rows)?rows:[]);}catch(e){setPrivacyError(String(e));}}
  async function privacyRequestAction(id:number,action:'approve'|'reject'|'revoke'){
   try{await request(`/api/v1/fleet/privacy-requests/${id}/${action==='revoke'?'revoke':'decision'}`,{method:'POST',...(action==='revoke'?{}:{body:JSON.stringify({approve:action==='approve'})})});await loadPrivacyRequests();}catch(e){setPrivacyError(String(e));}
  }

  const [privacySection,setPrivacySection]=useState('requests');
  const [privacyLoading,setPrivacyLoading]=useState(false);
  const [privacyError,setPrivacyError]=useState('');
  type AuditFilter = {company:string;driver:string;action:string};
  const defaultAuditFilter:AuditFilter = {company:'',driver:'',action:'all'};
  const [privacyFilter,setPrivacyFilter]=useState<AuditFilter>({...defaultAuditFilter});
  const [notificationFilter,setNotificationFilter]=useState<AuditFilter>({...defaultAuditFilter});
  const [phonePeriod,setPhonePeriod]=useState<PhonePeriod>({...emptyPhonePeriod});
  const [privacyApplied,setPrivacyApplied]=useState<AuditFilter|null>(null);
  const [notificationApplied,setNotificationApplied]=useState<AuditFilter|null>(null);
  const [phoneApplied,setPhoneApplied]=useState<PhonePeriod|null>(null);
  async function loadPrivacyAudit(){
    setPrivacyLoading(true);setPrivacyError('');
    try{
      const [rows,notifications,safety,heartbeats]=await Promise.all([request('/api/v1/privacy-audit?limit=500'),request('/api/v1/notification-audit?limit=500'),request('/api/v1/safety-observations?limit=500'),request('/api/v1/tracking-heartbeats')]);
      setTrackingHeartbeats(Array.isArray(heartbeats)?heartbeats:[]);setPrivacyAudit(Array.isArray(rows)?rows:[]);setNotificationAudit(Array.isArray(notifications)?notifications:[]);setSafetyObservations(Array.isArray(safety)?safety:[]);
    }catch(err){setPrivacyError(String(err));setPrivacyAudit([]);setNotificationAudit([]);setSafetyObservations([]);}
    finally{setPrivacyLoading(false);}
  }
  useEffect(()=>{if(tab==='privacy-audit'&&me){setPrivacyApplied(null);setNotificationApplied(null);setPhoneApplied(null);void loadPrivacyAudit();void loadPrivacyRequests();}},[tab,me?.id]);
  function matchesAudit(r:{company_id:number;driver_id:number},filter:AuditFilter|null){
    return !!activeCompanyId && !!filter && !!filter.driver && String(r.company_id)===activeCompanyId && String(r.driver_id)===filter.driver;
  }
  const privacyVisible=privacyAudit.filter(r=>matchesAudit(r,privacyApplied)&&(privacyApplied?.action==='all'||(privacyApplied?.action==='enabled')===r.privacy_enabled));
  const notificationVisible=notificationAudit.filter(r=>matchesAudit(r,notificationApplied)&&(notificationApplied?.action==='all'||(notificationApplied?.action==='enabled')===r.notifications_enabled));
  const phoneVisible=phoneUseInPeriod(safetyObservations.filter(r=>String(r.company_id)===activeCompanyId),phoneApplied);
  function auditControls(filter:AuditFilter,setFilter:React.Dispatch<React.SetStateAction<AuditFilter>>,apply:(value:AuditFilter|null)=>void,showAction:boolean){
    const allCompanies=false;
    return <div className="entry-form">

      <label>{lang==='en'?'Driver':'السائق'}<select value={filter.driver} onChange={e=>{setFilter(v=>({...v,driver:e.target.value}));apply(null);}} disabled={allCompanies&&!filter.company}><option value="">{lang==='en'?'Select driver':'اختر السائق'}</option>{drivers.filter(d=>String(d.company_id)===activeCompanyId).map(d=><option key={d.id} value={d.id}>{d.full_name}</option>)}</select></label>
      {showAction&&<label>{lang==='en'?'Action':'الإجراء'}<select value={filter.action} onChange={e=>{setFilter(v=>({...v,action:e.target.value}));apply(null);}}><option value="all">{lang==='en'?'All actions':'جميع الإجراءات'}</option><option value="enabled">{lang==='en'?'Enabled':'مفعّل'}</option><option value="disabled">{lang==='en'?'Disabled':'معطّل'}</option></select></label>}
      <button type="button" className="primary" disabled={!filter.driver||privacyLoading} onClick={()=>apply({...filter})}>{lang==='en'?'Search':'بحث'}</button>
      <button type="button" className="refresh" onClick={()=>{setFilter({...defaultAuditFilter,company:activeCompanyId});apply(null);}}>{lang==='en'?'Clear':'مسح'}</button>
    </div>;
  }
  function exportPrivacyAudit(){
    const headers=['Event ID','Company ID','Driver ID','Vehicle ID','Action','Selected at','Received at'];
    const cells=privacyVisible.map(r=>[r.event_id,r.company_id,r.driver_id,r.vehicle_id??'',r.privacy_enabled?'Enabled':'Disabled',r.selected_at,r.received_at]);
    const csv=[headers,...cells].map(row=>row.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(',')).join('\r\n');
    const url=URL.createObjectURL(new Blob(['\uFEFF'+csv],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download='nuqati-privacy-audit.csv';link.click();URL.revokeObjectURL(url);
  }

  const [currentOdometerVehicle,setCurrentOdometerVehicle]=useState('all');
  const [currentOdometerMin,setCurrentOdometerMin]=useState('');
  const [currentOdometerMax,setCurrentOdometerMax]=useState('');
  const [odometerHistoryVehicle,setOdometerHistoryVehicle]=useState('all');
  const [odometerHistorySource,setOdometerHistorySource]=useState('all');
  const [odometerHistoryFrom,setOdometerHistoryFrom]=useState('');
  const [odometerHistoryTo,setOdometerHistoryTo]=useState('');
  const [odometerHistorySearched,setOdometerHistorySearched]=useState(false);
  const [odometerHistoryLoading,setOdometerHistoryLoading]=useState(false);
  const clearOdometerSearch=()=>{setOdometerHistorySearched(false);setOdometerRecords([]);};
  async function loadOdometerHistory(){
    if(odometerHistoryFrom&&odometerHistoryTo&&new Date(odometerHistoryFrom)>new Date(odometerHistoryTo)){
      setMessage(lang==='ar'?'يجب أن يكون تاريخ البداية قبل تاريخ النهاية':'Start date/time must be before end date/time');return;
    }
    setOdometerHistorySearched(false);setOdometerRecords([]);setOdometerHistoryLoading(true);
    try {
      const qs=new URLSearchParams();
      if(odometerHistoryVehicle!=='all')qs.set('vehicle_id',odometerHistoryVehicle);
      if(odometerHistorySource!=='all')qs.set('source',odometerHistorySource);
      if(odometerHistoryFrom)qs.set('from_time',new Date(odometerHistoryFrom).toISOString());
      if(odometerHistoryTo)qs.set('to_time',new Date(odometerHistoryTo).toISOString());
      const rows=await fetchAllPages('/api/v1/odometer-readings?'+qs.toString());
      setOdometerRecords(Array.isArray(rows)?rows:[]);setOdometerHistorySearched(true);
    }catch(err){setMessage('Could not search odometer history: '+String(err));}
    finally{setOdometerHistoryLoading(false);}
  }
  useEffect(()=>{clearOdometerSearch();},[tab,me?.id,listCompany]);
  const [reading,setReading] = useState('');
  const [source,setSource] = useState('MANUAL');
  type Schedule = {id:number;vehicle_id:number;service_type:string;interval_km:number;last_service_km:number;next_due_km:number;current_odometer_km:number|null;remaining_km:number|null;status:string};
  const [schedules,setSchedules] = useState<Schedule[]>([]);
  const [maintenanceVehicle,setMaintenanceVehicle] = useState('');
  type DriverServiceAnswer={driver_id:number;driver_name:string;vehicle_id:number;service_type:string;knowledge:string;reading_type:string|null;reading_km:number|null;interval_km:number|null;submitted_at:string};
  const [driverServiceHistory,setDriverServiceHistory]=useState<DriverServiceAnswer[]>([]);
  useEffect(()=>{
   if(tab!=='maintenance'||!maintenanceVehicle||!token){setDriverServiceHistory([]);return;}
   let valid=true;
   request(`/api/v1/maintenance/driver-history?vehicle_id=${encodeURIComponent(maintenanceVehicle)}`)
    .then((rows:DriverServiceAnswer[])=>{if(valid)setDriverServiceHistory(Array.isArray(rows)?rows:[]);})
    .catch(()=>{if(valid)setDriverServiceHistory([]);});
   return()=>{valid=false;};
  },[tab,maintenanceVehicle,token]);
  const [serviceType,setServiceType] = useState('ENGINE_OIL');
  const [interval,setInterval] = useState('5000');
  const [lastService,setLastService] = useState('0');
  const [warningBefore,setWarningBefore] = useState('500');
  async function request(path:string, options?:RequestInit) {
    const send=(bearer:string)=>fetch(`${API}${path}`, {headers:{'Content-Type':'application/json',...(bearer?{Authorization:`Bearer ${bearer}`} : {}),...(options?.headers||{})},...options});
    let r = await send(token);
    // The access token lasts 8 hours: with "Keep me signed in" a refused request is retried once with a fresh one.
    if(r.status===401&&token){const fresh=await resumeKeptSession();if(fresh)r=await send(fresh);}
    if(r.status===402){setBillingTick(t=>t+1);throw new Error(lockedMessage(lang));}
    if(!r.ok) { const body = await r.json().catch(()=>({})); throw new Error(body.detail || `HTTP ${r.status}`); }
    return r.json();
  }
  async function fetchAllPages(path:string) {
    const results:any[]=[];
    for(let offset=0;offset<1000000;offset+=500){
      const join=path.includes('?')?'&':'?';
      const page=await request(`${path}${join}limit=500&offset=${offset}`);
      if(!Array.isArray(page))throw Error('Unexpected paginated response');
      results.push(...page);
      if(page.length<500)return results;
    }
    throw Error('Fleet data exceeded safe pagination limit; narrow your selection.');
  }
  async function load() {
    try {
      // with a custom role the overview and the maintenance list may not be his to read: the rest still loads
      const limitedRole=Boolean(me?.permissions);
      const [s,c,v,d,m] = await Promise.all([limitedRole&&!can(me?.permissions,'overview')?Promise.resolve(null):request('/api/v1/dashboard'),request('/api/v1/companies'),fetchAllPages('/api/v1/vehicles'),fetchAllPages('/api/v1/drivers'),limitedRole&&!can(me?.permissions,'maintenance')&&!can(me?.permissions,'vehicles')?Promise.resolve([]):request('/api/v1/maintenance-schedules')]);
      if(s)setStats(s); setCompanies(c); setVehicles(v); setDrivers(d); setSchedules(m); if(me?.role==='super_admin'||me?.role==='company_admin'||me?.role==='fleet_manager'){if(can(me?.permissions,'drivers')||can(me?.permissions,'passengers'))loadDriverLinks();if(can(me?.permissions,'users'))loadUsers();} setMessage('');
      if(!readingVehicle && v[0]) setReadingVehicle(String(v[0].id));
    } catch(err) { setMessage(String(err)); }
  }
  // a password an administrator chose: nothing is loaded until the person has chosen their own (the server refuses it meanwhile)
  useEffect(()=>{if(!token)return;request('/api/v1/auth/me').then((user:Me)=>{adoptUser(user);if(!mustChooseOwnPassword(user))return load();}).catch(()=>signOut());},[token]);
  async function loadUsers(){try{setUsers(await request('/api/v1/users'));}catch(err){setMessage(String(err));}}
  async function loadDriverLinks(){try{setDriverLinks(await request('/api/v1/driver-accounts'));}catch(err){setMessage(String(err));}}
  async function linkDriver(driverId:number){
    const selection=linkSelection[driverId];if(!selection?.user_id){setMessage('Select a driver login account');return;}
    try{await request(`/api/v1/drivers/${driverId}/account-link`,{method:'PUT',body:JSON.stringify({user_id:Number(selection.user_id),vehicle_id:selection.vehicle_id?Number(selection.vehicle_id):null})});await load();await loadDriverLinks();setMessage('Driver login linked. Reopen the Android app.');}catch(err){setMessage(String(err));}
  }

  // Users & Access ⋮ menu: an invitation while the account waits, a sign-in reminder once it is active (the server tells which it sent).
  async function mailUser(u:{id:number}){
    try{
      const result=await request(`/api/v1/invitations/${u.id}/resend`,{method:'POST'});
      setMessage(result.status==='reminder_sent'?'Sign-in reminder sent to the active user.':'Invitation sent to the selected user.');
      await loadUsers();
    }catch(err){setMessage(String(err));}
  }
  function beginUserEdit(u:Me&{is_active:boolean}){
    setCreatingUser(false);setTab('users');setEditingUserId(u.id);setMessage('');
  }
  // Adding a user opens the same page that edits one, with nothing filled in (src/UserEditPage.tsx, rules in src/userFormUi.ts).
  function beginUserCreate(){
    if(!activeCompanyId){setMessage(lang==='en'?'Select a company in the top bar first.':'اختر الشركة من الشريط العلوي أولاً.');return;}
    setEditingUserId(null);setCreatingUser(true);setTab('users');setMessage('');
  }
  async function createUserFromEditor(user:NewUser){
    await request('/api/v1/invitations',{method:'POST',body:JSON.stringify(user)});
    setCreatingUser(false);await loadUsers();
    setMessage(lang==='en'?'User created and invitation email sent. The user must set a password to activate the account.':'تم إنشاء المستخدم وإرسال دعوة التفعيل بالبريد الإلكتروني. على المستخدم تعيين كلمة مرور لتفعيل الحساب.');
  }
  async function saveUserEdit(changes:UserUpdate){
    if(editingUserId===null)throw Error('No user selected');
    await request(`/api/v1/users/${editingUserId}`,{method:'PATCH',body:JSON.stringify(changes)});
    setEditingUserId(null);await loadUsers();
    setMessage(lang==='en'?'All user changes saved successfully.':'تم حفظ جميع تعديلات المستخدم بنجاح.');
  }
  // Helping someone who cannot sign in (backend/app/features/auth_accounts.py): a reset link by e-mail, or lifting the block that
  // too many attempts set. The link itself is never shown here: only the person who reads that mailbox can use it.
  async function sendResetLink(u:{id:number;email:string;full_name:string}){
    if(!window.confirm(lang==='en'?`E-mail ${u.full_name} a link to choose a new password?`:`إرسال رابط لاختيار كلمة مرور جديدة إلى ${u.full_name}؟`))return;
    try{const result=await request(`/api/v1/users/${u.id}/send-password-reset`,{method:'POST'});setMessage(resetSentText(result.email||u.email,lang));}catch(err){setMessage(String(err));}}
  async function unlockSignIn(id:number){try{const result=await request(`/api/v1/users/${id}/unlock-sign-in`,{method:'POST'});setMessage(unlockedText(Number(result.cleared)||0,lang));}catch(err){setMessage(String(err));}}
  async function deactivate(id:number){if(!window.confirm('Deactivate this user?'))return;try{await request(`/api/v1/users/${id}/deactivate`,{method:'PATCH'});await loadUsers();}catch(err){setMessage(String(err));}}
  function adminEdit(kind:'users'|'companies'|'drivers'|'vehicles',id:number,field:string,current:string|number|null){
    setInlineEdit({kind,id,field,value:String(current??'')});
  }
  async function saveInlineEdit(){
    if(!inlineEdit)return;
    const {kind,id,field,value}=inlineEdit;
    const data:Record<string,string|number|null|boolean>={};
    data[field]=['company_id','assigned_driver_id','year'].includes(field)?(value?Number(value):null):field==='is_active'?value.toLowerCase()==='true':value;
    try{if(kind==='vehicles'&&field==='odometer_km'){await request(`/api/v1/vehicles/${id}/odometer-correction`,{method:'POST',body:JSON.stringify({reading_km:Number(value),reason:'Administrator corrected odometer from vehicle editor'})});}else{await request(`/api/v1/${kind}/${id}`,{method:'PATCH',body:JSON.stringify(data)});}setInlineEdit(null);await load();if(kind==='users')await loadUsers();setMessage('Updated successfully');}
    catch(err){setMessage(String(err));}
  }
  const searchMatches=(...parts:unknown[])=>parts.some(v=>String(v??'').toLocaleLowerCase().includes(listSearch.trim().toLocaleLowerCase()));
  const visibleVehicles=vehicles.filter(v=>(listCompany==='all'||String(v.company_id)===listCompany)&&searchMatches(v.plate_number,v.make_model,v.year,v.door_number,v.odometer_km,companies.find(c=>c.id===v.company_id)?.name,drivers.find(d=>d.id===v.assigned_driver_id)?.full_name)&& (listStatus==='all'||(listStatus==='assigned'?!!v.assigned_driver_id:!v.assigned_driver_id)));
  const visibleDrivers=drivers.filter(d=>(listCompany==='all'||String(d.company_id)===listCompany)&&(listStatus==='all'||d.status===listStatus)&&searchMatches(d.full_name,d.phone,d.status,companies.find(c=>c.id===d.company_id)?.name,vehicles.find(v=>v.assigned_driver_id===d.id)?.plate_number));
  const visibleVehicleRows=(!vehicleViewCompany&&!vehicleViewSearch.trim()?[]:vehicles.filter(v=>
    (!vehicleViewCompany||String(v.company_id)===vehicleViewCompany)&&
    (vehicleViewStatus==='all'||(vehicleViewStatus==='assigned'?!!v.assigned_driver_id:!v.assigned_driver_id))&&
    (vehicleViewClass==='all'||v.vehicle_class===vehicleViewClass)&&
    (vehicleViewState==='all'||readStatus(v.status)===vehicleViewState)&&
    [v.plate_number,v.make_model,v.door_number,drivers.find(d=>d.id===v.assigned_driver_id)?.full_name].some(x=>String(x??'').toLocaleLowerCase().includes(vehicleViewSearch.trim().toLocaleLowerCase()))));
  // The Passengers page lists the accounts made as passengers; the Drivers page lists everyone else.
  const visibleDriverRows=(!driverViewCompany&&!driverViewSearch.trim()?[]:drivers.filter(d=>
    ((d.kind==='passenger')===(tab==='passengers'))&&
    (!driverViewCompany||String(d.company_id)===driverViewCompany)&&
    (driverViewStatus==='all'||d.status===driverViewStatus)&&
    [d.full_name,d.phone,vehicles.find(v=>v.assigned_driver_id===d.id)?.plate_number].some(x=>String(x??'').toLocaleLowerCase().includes(driverViewSearch.trim().toLocaleLowerCase()))));
  const visibleAssistRows=assistTickets.filter(t=>{
    if(String(t.company_id)!==assistCompany|| (assistStatus!=='all'&&t.status!==assistStatus))return false;
    const text=`${t.driver_name} ${t.plate_number||''} ${t.description} ${t.category}`.toLocaleLowerCase();
    if(!text.includes(assistSearch.trim().toLocaleLowerCase()))return false;
    const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Riyadh',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(t.created_at));
    return (!assistFrom||day>=assistFrom)&&(!assistTo||day<=assistTo);
  });
  const visibleSchedules=schedules.filter(m=>(listCompany==='all'||String(vehicles.find(v=>v.id===m.vehicle_id)?.company_id)===listCompany)&&(listStatus==='all'||m.status===listStatus)&&searchMatches(m.service_type,m.status,vehicles.find(v=>v.id===m.vehicle_id)?.plate_number,companies.find(c=>c.id===vehicles.find(v=>v.id===m.vehicle_id)?.company_id)?.name));
  async function loadOverview(){
    const version=++overviewReportVersion.current;
    try{const q=new URLSearchParams({from_at:`${overviewApplied.from}T${overviewApplied.fromTime}:00Z`,to_at:new Date(new Date(`${overviewApplied.to}T${overviewApplied.toTime}:00Z`).getTime()+60000).toISOString()});if(overviewCompany)q.set('company_id',overviewCompany);else if(me?.role==='super_admin')return;const result=await request(`/api/v1/fleet/overview/daily?${q}`);if(version===overviewReportVersion.current){setOverviewData(result);setOverviewError('');}}catch(e){if(version===overviewReportVersion.current)setOverviewError(String(e));}
  }
  // Historical report filters must not determine the real-time vehicle motion snapshot.
  // Poll the lightweight live endpoint separately from the daily report aggregates.
  useEffect(()=>{
    if(!token||!me||tab!=='overview'||(me.role==='super_admin'&&!overviewCompany))return;
    let active=true;
    const update=async()=>{
      try{
        const q=new URLSearchParams();if(overviewCompany)q.set('company_id',overviewCompany);
        const motion=await request(`/api/v1/fleet/overview/motion?${q}`);
        if(active){setOverviewData((prev:any)=>prev?{...prev,motion}:prev);setOverviewMotionError('');}
      }catch(e){if(active){setOverviewMotionError(String(e));}}
    };
    void update();const timer=window.setInterval(()=>void update(),30000);
    return()=>{active=false;window.clearInterval(timer);};
  },[token,me?.id,tab,overviewCompany]);
  useEffect(()=>{
    if(!token||!me||tab!=='overview')return;
    setOverviewData(null);void loadOverview();const timer=window.setInterval(()=>void loadOverview(),60000);
    return()=>{overviewReportVersion.current++;window.clearInterval(timer);};
  },[token,me?.id,tab,overviewApplied,overviewCompany,stats.trips_active]);
  async function adminDelete(kind:'users'|'drivers'|'vehicles'|'maintenance-schedules',id:number){
    if(!window.confirm(`Delete ${kind} #${id}? Historical trip records cannot be deleted individually; archive the driver or permanently delete the company if needed.`))return;
    try{await request(`/api/v1/${kind}/${id}`,{method:'DELETE'});await load();if(kind==='users')await loadUsers();setMessage('Deleted successfully');}catch(err){setMessage(String(err));}
  }
  async function removeCompany(id:number){try{
    const preview=await request(`/api/v1/companies/${id}/deletion-preview`);
    const counts=Object.entries(preview.counts).map(([key,value])=>`${key}: ${value}`).join('\n');
    const confirmedName=window.prompt(`PERMANENTLY DELETE company #${id}: ${preview.company_name}\n\nALL linked records will be erased.\n\n${counts}\n\nFirst: type the exact company name:`);
    if(confirmedName===null)return;
    if(confirmedName!==preview.company_name){setMessage('Name did not match. Nothing deleted.');return;}
    const word=window.prompt('Second: type DELETE in uppercase to confirm irreversible deletion:');
    if(word!=='DELETE'){setMessage('Deletion cancelled.');return;}
    let backupReference: string | null = null;
    if(preview.requires_backup){
      backupReference=window.prompt('Third: enter the exact verified OFF-SERVER database backup reference configured by the operator in Coolify:');
      if(!backupReference){setMessage('Backup reference required. Nothing deleted.');return;}
    }else{
      if(!window.confirm('Deletion is permanent and recovery may be impossible. Continue?'))return;
    }
    if(!window.confirm(`FINAL WARNING: Permanently delete ${preview.company_name} and ALL associated data?`))return;
    await request(`/api/v1/companies/${id}/permanent-delete`,{method:'POST',body:JSON.stringify({confirm_name:confirmedName,confirm_word:word,backup_reference:backupReference})});
    await load();await loadUsers();setMessage('Company permanently deleted. Audit entry recorded.');
  }catch(err){setMessage(String(err));}}

  // The driver-app features chosen while adding a company: sent right after the company is made, only when something is off.
  const [newCompanyFeatures,setNewCompanyFeatures]=useState<Features>(allFeaturesOn());
  const [newCompanyPeriod,setNewCompanyPeriod]=useState<ScorePeriod>('weekly');
  async function addCompany(e:React.FormEvent) { e.preventDefault(); try {
    const made=await request('/api/v1/companies',{method:'POST',body:JSON.stringify(createBody(companyName,companyType))});
    let featuresNote='';
    if(featuresOff(newCompanyFeatures).length||newCompanyPeriod!=='weekly'){
      try{await request(`/api/v1/companies/${made.id}/app-features`,{method:'PUT',body:JSON.stringify(featuresBody(newCompanyFeatures,newCompanyPeriod))});}
      catch(err){featuresNote=(lang==='en'?' The app features were not saved; set them in the company editor. ':' لم تُحفظ ميزات التطبيق؛ اضبطها من صفحة تعديل الشركة. ')+String(err);}
    }
    setNewCompanyFeatures(allFeaturesOn());setNewCompanyPeriod('weekly');
    await load(); setMessage(accountAddedMessage(companyType,lang)+featuresNote); } catch(err) {setMessage(String(err));} }
  useEffect(()=>{if((tab==='drivers'||tab==='passengers')&&me)void loadDriverExtras();},[tab,me?.id]);
  async function addReading(e:React.FormEvent) { e.preventDefault(); if(!readingVehicle || !vehicles.length) {setMessage(lang==='en'?'Add a vehicle first.':'أضف سيارة أولًا.'); return;} const v=vehicles.find(x=>x.id===Number(readingVehicle)); if(!v) return; try { await request('/api/v1/odometer-readings',{method:'POST',body:JSON.stringify({company_id:v.company_id,vehicle_id:v.id,reading_km:Number(reading),source,note:'Entered from Nuqati dashboard'})}); await load(); clearOdometerSearch(); setMessage(lang==='en'?'Odometer reading saved.':'تم حفظ قراءة العداد.'); setReading(''); } catch(err) {setMessage(String(err));} }
  async function saveSchedule(e:React.FormEvent) { e.preventDefault(); const v=vehicles.find(x=>x.id===Number(maintenanceVehicle)); if(!v) {setMessage(lang==='en'?'Choose a vehicle first.':'اختر سيارة أولًا.');return;} try {await request('/api/v1/maintenance-schedules',{method:'PUT',body:JSON.stringify({company_id:v.company_id,vehicle_id:v.id,service_type:serviceType,interval_km:Number(interval),last_service_km:Number(lastService),warning_before_km:Number(warningBefore)})});await load();setMessage(lang==='en'?'Maintenance schedule saved.':'تم حفظ جدول الصيانة.');}catch(err){setMessage(String(err));}}
  async function requestNewLivePosition(vehicleId:number|null=liveVehicleId){
    if(!vehicleId)return;
    try{const result=await request(`/api/v1/fleet/live-position-request/${vehicleId}`,{method:'POST'});
      setLiveRequestMessage(lang==='en'?`Request sent. Awaiting the Driver app; expires ${new Date(result.expires_at).toLocaleTimeString()}.`:'تم إرسال الطلب. بانتظار تطبيق السائق.');
    }catch(e){setLiveRequestMessage(String(e));}
  }
  async function saveLiveEventKinds(){
    const cid=me?.role==='super_admin'?reportCompany:String(me?.company_id||'');
    if(!cid)return;
    try{await request(`/api/v1/fleet/live-active-events?company_id=${cid}`,{method:'PUT',body:JSON.stringify({event_types:liveActiveKinds})});setLiveRequestMessage(lang==='en'?'Active event configuration saved.':'تم حفظ إعداد الأحداث النشطة.');void fetchLiveSnapshot();}catch(e){setLiveRequestMessage(String(e));}
  }
  const liveVehicleCount=Array.isArray(liveSnapshot?.positions)?liveSnapshot.positions.length:0;
  async function fetchLiveSnapshot(){
    const cid=me?.role==='super_admin'?reportCompany:String(me?.company_id||'');
    if(!cid)return;
    try{const data=await request(`/api/v1/fleet/live-snapshot?company_id=${encodeURIComponent(cid)}&minutes=30`);
      setLiveSnapshot(data);setLiveFetchedAt(Date.now());setLiveError('');setLiveActiveKinds(data.active_event_kinds||[]);
    }catch(e){setLiveError(String(e));}
  }
  useEffect(()=>{
    if(tab!=='live-tracking'||!me||(me.role==='super_admin'&&!reportCompany)){setLiveSnapshot(null);return;}
    void fetchLiveSnapshot();
    // Every 10 s for a fleet of up to 60 vehicles, every 20 s for a larger one (the snapshot costs the server a few reads per vehicle),
    // and not at all while the browser tab is hidden. It was every 30 s.
    const every=liveVehicleCount>60?20000:10000;
    const tick=window.setInterval(()=>{if(!document.hidden)void fetchLiveSnapshot();},every);
    const clock=window.setInterval(()=>setLiveNow(Date.now()),1000);
    const shown=()=>{if(!document.hidden)void fetchLiveSnapshot();};
    document.addEventListener('visibilitychange',shown);
    return ()=>{window.clearInterval(tick);window.clearInterval(clock);document.removeEventListener('visibilitychange',shown);};
  },[tab,me?.id,reportCompany,liveVehicleCount>60]);
  // One company-scoped snapshot drives the status counts, sorted list and map.
  // Use the backend's freshness-aware state; do not infer motion from an old speed.
  const livePositions = useMemo<LivePosition[]>(()=>{
    const rows:LivePosition[]=Array.isArray(liveSnapshot?.positions)?liveSnapshot.positions:[];
    const timestamp=(value:string|null)=>{
      const parsed=value?Date.parse(value):NaN;
      return Number.isFinite(parsed)?parsed:-Infinity;
    };
    return [...rows].sort((a,b)=>timestamp(b.recorded_at)-timestamp(a.recorded_at) || a.plate.localeCompare(b.plate) || a.vehicle_id-b.vehicle_id);
  },[liveSnapshot]);
  const liveMovingCount=livePositions.filter(p=>p.state==='moving').length;
  const liveStationaryCount=livePositions.filter(p=>p.state==='stationary').length;
  const liveUnknownCount=livePositions.length-liveMovingCount-liveStationaryCount;
  const visibleLivePositions=useMemo(()=>{
    const search=fleetVehicleSearch.trim().toLocaleLowerCase();
    const group=(p:LivePosition)=>p.state==='moving'?0:p.state==='stationary'?1:2;
    const rows=livePositions.filter(p=>(liveMotionFilter==='all'||(liveMotionFilter==='offline'?group(p)===2:p.state===liveMotionFilter))
      &&(!search||`${p.plate} ${p.driver_name||''}`.toLocaleLowerCase().includes(search)));
    // livePositions arrives newest first. "Moving first" keeps that order inside each group; "plate" is alphabetical.
    // "Nearest": a point was chosen on the map, so the nearest vehicle comes first and those without a position last.
    if(livePin){
      const far=(p:LivePosition)=>typeof p.latitude==='number'&&typeof p.longitude==='number'?distanceKm(livePin[0],livePin[1],p.latitude,p.longitude):Infinity;
      return [...rows].sort((a,b)=>far(a)-far(b));
    }
    if(liveSort==='moving')return [...rows].sort((a,b)=>group(a)-group(b));
    if(liveSort==='plate')return [...rows].sort((a,b)=>a.plate.localeCompare(b.plate));
    return rows;
  },[livePositions,liveMotionFilter,fleetVehicleSearch,liveSort,livePin]);
  // Drivers with an active event in the snapshot's window: their row carries a mark.
  const liveEventCounts=useMemo(()=>{
    const counts=new Map<number,number>();
    for(const e of (Array.isArray(liveSnapshot?.events)?liveSnapshot.events:[]) as {driver_id:number;layer:string}[])if(e.layer==='active')counts.set(e.driver_id,(counts.get(e.driver_id)||0)+1);
    return counts;
  },[liveSnapshot]);
  // The newest events of the snapshot (the last 30 minutes), for the Events list: active ones, and reference ones when that layer is on.
  const liveFeed=useMemo(()=>{
    const rows=(Array.isArray(liveSnapshot?.events)?liveSnapshot.events:[]) as {id:number;driver_id:number;type:string;latitude:number;longitude:number;recorded_at:string;value:number;layer:string}[];
    return rows.filter(e=>e.layer==='active'||liveShowPassive).sort((a,b)=>Date.parse(b.recorded_at)-Date.parse(a.recorded_at)).slice(0,60);
  },[liveSnapshot,liveShowPassive]);
  // The legend: how many events of each kind the map could show now (the snapshot's, or the selected vehicle's trip).
  const liveMarkCounts=useMemo(()=>countByGroup(liveTrail?liveTrail.events.map(e=>e.type):liveFeed.filter(e=>e.layer==='active'?liveShowActive:liveShowPassive).map(e=>e.type)),[liveTrail,liveFeed,liveShowActive,liveShowPassive]);
  const liveUpdatedSeconds=liveFetchedAt===null?null:Math.max(0,Math.round((liveNow-liveFetchedAt)/1000));
  const displayedLiveVehicleId=liveVehicleId!==null&&visibleLivePositions.some(p=>p.vehicle_id===liveVehicleId)?liveVehicleId:null;
  const selectedLivePosition=displayedLiveVehicleId!==null?visibleLivePositions.find(p=>p.vehicle_id===displayedLiveVehicleId)||null:null;
  // "Follow" belongs to one vehicle: choosing another one, or none, ends it.
  useEffect(()=>{setLiveFollow(false);setLiveTrail(null);setLiveReplay(null);},[displayedLiveVehicleId]);
  const chooseLiveMotion=(motion:LiveMotionFilter)=>{
    setLiveMotionFilter(previous=>previous===motion?'all':motion);
    setLiveVehicleId(null);
  };
  const clearLiveFilters=()=>{setLiveMotionFilter('all');setFleetVehicleSearch('');setLiveVehicleId(null);};
  const visibleMaintenanceSchedules=schedules.filter(m=>{
    if(String(m.vehicle_id)!==maintenanceVehicle)return false;
    if(maintenanceStatus!=='all'&&m.status!==maintenanceStatus)return false;
    const v=vehicles.find(vehicle=>vehicle.id===m.vehicle_id);
    return !maintenanceSearch.trim()||[v?.plate_number,v?.make_model,m.service_type,m.status].some(value=>String(value||'').toLowerCase().includes(maintenanceSearch.trim().toLowerCase()));
  });
  const companyTabList:[ 'list'|'wallet',string,string][]=[['list','🏢',lang==='en'?'Companies':'الشركات'],['wallet','💳',lang==='en'?'Wallet cards':'بطاقات المحفظة']];
  const companiesTabs=<div className="nq-page-tabs" role="tablist" aria-label={lang==='en'?'Companies':'الشركات'}>
    {companyTabList.map(([id,icon,text])=><button key={id} type="button" role="tab" aria-selected={companiesView===id} className={companiesView===id?'is-on':''} onClick={()=>setCompaniesView(id)}><span aria-hidden="true">{icon}</span> {text}</button>)}
  </div>;
  const nav = [{id:'overview',emoji:'📊',label:label('overview','Overview','نظرة عامة'),icon:Activity},{id:'admin',emoji:'🛡️',label:lang==='en'?'Admin dashboard':'لوحة الإدارة',icon:Shield},{id:'companies',emoji:'🏢',label:label('companies','Companies','الشركات'),icon:Building2},{id:'users',emoji:'🔑',label:label('users','Users & Access','المستخدمون والصلاحيات'),icon:UserCog},{id:'roles',emoji:'🗝️',label:lang==='en'?'Roles & Access':'الأدوار والصلاحيات',icon:Shield},{id:'vehicles',emoji:'🚙',label:label('vehicles','Vehicles','السيارات'),icon:CarFront},{id:'drivers',emoji:'👥',label:label('drivers','Drivers','السائقون'),icon:Users},{id:'passengers',emoji:'🧑‍🤝‍🧑',label:label('passengers','Passengers','الركاب'),icon:Users},{id:'handover',emoji:'🔄',label:lang==='en'?'Vehicle Handover':'استلام وتسليم المركبات',icon:ShieldCheck},{id:'assignment-board',emoji:'🔗',label:lang==='en'?'Assignment Board':'لوحة ربط السائقين',icon:Users},{id:'messages',emoji:'📣',label:label('messages','Messages','الرسائل'),icon:Users},{id:'recognition',emoji:'🏆',label:label('recognition','Driver Recognition','تكريم السائقين'),icon:ShieldCheck},{id:'live-tracking',emoji:'📍',label:label('live-tracking','Live Tracking','التتبع المباشر'),icon:CarFront},{id:'live-video',emoji:'🎥',label:lang==='en'?'Live Video':'البث المباشر',icon:CarFront},{id:'video-gallery',emoji:'🎞️',label:lang==='en'?'Video Gallery':'معرض الفيديو',icon:Route},{id:'historical-tracking',emoji:'🗺️',label:label('historical-tracking','Historical Tracking','التتبع التاريخي'),icon:Route},{id:'passenger-trips',emoji:'🧍',label:label('passenger-trips','Passenger Trips','رحلات الراكب'),icon:Users},{id:'attendance',emoji:'🚌',label:label('attendance','Attendance Sheet','كشف الحضور'),icon:Clock3},{id:'sos-alerts',emoji:'🆘',label:label('sos-alerts','SOS Alerts','نداءات الاستغاثة'),icon:Shield},{id:'assistance',emoji:'🛠️',label:label('assistance','Workshop Requests','طلبات الورشة'),icon:Wrench},{id:'maintenance',emoji:'🔧',label:label('maintenance','Maintenance Alerts','تنبيهات الصيانة'),icon:Wrench},{id:'mobile-diagnostics',emoji:'📱',label:lang==='en'?'App Diagnostics':'تشخيص التطبيق',icon:Activity},{id:'safety',emoji:'🛡️',label:label('safety','Geofence Location','مواقع المناطق الجغرافية'),icon:ShieldCheck},{id:'driving-hours',emoji:'⏱️',label:lang==='en'?'Driving Hours':'ساعات القيادة',icon:Activity},{id:'journeys',emoji:'🧭',label:lang==='en'?'Journeys':'إدارة الرحلات',icon:Route},{id:'road-speed',emoji:'🛣️',label:lang==='en'?'Road Speed':'سرعة الطرق',icon:Activity},{id:'configuration',emoji:'⚙️',label:label('configuration','Configuration','الإعدادات'),icon:ShieldCheck},{id:'privacy-audit',emoji:'🔒',label:label('privacy-audit','Privacy Audit','سجل وضع الخصوصية'),icon:Shield},{id:'reports',emoji:'📈',label:label('reports','Fleet Reports','تقارير الأسطول'),icon:Route},{id:'settings',emoji:'🎨',label:label('settings','Branding & Language','الهوية واللغة'),icon:UserCog},{id:'billing',emoji:'💳',label:lang==='en'?'Subscription':'الاشتراك',icon:ShieldCheck},{id:'change-log',emoji:'🧾',label:lang==='en'?'Change Log':'سجل التغييرات',icon:Clock3},{id:'my-account',emoji:'👤',label:lang==='en'?'My Account':'حسابي',icon:UserCog}] as const;
  if(resetToken) return <div className="login-screen"><form className="login-card" onSubmit={completeRecovery}><h2>{lang==='en'?'Reset password':'إعادة تعيين كلمة المرور'}</h2><label>{lang==='en'?'New password (12+ characters)':'كلمة المرور الجديدة (12 حرفًا على الأقل)'}<input type="password" minLength={12} maxLength={128} autoComplete="new-password" required value={recoveryPassword} onChange={e=>setRecoveryPassword(e.target.value)}/></label><label>{lang==='en'?'Confirm new password':'تأكيد كلمة المرور'}<input type="password" minLength={12} maxLength={128} autoComplete="new-password" required value={recoveryConfirm} onChange={e=>setRecoveryConfirm(e.target.value)}/></label><button className="primary">{lang==='en'?'Change password':'تغيير كلمة المرور'}</button><div className="notice" role="status">{recoveryStatus}</div><a href="/">{lang==='en'?'Back to login':'العودة لتسجيل الدخول'}</a></form></div>;
  if(verifyEmailToken) return <div className="login-screen"><div className="login-card"><h2>{lang==='en'?'Confirm new email':'تأكيد البريد الإلكتروني الجديد'}</h2><p>{lang==='en'?'Confirm that this email belongs to you.':'أكد أن هذا البريد الإلكتروني يخصك.'}</p><button className="primary" onClick={completeEmailVerification}>{lang==='en'?'Confirm email':'تأكيد البريد'}</button><div className="notice" role="status">{recoveryStatus}</div><a href="/">{lang==='en'?'Back to login':'العودة لتسجيل الدخول'}</a></div></div>;
  if(inviteToken) return <div className="login-screen"><form className="login-card" onSubmit={acceptInvite}><img src={logo} alt="Nuqati"/><h2>Nuqati by Al-Riadah Workshop</h2><p>{lang==='en'?'Activate account':'تفعيل الحساب'}</p><label>New password (12+ characters)<input type="password" minLength={12} maxLength={128} autoComplete="new-password" required value={invitePassword} onChange={e=>setInvitePassword(e.target.value)}/></label><button className="primary">Activate account</button><div className="notice">{inviteStatus}</div>{inviteStatus.startsWith('Account activated')&&<a href="/">Go to login</a>}</form></div>;
  if((!token || !me) && mfaChallenge) return <TwoStepSignIn lang={lang} api={API} kind={mfaChallenge.kind} mfaToken={mfaChallenge.token} remember={keepSignedIn} logo={logo} onSignedIn={finishSignIn} onCancel={()=>setMfaChallenge(null)}/>;
  if(restoring&&!token) return <div className="login-screen"><div className="login-card" role="status" aria-live="polite"><img src={logo} alt="Solutions Workshop"/><h1>{lang==='en'?'NUQATI':'نقاطي'}</h1><p>{lang==='en'?'Opening your dashboard…':'جارٍ فتح لوحة التحكم…'}</p></div></div>;
  // The page a certificate's QR code opens: public, no sign-in (the server answers valid or revoked, the award and the month, never a name).
  if(/[?&]certificate=/.test(window.location.search)) return <CertificateCheck number={certificateNumberFromSearch(window.location.search)} />;
  if(!token || !me) return <div className="login-screen"><button type="button" className="nq-signin-lang" onClick={()=>switchLang(lang==='en'?'ar':'en')}><Globe2 size={15} aria-hidden="true"/>{lang==='en'?'العربية':'English'}</button><form className="login-card nq-signin" onSubmit={signIn} aria-busy={signingIn}><header className="nq-signin-head">{branding.logo_data&&<img src={branding.logo_data} alt=""/>}<h1>{lang==='en'?'NUQATI':'نقاطي'}</h1><p>{lang==='en'?'Secure fleet management':'إدارة آمنة للأسطول'}</p></header><label>{lang==='en'?'Email':'البريد الإلكتروني'}<input type="email" dir="ltr" inputMode="email" autoComplete="username" autoCapitalize="none" spellCheck={false} autoFocus required value={email} onChange={e=>setEmail(e.target.value)}/></label><div className="nq-signin-field"><div className="nq-signin-row"><label htmlFor="nq-signin-password">{lang==='en'?'Password':'كلمة المرور'}</label><button type="button" className="nq-signin-link" aria-expanded={showRecovery} onClick={()=>setShowRecovery(v=>!v)}>{lang==='en'?'Forgot password?':'نسيت كلمة المرور؟'}</button></div><span className="nq-password-field"><input id="nq-signin-password" dir="ltr" type={showLoginPassword?'text':'password'} autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)}/><button type="button" className="nq-password-eye" aria-label={showLoginPassword?(lang==='en'?'Hide password':'إخفاء كلمة المرور'):(lang==='en'?'Show password':'إظهار كلمة المرور')} aria-pressed={showLoginPassword} onClick={()=>setShowLoginPassword(v=>!v)}>{showLoginPassword?<EyeOff size={16}/>:<Eye size={16}/>}</button></span></div>{showRecovery&&<div className="nuqati-account-recovery" role="group"><label>{lang==='en'?'Account email':'البريد الإلكتروني للحساب'}<input type="email" autoComplete="username" value={recoveryEmail} onChange={e=>setRecoveryEmail(e.target.value)}/></label><button type="button" className="primary" onClick={()=>{if(recoveryEmail.includes('@'))void requestRecovery({preventDefault:()=>{}} as React.FormEvent);else setRecoveryStatus('Enter a valid email');}}>{lang==='en'?'Send reset email':'إرسال رابط إعادة التعيين'}</button><div className="notice" role="status">{recoveryStatus}</div></div>}<label className="nq-keep-signed-in"><input type="checkbox" checked={keepSignedIn} onChange={e=>setKeepSignedIn(e.target.checked)}/><span>{lang==='en'?'Keep me signed in on this computer':'إبقائي مسجلاً على هذا الجهاز'}<small>{lang==='en'?'Up to 30 days; ends after 7 days without use or when you sign out. Leave unticked on shared computers.':'حتى 30 يوماً، وينتهي بعد 7 أيام دون استخدام أو عند تسجيل الخروج. لا تفعّله على الأجهزة المشتركة.'}</small></span></label>{loginError&&<div className="notice" role="alert">{loginError}</div>}<button className="primary" disabled={signingIn}>{signingIn?(lang==='en'?'Signing in…':'جارٍ تسجيل الدخول…'):(lang==='en'?'Sign in':'تسجيل الدخول')}</button><div className="nq-signin-divider" role="presentation"/><AppDownload lang={lang}/></form><footer className="nq-signin-foot"><small>{lang==='en'?'Nuqati by Al-Riadah Workshop':'نقاطي من ورشة حلول الريادة'}</small><small className="nq-legal-links"><a href={lang==='en'?'/privacy-policy/en/':'/privacy-policy/ar/'}>{lang==='en'?'Privacy Policy':'سياسة الخصوصية'}</a> · <a href={lang==='en'?'/terms/en/':'/terms/ar/'}>{lang==='en'?'Terms of Use':'شروط الاستخدام'}</a></small></footer></div>;
  // An administrator chose this password (users.must_change_password): the person chooses their own before anything else. The server
  // refuses every other request meanwhile; the form is the one of My account, and a change signs out so the new password is used.
  if(mustChooseOwnPassword(me)) return <div className="login-screen"><form className="login-card" onSubmit={updateOwnPassword}><img src={logo} alt="Solutions Workshop"/><h2>{lang==='en'?'Choose your own password':'اختر كلمة مرور خاصة بك'}</h2><p>{lang==='en'?'Your administrator set a temporary password for you. Choose your own before you continue.':'عيّن لك المسؤول كلمة مرور مؤقتة. اختر كلمة مرور خاصة بك قبل المتابعة.'}</p>
    <label>{lang==='en'?'Current (temporary) password':'كلمة المرور الحالية (المؤقتة)'}<input type="password" autoComplete="current-password" required value={accountPassword.current} onChange={e=>setAccountPassword({...accountPassword,current:e.target.value})}/></label>
    <label>{lang==='en'?'New password (12+ characters)':'كلمة المرور الجديدة (12 حرفًا على الأقل)'}<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={accountPassword.next} onChange={e=>setAccountPassword({...accountPassword,next:e.target.value})}/></label>
    <label>{lang==='en'?'Confirm new password':'تأكيد كلمة المرور'}<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={accountPassword.confirm} onChange={e=>setAccountPassword({...accountPassword,confirm:e.target.value})}/></label>
    {accountStatus&&<div className="notice" role="status">{accountStatus}</div>}
    <button className="primary" type="submit">{lang==='en'?'Save my password':'حفظ كلمة المرور'}</button>
    <button type="button" className="refresh" onClick={()=>switchLang(lang==='en'?'ar':'en')}>{lang==='en'?'العربية':'English'}</button>
    <button type="button" className="refresh" onClick={()=>void logout()}>{label('logout','Log out','خروج')}</button></form></div>;
  const canManage=me.role==='super_admin';
  // invoices and warranties: the three dashboard roles the server lets in (company staff see only their own company)
  const canService=['super_admin','company_admin','fleet_manager'].includes(me.role);
  const canCreateUsers=me.role==='super_admin';
  // the Subscription page: the super administrator and the three manager roles (the banner is for the managers; the super administrator is never paused)
  const canSeeBilling=['super_admin','company_admin','fleet_manager','representative'].includes(me.role);
  // The change log: what changed and who changed it. A company admin sees their own company's; a Super Admin the company they work in.
  const canSeeChanges=me.role==='super_admin'||me.role==='company_admin';
  const isCompanyManager=['company_admin','fleet_manager','representative'].includes(me.role);
  // Configuration opens on a section straight away: Event rules for those who may edit them, otherwise Driver scoring.
  const cfgOpen=configSection||((me.role==='super_admin'||me.role==='company_admin')?'cfg-thresholds':'cfg-scoring');
  // A Super Admin with no company chosen sees only the platform's own pages; every company page waits for a choice.
  const needsCompany=me.role==='super_admin'&&!activeCompany&&!['companies','users','billing','settings','change-log','my-account'].includes(tab);
  return <div className={`app-shell nuqati-design-2026 nq-reference-layout nq-shell${navFolded?' nq-nav-folded':''}`} data-page={tab} dir={lang==='ar'?'rtl':'ltr'}>
    <GuidedTour open={tourOpen} role={me.role} lang={lang} onClose={closeTour} onSwitchLang={switchLang} onPage={tourOpenPage}/>
    <aside className="sidebar" data-tour="sidebar"><div className="brand"><img className="brand-logo" src={logo} alt="Solutions Workshop"/><div><strong>{lang==='en'?'Nuqati':'نقاطي | Nuqati'}</strong><small>Al-Riadah Workshop</small></div></div>
      <nav className="nuqati-nav" aria-label={lang==='en'?'Main navigation':'القائمة الرئيسية'}>
      {([['overview'],['companies','vehicles','drivers','passengers','messages','handover','live-tracking','live-video','video-gallery','historical-tracking','passenger-trips','attendance','sos-alerts','assignment-board'],['safety','driving-hours','journeys','road-speed','configuration','privacy-audit','recognition'],['maintenance','mobile-diagnostics','assistance'],['reports'],['admin','users','roles','billing','settings','change-log','my-account']] as const).map((ids,index)=>{
        const groupNames=[lang==='en'?'Home':'الرئيسية',lang==='en'?'Fleet':'الأسطول',lang==='en'?'Safety':'السلامة',lang==='en'?'Maintenance':'الصيانة',lang==='en'?'Reports':'التقارير',lang==='en'?'Administration':'الإدارة'];
        const allowed=nav.filter(n=>ids.some(id=>id===n.id)&&can(me.permissions,n.id)&&(n.id!=='roles'||((me.role==='super_admin'||me.role==='company_admin')&&can(me.permissions,'users','manage')))&&(n.id!=='admin'||me.role==='super_admin')&&!(me.role==='super_admin'&&ADMIN_TABS.includes(n.id as never))&&(n.id!=='companies'||me.role==='super_admin')&&(n.id!=='assignment-board'||['super_admin','company_admin','fleet_manager'].includes(me.role))&&(n.id!=='users'||canCreateUsers)&&(n.id!=='settings'||canCreateUsers)&&(n.id!=='billing'||canSeeBilling)&&(n.id!=='change-log'||canSeeChanges)&&((n.id!=='messages'&&n.id!=='recognition')||['super_admin','company_admin','fleet_manager'].includes(me.role))&&((n.id!=='live-video'&&n.id!=='video-gallery')||['super_admin','company_admin','fleet_manager'].includes(me.role)));
        if(!allowed.length)return null;
        const items=allowed.map(n=>{const on=tab===n.id||(n.id==='admin'&&ADMIN_TABS.includes(tab as never));return <button type="button" key={n.id} aria-current={on?'page':undefined} title={navFolded?n.label:undefined} aria-label={navFolded?n.label:undefined} className={`nav-item ${on?'active':''}`} data-nav={n.id} onClick={()=>setTab(n.id==='admin'?'companies':n.id)}><span className="nq-nav-emoji" aria-hidden="true">{n.emoji}</span><span className="nq-nav-label">{n.label}</span></button>;});
        // Folded: every page as one icon, the groups as thin dividers. Open: the six groups, as before.
        if(navFolded)return <div key={index} className="nuqati-nav-group nq-nav-strip" role="group" aria-label={groupNames[index]} data-tour={TOUR_NAV_GROUPS[index]}>{items}</div>;
        return <details key={index} open={ids.some(id=>id===tab)||(index===5&&ADMIN_TABS.includes(tab as never))} className="nuqati-nav-group" data-tour={TOUR_NAV_GROUPS[index]}><summary><span className="nuqati-nav-group-label">{groupNames[index]}</span><ChevronDown size={15} className="nuqati-nav-chevron" aria-hidden="true"/></summary>{items}</details>;
      })}
      </nav>
      <button type="button" className="nq-nav-fold" aria-pressed={navFolded} onClick={toggleNav} title={navFolded?(lang==='en'?'Open the menu':'فتح القائمة'):(lang==='en'?'Fold the menu':'طي القائمة')} aria-label={navFolded?(lang==='en'?'Open the menu':'فتح القائمة'):(lang==='en'?'Fold the menu':'طي القائمة')}>{navFolded?<ChevronsRight size={17} aria-hidden="true"/>:<ChevronsLeft size={17} aria-hidden="true"/>}<span className="nq-nav-label">{lang==='en'?'Fold menu':'طي القائمة'}</span></button>
    </aside>
    <main className="main"><header className="topbar"><div className="nuqati-page-heading"><span className="nuqati-page-icon" aria-hidden="true"><span className="nq-page-emoji">{nav.find(n=>n.id===tab)?.emoji}</span></span><h1>{nav.find(n=>n.id===tab)?.label}</h1></div><div className="header-actions">{me.role==='super_admin'&&<label className="nuqati-top-company nq-global-company" data-tour="company"><Building2 size={16} aria-hidden="true"/><select aria-label={lang==='en'?'Active company for all pages':'الشركة الحالية لجميع الصفحات'} value={activeCompany} onChange={e=>chooseActiveCompany(e.target.value)}><option value="">{lang==='en'?'Select a company':'اختر الشركة'}</option>{companies.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>}{me.role!=='super_admin'&&me.company_id&&<span className="nq-company-identity"><Building2 size={15}/>{companies.find(c=>c.id===me.company_id)?.name||''}</span>}<button type="button" className="refresh nq-icon-button" title={label('refresh','Refresh','تحديث')} aria-label={label('refresh','Refresh','تحديث')} onClick={()=>void load()}><RefreshCw size={16} aria-hidden="true"/></button><span data-tour="account"><AccountMenu name={me.full_name} detail={`${ROLE_WORDS[me.role]?.[lang]||me.role} · ${me.email}`} label={lang==='en'?'Account menu':'قائمة الحساب'} items={[
        {id:'my-account',label:lang==='en'?'My account':'حسابي',icon:<UserCog size={16}/>,onSelect:()=>setTab('my-account')},
        {id:'tour',label:lang==='en'?'Tour':'جولة',icon:<Compass size={16}/>,onSelect:()=>setTourOpen(true)},
        {id:'language',label:lang==='en'?'العربية':'English',icon:<Globe2 size={16}/>,onSelect:()=>switchLang(lang==='en'?'ar':'en')},
        {id:'appearance',label:appearanceLabel(appearance,lang),icon:<Eye size={16}/>,onSelect:()=>chooseAppearance(nextAppearance(appearance))},
        {id:'logout',label:label('logout','Log out','خروج'),icon:<LogOut size={16}/>,separated:true,onSelect:()=>void logout()},
      ]}/></span></div></header>
      {me.impersonated_by&&<section className="nq-as-banner" role="status">
        <strong dir="auto">{lang==='en'?`You (${me.impersonated_by.full_name}) are signed in as ${me.full_name}`:`أنت (${me.impersonated_by.full_name}) داخل باسم ${me.full_name}`}</strong>
        <span>{lang==='en'?'Everything you do is recorded under your name. Ends by itself after 30 minutes.':'كل ما تفعله يُسجَّل باسمك. تنتهي تلقائياً بعد ٣٠ دقيقة.'}</span>
        <button type="button" onClick={()=>void returnToOwnAccount()}>{lang==='en'?'Return to my account':'العودة إلى حسابي'}</button>
      </section>}
      {viewOnly(me.permissions,tab)&&<section className="nq-view-only" role="status">👁️ {lang==='en'?`Your role (${me.custom_role_name||''}) can view this page but not change it.`:`دورك (${me.custom_role_name||''}) يتيح عرض هذه الصفحة دون تعديلها.`}</section>}
      {openSos.length>0&&tab!=='sos-alerts'&&<section className="nq-sos-banner" role="alert">
        <strong dir="auto">🆘 {bannerText(openSos,lang)}</strong>
        <button type="button" onClick={()=>{setReportCompany(String(activeCompanyId));setTab('sos-alerts');}}>{lang==='en'?'Open SOS alerts':'فتح نداءات الاستغاثة'}</button>
      </section>}
      {isCompanyManager&&<BillingBanner request={request} lang={lang} refreshKey={billingTick} onOpen={()=>setTab('billing')}/>}
      {message && <div className="notice" role="status">{message}</div>}
      {needsCompany?<section className="panel nq-choose-company" role="status"><Building2 size={28} aria-hidden="true"/><h3>{lang==='en'?'Select a company':'اختر الشركة'}</h3><p>{lang==='en'?'Choose a company in the top bar. Its vehicles, drivers and records are shown only while it is selected.':'اختر شركة من الشريط العلوي. تظهر مركباتها وسائقوها وسجلاتها فقط أثناء اختيارها.'}</p></section>:<>
      {tab==='change-log'&&canSeeChanges&&<ChangeLog key={activeCompanyId} request={request} lang={lang}/>}
      {tab==='billing'&&canSeeBilling&&<Billing request={request} lang={lang} role={me.role} onChanged={()=>setBillingTick(t=>t+1)}/>}
      {tab==='messages'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<Messages key={activeCompanyId} request={request} lang={lang} companyId={activeCompanyId}/>}
      {/* December 2026: challenges with a live leaderboard and the cleanest vehicle, above the monthly award */}
      {tab==='recognition'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<div className="nq-page-tabs" role="tablist" aria-label={lang==='en'?'Driver recognition':'تكريم السائقين'}>
        {([['challenges','🏁',lang==='en'?'Challenges':'التحديات'],['monthly','🏆',lang==='en'?'Monthly':'التكريم الشهري'],['cleanest','🧽',lang==='en'?'Cleanest vehicle':'أنظف مركبة']] as const).map(([id,icon,text])=><button key={id} type="button" role="tab" aria-selected={recognitionView===id} className={recognitionView===id?'is-on':''} onClick={()=>setRecognitionView(id)}><span aria-hidden="true">{icon}</span> {text}</button>)}
      </div>}
      {tab==='recognition'&&recognitionView!=='monthly'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<RecognitionChallenges key={'ch'+recognitionView+activeCompanyId} lang={lang} companyId={activeCompanyId} load={request} view={recognitionView}/>}
      {tab==='recognition'&&recognitionView==='monthly'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<Recognition key={activeCompanyId} request={request} lang={lang} companyId={activeCompanyId} companyName={companies.find(c=>String(c.id)===activeCompanyId)?.name||''}/>}
      {tab==='handover'&&<div className="nq-ho-views" role="group" aria-label={lang==='en'?'Vehicle Handover views':'عروض استلام وتسليم المركبات'}>
        <button type="button" className={handoverView==='handover'?'is-active':''} aria-pressed={handoverView==='handover'} onClick={()=>setHandoverView('handover')}>{lang==='en'?'Handover & condition':'الاستلام والتسليم والحالة'}</button>
        <button type="button" className={handoverView==='cleaning'?'is-active':''} aria-pressed={handoverView==='cleaning'} onClick={()=>setHandoverView('cleaning')}>{lang==='en'?'Vehicle cleaning':'تنظيف المركبات'}</button>
        <button type="button" className={handoverView==='checks'?'is-active':''} aria-pressed={handoverView==='checks'} onClick={()=>setHandoverView('checks')}>{lang==='en'?'Right vehicle?':'المركبة الصحيحة؟'}</button></div>}
      {tab==='video-gallery'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<VideoGallery key={activeCompanyId+':'+videoVehicleId} companyId={me.role==='super_admin'?activeCompanyId:''} lang={lang} api={API} token={token} request={request}
        canManage={can(me.permissions,'video-gallery','manage')} initialVehicleId={videoVehicleId}
        onOpenLive={can(me.permissions,'live-video')?id=>{setVideoVehicleId(String(id));setTab('live-video');}:undefined} onOpenVehicles={can(me.permissions,'vehicles')?()=>setTab('vehicles'):undefined}/>}
      {tab==='live-video'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<LiveVideo key={activeCompanyId} companyId={me.role==='super_admin'?activeCompanyId:''} lang={lang} api={API} token={token} request={request} initialVehicleId={videoVehicleId}
        onOpenGallery={can(me.permissions,'video-gallery')?id=>{setVideoVehicleId(String(id));setTab('video-gallery');}:undefined} onOpenVehicles={can(me.permissions,'vehicles')?()=>setTab('vehicles'):undefined}/>}
      {tab==='road-speed'&&<RoadSpeed key={activeCompanyId} companyId={me.role==='super_admin'?activeCompanyId:''} lang={lang} canReview={['super_admin','company_admin','fleet_manager'].includes(me.role)&&can(me.permissions,'road-speed','manage')} canChange={(me.role==='super_admin'||me.role==='company_admin')&&can(me.permissions,'road-speed','manage')} request={request}/>}
      {tab==='driving-hours'&&<DrivingHours key={activeCompanyId} companyId={me.role==='super_admin'?activeCompanyId:''} lang={lang} canChange={(me.role==='super_admin'||me.role==='company_admin')&&can(me.permissions,'driving-hours','manage')} request={request}/>}
      {tab==='journeys'&&<Journeys key={activeCompanyId} companyId={me.role==='super_admin'?activeCompanyId:''} lang={lang} canManage={['super_admin','company_admin','fleet_manager'].includes(me.role)&&can(me.permissions,'journeys','manage')} canChange={(me.role==='super_admin'||me.role==='company_admin')&&can(me.permissions,'journeys','manage')} role={me.role} userId={me.id} vehicles={vehicles} drivers={drivers} request={request}/>}
      {tab==='assignment-board'&&<AssignmentBoard key={activeCompanyId} companyId={me.role==='super_admin'?activeCompanyId:''} lang={lang} canChange={can(me.permissions,'assignment-board','manage')} request={request} onChanged={()=>void load()}/>}
      {tab==='handover'&&handoverView==='handover'&&<VehicleHandover key={activeCompanyId} token={token} lang={lang} api={API} companyId={Number(activeCompanyId)||null} isSuperAdmin={me.role==='super_admin'} companies={companies}/>}
      {tab==='handover'&&handoverView==='checks'&&<VehicleChecks key={activeCompanyId} companyId={me.role==='super_admin'?activeCompanyId:''} lang={lang} canReview={['super_admin','company_admin','fleet_manager'].includes(me.role)&&can(me.permissions,'handover','manage')} request={request}/>}
      {tab==='handover'&&handoverView==='cleaning'&&<VehicleCleaning key={activeCompanyId} lang={lang} companyId={me.role==='super_admin'?activeCompanyId:''} api={API} token={token} load={request}
        canDelete={['super_admin','company_admin','fleet_manager'].includes(me.role)}/>}
      {tab==='my-account'&&<section className="panel nuqati-self-service" aria-label="My account security">
        <div className="nuqati-account-heading"><div className="nuqati-account-heading-icon"><ShieldCheck size={21}/></div><div><h3>{lang==='en'?'Account & Security':'الحساب والأمان'}</h3></div></div>
        <div className="nuqati-account-identity"><div><small>{lang==='en'?'Signed in as':'تم تسجيل الدخول باسم'}</small><strong>{me.full_name}</strong></div><div><small>{lang==='en'?'Login email':'البريد الإلكتروني للدخول'}</small><strong dir="ltr">{me.email}</strong></div></div>
        <div className="nuqati-account-grid">
          <form onSubmit={updateOwnName} className="nuqati-account-card" aria-label={lang==='en'?'Your name':'اسمك'}>
            <div className="nuqati-account-card-heading"><div><h4>{lang==='en'?'Your name':'اسمك'}</h4><p>{lang==='en'?'How you appear to your team, in the change log and in reports.':'كما يظهر لفريقك وفي سجل التغييرات والتقارير.'}</p></div></div>
            <label>{lang==='en'?'Full name':'الاسم الكامل'}<input type="text" autoComplete="name" required minLength={2} maxLength={160} placeholder={me.full_name} value={accountName} onChange={e=>setAccountName(e.target.value)}/></label>
            <button className="primary" type="submit">{lang==='en'?'Save name':'حفظ الاسم'}</button>
          </form>
          <div className="nuqati-account-card nuqati-account-notices">
            <div className="nuqati-account-card-heading"><div><h4>{lang==='en'?'Security emails':'رسائل الأمان'}</h4><p>{lang==='en'?'We email you when your password or sign-in email changes, and when your account signs in from a new place.':'نرسل إليك بريداً عند تغيير كلمة المرور أو بريد الدخول، وعند تسجيل الدخول إلى حسابك من مكان جديد.'}</p></div></div>
            <p className="nuqati-account-hint">{lang==='en'?'Log out signs you out on every computer and phone at once.':'تسجيل الخروج يُنهي جلساتك على كل الأجهزة دفعة واحدة.'}</p>
          </div>
        </div>
        <div className="nuqati-account-grid">
          <form onSubmit={updateOwnPassword} className="nuqati-account-card">
            <div className="nuqati-account-card-heading"><div><h4>{lang==='en'?'Change password':'تغيير كلمة المرور'}</h4><p>{lang==='en'?'Use at least 12 characters for your new password.':'استخدم 12 حرفًا على الأقل في كلمة المرور الجديدة.'}</p></div></div>
            <label>{lang==='en'?'Current password':'كلمة المرور الحالية'}<input type="password" autoComplete="current-password" required value={accountPassword.current} onChange={e=>setAccountPassword({...accountPassword,current:e.target.value})}/></label>
            <label>{lang==='en'?'New password':'كلمة المرور الجديدة'}<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={accountPassword.next} onChange={e=>setAccountPassword({...accountPassword,next:e.target.value})}/></label>
            <label>{lang==='en'?'Confirm new password':'تأكيد كلمة المرور'}<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={accountPassword.confirm} onChange={e=>setAccountPassword({...accountPassword,confirm:e.target.value})}/></label>
            <button className="primary" type="submit">{lang==='en'?'Update password':'تحديث كلمة المرور'}</button>
          </form>
          <form onSubmit={updateOwnEmail} className="nuqati-account-card">
            <div className="nuqati-account-card-heading"><div><h4>{lang==='en'?'Change email address':'تغيير البريد الإلكتروني'}</h4><p>{lang==='en'?'Confirm your new address using the link we send.':'أكد عنوانك الجديد من خلال الرابط المرسل إليه.'}</p></div></div>
            <label>{lang==='en'?'New email address':'البريد الإلكتروني الجديد'}<input type="email" autoComplete="email" required placeholder="name@company.com" value={accountNewEmail} onChange={e=>setAccountNewEmail(e.target.value)}/></label>
            <label>{lang==='en'?'Current password':'كلمة المرور الحالية'}<input type="password" autoComplete="current-password" required value={accountEmailPassword} onChange={e=>setAccountEmailPassword(e.target.value)}/></label>
            <p className="nuqati-account-hint">{lang==='en'?'Your login email changes only after verification.':'لن يتغير بريد الدخول إلا بعد التحقق.'}</p>
            <button className="primary" type="submit">{lang==='en'?'Send verification link':'إرسال رابط التحقق'}</button>
          </form>
        </div>
        {me.role!=='driver'&&<div className="nuqati-account-grid"><TwoStepPanel lang={lang} api={API} token={token} onSessionsEnded={signOut}/></div>}
        {!me.impersonated_by&&<MyData lang={lang} api={API} token={token}/>}
        {accountStatus&&<div className="notice nuqati-account-status" role="status">{accountStatus}</div>}
      </section>}

      {tab==='vehicles'&&editingVehicleId===null&&!creatingVehicle&&<section className="nq-selection-toolbar" aria-label={lang==='en'?'Vehicle search':'البحث عن المركبات'}>
        <div className="nq-selection-heading"><strong>{lang==='en'?'Find vehicles':'البحث عن المركبات'}</strong></div>
        <div className="nq-selection-controls">
        <label>{lang==='en'?'Plate / vehicle / driver':'اللوحة / المركبة / السائق'}<input type="search" value={vehicleViewSearch} onChange={e=>setVehicleViewSearch(e.target.value)} placeholder={lang==='en'?'Search by plate number':'ابحث برقم اللوحة'}/></label>
        <label>{lang==='en'?'Assignment':'التعيين'}<select value={vehicleViewStatus} onChange={e=>setVehicleViewStatus(e.target.value)}><option value="all">{lang==='en'?'All assignments':'كل التعيينات'}</option><option value="assigned">{lang==='en'?'Assigned':'معيّنة'}</option><option value="unassigned">{lang==='en'?'Unassigned':'غير معيّنة'}</option></select></label>
        <label>{lang==='en'?'Class':'الفئة'}<select value={vehicleViewClass} onChange={e=>setVehicleViewClass(e.target.value)}><option value="all">{lang==='en'?'All classes':'كل الفئات'}</option>{VEHICLE_CLASSES.map(cls=><option key={cls} value={cls}>{classLabel(cls,lang)}</option>)}</select></label>
        <label>{lang==='en'?'Status':'الحالة'}<select value={vehicleViewState} onChange={e=>setVehicleViewState(e.target.value)}><option value="all">{lang==='en'?'All statuses':'كل الحالات'}</option>{VEHICLE_STATUSES.map(st=><option key={st} value={st}>{statusName(st,lang)}</option>)}</select></label>
        <button type="button" className="refresh" onClick={()=>{setVehicleViewSearch('');setVehicleViewStatus('all');setVehicleViewClass('all');setVehicleViewState('all');}}>{lang==='en'?'Clear':'مسح'}</button></div></section>}
      {(tab==='drivers'||tab==='passengers')&&editingDriver===null&&!creatingDriver&&<section className="nq-selection-toolbar" aria-label={lang==='en'?'Driver search':'البحث عن السائقين'}>
        <div className="nq-selection-heading"><strong>{lang==='en'?'Find drivers':'البحث عن السائقين'}</strong></div>
        <div className="nq-selection-controls">
        <label>{lang==='en'?'Driver / phone / plate':'السائق / الهاتف / اللوحة'}<input type="search" value={driverViewSearch} onChange={e=>setDriverViewSearch(e.target.value)} placeholder={lang==='en'?'Search drivers':'بحث السائقين'}/></label>
        <label>{lang==='en'?'Status':'الحالة'}<select value={driverViewStatus} onChange={e=>setDriverViewStatus(e.target.value)}><option value="all">{lang==='en'?'All statuses':'كل الحالات'}</option>{['active','inactive','archived'].map(k=><option key={k} value={k}>{lang==='en'?k:({active:'نشط',inactive:'غير نشط',archived:'مؤرشف'} as Record<string,string>)[k]}</option>)}</select></label>
        <button type="button" className="refresh" onClick={()=>{setDriverViewSearch('');setDriverViewStatus('all');}}>{lang==='en'?'Clear':'مسح'}</button></div></section>}
      {inlineEdit&&<section className="nuqati-filter-bar" aria-label="Inline field editor"><strong>{inlineEdit.kind} #{inlineEdit.id} · {inlineEdit.field}</strong><input aria-label={inlineEdit.field} value={inlineEdit.value} onChange={e=>setInlineEdit({...inlineEdit,value:e.target.value})}/><button type="button" className="primary" onClick={saveInlineEdit}>{lang==='en'?'Save':'حفظ'}</button><button type="button" className="refresh" onClick={()=>setInlineEdit(null)}>{lang==='en'?'Cancel':'إلغاء'}</button></section>}

      {tab==='settings' && me.role==='super_admin' && <section className="panel"><h3>{lang==='en'?'Branding & Language':'الهوية واللغة'}</h3><div className="entry-form"><label>{lang==='en'?'Dashboard logo (PNG, JPEG or WebP; under 220 KB)':'شعار لوحة التحكم (صورة بحجم أقل من ٢٢٠ كيلوبايت)'}<input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>chooseLogo(e.target.files?.[0])}/></label><img src={logo} alt="Current logo" style={{maxWidth:160,maxHeight:100,objectFit:'contain'}}/><button className="refresh" onClick={()=>setBranding(b=>({...b,logo_data:''}))}>{lang==='en'?'Restore default logo':'استعادة الشعار الافتراضي'}</button></div><h3>{lang==='en'?'Editable navigation and core labels':'تعديل تسميات القائمة والعناصر الأساسية'}</h3><div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Key':'المفتاح'}</th><th>{lang==='en'?'English':'الإنجليزية'}</th><th>{lang==='en'?'Arabic':'العربية'}</th></tr></thead><tbody>{Object.entries(defaults).map(([key,values])=><tr key={key}><td>{key}</td>{(['en','ar'] as const).map(language=><td key={language}><input style={{width:'100%',minWidth:200}} maxLength={120} value={branding.labels[key]?.[language]??values[language]??''} onChange={e=>setBranding(b=>({...b,labels:{...b.labels,[key]:{...(b.labels[key]||{}),[language]:e.target.value}}}))}/></td>)}</tr>)}</tbody></table></div><button className="primary" onClick={saveBranding}>{lang==='en'?'Save branding and labels':'حفظ الهوية والتسميات'}</button></section>}
      {/* 20 December 2026, the owner: the Super Admin's dashboard holds every company, Users & Access and Roles & Access as tabs */}
      {me.role==='super_admin'&&ADMIN_TABS.includes(tab as never)&&<nav className="nq-admin-tabs" role="tablist" aria-label={lang==='en'?'Admin dashboard':'لوحة الإدارة'}>
        {([['companies',lang==='en'?'Companies':'الشركات'],['users',lang==='en'?'Users & Access':'المستخدمون والصلاحيات'],['roles',lang==='en'?'Roles & Access':'الأدوار والصلاحيات']] as const).map(([id,text])=>
          <button key={id} type="button" role="tab" aria-selected={tab===id} className={tab===id?'is-active':''} onClick={()=>setTab(id)}>{text}</button>)}</nav>}
      {tab==='companies' && me.role==='super_admin' && (editingCompany!==null
        ? (()=>{const c=companies.find(item=>item.id===editingCompany);
            return companyEditorLoading?<section className="panel"><p>{lang==='en'?'Loading company details…':'جارٍ تحميل بيانات الشركة…'}</p></section>
              : c?<><CompanyEditPage key={c.id} company={c} initialLogo={companyEditLogo} lang={lang}
                driverCount={drivers.filter(d=>d.company_id===c.id).length}
                vehicleCount={vehicles.filter(v=>v.company_id===c.id).length}
                userCount={users.filter(u=>u.company_id===c.id).length}
                onClose={()=>setEditingCompany(null)} onSave={saveCompanyEdit} countriesSource={loadCountries}/><CompanyAppFeatures key={'features-'+c.id} companyId={c.id} lang={lang} request={request}/></>
              :<section className="panel"><p>{lang==='en'?'Company not found.':'تعذر العثور على الشركة.'}</p><button type="button" onClick={()=>setEditingCompany(null)} className="refresh">{lang==='en'?'Back to companies':'العودة للشركات'}</button></section>;
          })()
        :companiesView==='wallet'?<>{companiesTabs}<WalletSettings lang={lang} request={request} onOpenCardContent={()=>{setAssistanceSection('wallet');setTab('assistance');}}/></>
        :<>{companiesTabs}<section className="panel"><div className="panel-heading"><div><h3>{lang==='en'?'Client Companies and Individuals':'الشركات والأفراد العملاء'}</h3><p>{countsText(countByType(companies),lang)} — {lang==='en'?'Click any account to open its complete editor and save all changes once.':'اضغط على الحساب لفتح صفحة تعديل جميع الحقول وحفظها مرة واحدة.'}</p></div></div>
          <details className="nq-ve-add-form" style={{marginBottom:20}}><summary>{lang==='en'?'+ Add company':'+ إضافة شركة'}</summary><form onSubmit={addCompany} className="entry-form"><fieldset className="nq-account-type"><legend>{lang==='en'?'Account type':'نوع الحساب'}</legend>{(['company','individual'] as AccountType[]).map(type=><label key={type} className={companyType===type?'is-on':''}><input type="radio" name="account-type" value={type} checked={companyType===type} onChange={()=>setCompanyType(type)}/><strong>{accountTypeLabel(type,lang)}</strong></label>)}<small>{accountTypeHint(companyType,lang)}</small></fieldset><label>{accountNameLabel(companyType,lang)}<input required value={companyName} onChange={e=>setCompanyName(e.target.value)}/></label><details className="nq-cf-add"><summary>{lang==='en'?'Driver app features':'ميزات تطبيق السائق'} · {featuresSummary(newCompanyFeatures,lang)}</summary><FeatureSwitches lang={lang} value={newCompanyFeatures} onChange={setNewCompanyFeatures}/><ScorePeriodChoice lang={lang} value={newCompanyPeriod} onChange={setNewCompanyPeriod}/></details><button className="primary">{addAccountLabel(companyType,lang)}</button></form></details>
          <div className="table-wrap"><table><thead><tr><th>ID</th><th>{lang==='en'?'Account':'الحساب'}</th><th>{lang==='en'?'Type':'النوع'}</th><th>{lang==='en'?'Country':'الدولة'}</th><th>{lang==='en'?'Drivers':'السائقون'}</th><th>{lang==='en'?'Vehicles':'السيارات'}</th><th>{lang==='en'?'Users':'المستخدمون'}</th><th>{lang==='en'?'Actions':'الإجراءات'}</th></tr></thead><tbody>
          {companies.map(c=><Fragment key={c.id}><tr className="nq-ve-row-clickable" onClick={()=>void openCompanyEdit(c)}><td>{c.id}</td><td><button type="button" className="nq-ve-plate-link" onClick={e=>{e.stopPropagation();void openCompanyEdit(c);}}>{c.name}</button></td><td><span className={`nq-account-badge is-${accountTypeOf(c)}`}>{accountTypeLabel(accountTypeOf(c),lang)}</span></td><td>{c.country||'SA'}</td><td>{drivers.filter(d=>d.company_id===c.id).length}</td><td>{vehicles.filter(v=>v.company_id===c.id).length}</td><td>{users.filter(u=>u.company_id===c.id).length}</td><td><RowMenu lang={lang} label={lang==='en'?`Actions for ${c.name}`:`إجراءات ${c.name}`} items={[
              {id:'edit',icon:<Pencil size={15}/>,label:lang==='en'?'Edit all fields':'تعديل جميع الحقول',onSelect:()=>{void openCompanyEdit(c);}},
              {id:'related',icon:<Eye size={15}/>,label:expandedCompany===c.id?(lang==='en'?'Hide related records':'إخفاء السجلات'):(lang==='en'?'View related records':'عرض السجلات المرتبطة'),onSelect:()=>{setExpandedCompany(expandedCompany===c.id?null:c.id);void loadUsers();void loadDriverExtras();}},
              {id:'delete',danger:true,icon:<Trash2 size={15}/>,label:lang==='en'?'Permanently delete company + linked data':'حذف الشركة وجميع بياناتها المرتبطة نهائياً',onSelect:()=>{void removeCompany(c.id);}},
            ]}/></td></tr>
          {expandedCompany===c.id&&<tr><td colSpan={8}><div className="nq-entity-related"><h3>{lang==='en'?'Company records':'سجلات الشركة'} — {c.name}</h3><div><h4>{lang==='en'?'Drivers':'السائقون'} ({drivers.filter(d=>d.company_id===c.id).length})</h4>{drivers.filter(d=>d.company_id===c.id).map(d=><div key={d.id}>{d.full_name} — {d.phone} — {lang==='en'?d.status:({active:'نشط',inactive:'غير نشط',archived:'مؤرشف'} as Record<string,string>)[d.status]||d.status} <button type="button" className="refresh" onClick={()=>void beginDriverEdit(d)}>{lang==='en'?'Open driver editor':'فتح تعديل السائق'}</button></div>)}{!drivers.some(d=>d.company_id===c.id)&&<p>{lang==='en'?'No drivers':'لا يوجد سائقون'}</p>}</div><div><h4>{lang==='en'?'Vehicles':'المركبات'} ({vehicles.filter(v=>v.company_id===c.id).length})</h4>{vehicles.filter(v=>v.company_id===c.id).map(v=><div key={v.id}>{v.plate_number} — {v.make_model}{v.door_number?` · ${lang==='en'?'Door':'باب'} ${v.door_number}`:''} <button type="button" className="refresh" onClick={()=>beginVehicleEdit(v)}>{lang==='en'?'Open vehicle editor':'فتح تعديل المركبة'}</button></div>)}{!vehicles.some(v=>v.company_id===c.id)&&<p>{lang==='en'?'No vehicles':'لا توجد مركبات'}</p>}</div><div><h4>{lang==='en'?'Users':'المستخدمون'} ({users.filter(u=>u.company_id===c.id).length})</h4>{users.filter(u=>u.company_id===c.id).map(u=><div key={u.id}>{u.full_name} — {lang==='en'?u.role:({super_admin:'المدير العام',company_admin:'مدير الشركة',fleet_manager:'مدير الأسطول',driver:'سائق',representative:'ممثل',workshop_staff:'موظف الورشة'} as Record<string,string>)[u.role]||u.role} — {u.email} <button type="button" className="refresh" onClick={()=>{beginUserEdit(u);setTab('users');}}>{lang==='en'?'Edit user fields':'تعديل بيانات المستخدم'}</button></div>)}{!users.some(u=>u.company_id===c.id)&&<p>{lang==='en'?'No users':'لا يوجد مستخدمون'}</p>}</div></div></td></tr>}</Fragment>)}
          </tbody></table>{!companies.length&&<div className="empty">{lang==='en'?'No companies registered.':'لا توجد شركات مسجلة.'}</div>}</div></section></>)}
      {tab==='companies'&&me.role!=='super_admin'&&me.company_id&&<section className="panel"><h3>{lang==='en'?'Company logo for Android driver app':'شعار الشركة لتطبيق السائق'}</h3><div style={{display:'flex',alignItems:'center',gap:12,flexWrap:'wrap',padding:12}}><strong>{companies.find(c=>c.id===me.company_id)?.name||''}</strong><button type="button" className="refresh" onClick={()=>loadCompanyLogo(me.company_id!)}>{lang==='en'?'View logo':'عرض الشعار'}</button>{companyLogos[me.company_id]&&<img src={companyLogos[me.company_id]} alt="Company logo" style={{width:90,height:90,objectFit:'contain'}}/>}{me.role==='company_admin'&&<input aria-label="Upload company logo" type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>uploadCompanyLogo(me.company_id!,e.target.files?.[0])}/>}</div></section>}
      {tab==='users' && canCreateUsers && (creatingUser
        ? <UserEditPage key="new-user" user={null} companyId={Number(activeCompanyId)} companies={companies} currentUserId={me.id} lang={lang}
            onClose={()=>setCreatingUser(false)} onSave={async()=>{}} onCreate={createUserFromEditor}/>
        : editingUserId!==null
        ? (()=>{const u=users.find(item=>item.id===editingUserId);
            return u?<UserEditPage key={u.id} user={u} companies={companies} currentUserId={me.id} lang={lang} api={API} token={token}
              onClose={()=>setEditingUserId(null)} onSave={saveUserEdit}/>
              :<section className="panel"><p>{lang==='en'?'User not found.':'تعذر العثور على المستخدم.'}</p><button type="button" className="refresh" onClick={()=>setEditingUserId(null)}>{lang==='en'?'Back to users':'العودة للمستخدمين'}</button></section>;
          })()
        :<UsersAccess lang={lang} me={me} users={users} companyId={usersViewCompany} isSuperAdmin={me.role==='super_admin'}
            companyName={companies.find(c=>String(c.id)===usersViewCompany)?.name||''}
            onAdd={beginUserCreate} onEdit={u=>beginUserEdit(u as Me&{is_active:boolean})} onMail={u=>{void mailUser(u);}} onSignInAs={u=>{void signInAsUser(u);}}
            onReset={u=>{void sendResetLink(u);}} onUnlock={u=>{void unlockSignIn(u.id);}} onDeactivate={u=>{void deactivate(u.id);}} onDelete={u=>{void adminDelete('users',u.id);}}
            onRefresh={()=>{void loadUsers();}} canReset={u=>canSendResetLink(me,u)} canUnlock={u=>canUnlock(me,u)}/>)}
      {/* December 2026: two tabs, the zones (list, map, add / edit beside the map) and the time spent inside them */}
      {tab==='safety'&&<div className="nq-page-tabs" role="tablist" aria-label={lang==='en'?'Geofence Location':'مواقع المناطق الجغرافية'}>
        {([['zones','🗺️',lang==='en'?'Zones':'المناطق'],['time','⏱️',lang==='en'?'Time inside':'مدة البقاء']] as const).map(([id,icon,text])=><button key={id} type="button" role="tab" aria-selected={geoView===id} className={geoView===id?'is-on':''} onClick={()=>setGeoView(id)}><span aria-hidden="true">{icon}</span> {text}</button>)}
      </div>}
      {tab==='safety'&&geoView==='time'&&<GeofenceVisits companyId={phase4Cid} lang={lang} request={request}/>}
      {tab==='safety'&&geoView==='zones'&&<section className="panel nuqati-geo-page">
        {phase4Cid&&<div className="nq-geo-toolbar">
          {(me.role==='super_admin'||me.role==='company_admin')&&!editingZoneId&&<button type="button" className={zoneFormOpen?'refresh is-on':'primary'} aria-expanded={zoneFormOpen} onClick={()=>setZoneFormOpen(open=>!open)}>{zoneFormOpen?(lang==='en'?'Close the form':'إغلاق النموذج'):(lang==='en'?'+ Add zone':'+ إضافة منطقة')}</button>}
          {(me.role==='super_admin'||me.role==='company_admin')&&<GeofenceImport lang={lang} companyId={phase4Cid} load={request} onDone={()=>void loadPhase4()}/>}
          <button className="refresh" type="button" onClick={loadPhase4}>{lang==='en'?'Refresh':'تحديث'}</button>
        </div>}
        {phase4Cid?<>
          <div className={'nuqati-geo-workspace'+((zoneFormOpen||editingZoneId)&&(me.role==='super_admin'||me.role==='company_admin')?' has-form':'')} dir={lang==='ar'?'rtl':'ltr'}>
            <aside className="nuqati-geo-sidebar">
              <h3>{lang==='en'?'Created geofences':'المناطق المنشأة'} ({phase4Zones.length})</h3>
              {/* December 2026: the types in use as a filter; the map and the list show the chosen type only */}
              {kindCounts(phase4Zones).length>1&&<div className="nq-gz-filter" role="group" aria-label={lang==='en'?'Show type':'عرض النوع'}>
                <button type="button" className={zoneKindFilter===''?'is-on':''} aria-pressed={zoneKindFilter===''} onClick={()=>setZoneKindFilter('')}>{lang==='en'?'All':'الكل'} · {phase4Zones.length}</button>
                {kindCounts(phase4Zones).map(row=><button type="button" key={row.kind} className={zoneKindFilter===row.kind?'is-on':''} aria-pressed={zoneKindFilter===row.kind} onClick={()=>setZoneKindFilter(zoneKindFilter===row.kind?'':row.kind)}><i style={{background:kindColour(row.kind)}} aria-hidden="true"/>{kindText(row.kind,null,lang)} · {row.count}</button>)}
              </div>}
              <div className="nuqati-geo-list">{filterZones(phase4Zones,zoneKindFilter).map(zone=><button type="button" key={zone.id} className={'nuqati-geo-list-item '+(zone.id===selectedGeoId?'active':'')} onClick={()=>openGeo(zone)}><strong><i className="nq-gz-dot" style={{background:zoneColour(zone)}} aria-hidden="true"/>{zone.name}</strong><small>{kindIcon(zoneKind(zone))} {zoneKindText(zone,lang)}{zone.max_visit_minutes?` · ${lang==='en'?'visits up to':'الزيارة حتى'} ${limitText(zone.max_visit_minutes,lang)}`:''}</small><small>{zone.shape&&zone.shape!=='circle'?(zone.shape==='rectangle'?(lang==='en'?'Rectangle':'مستطيل'):(lang==='en'?'Polygon':'مضلع')):`${Math.round(zone.radius_m)} m`} · {zone.mode}</small><small>{zone.vehicle_ids==null?(lang==='en'?'All company vehicles':'كل مركبات الشركة'):`${zone.vehicle_ids.length} ${lang==='en'?'selected vehicles':'مركبات محددة'}`}</small></button>)}</div>
              {!phase4Zones.length&&<p>{lang==='en'?'No geofences created yet.':'لا توجد مناطق حتى الآن.'}</p>}
            </aside>
            <div className="nuqati-geo-map"><GeofenceLocationsMap language={lang} zones={filterZones(phase4Zones,zoneKindFilter)} focusedId={selectedGeoId} latitude={zoneForm.latitude?Number(zoneForm.latitude):null} longitude={zoneForm.longitude?Number(zoneForm.longitude):null} radius={Number(zoneForm.radius_m)||200} draftShape={zoneForm.shape} draftPoints={zonePoints} hiddenId={editingZoneId} onRadius={(me.role==='super_admin'||me.role==='company_admin')&&(zoneFormOpen||editingZoneId)?(m=>setZoneForm(f=>({...f,radius_m:String(m)}))):undefined} onDraftPoints={(me.role==='super_admin'||me.role==='company_admin')&&(zoneFormOpen||editingZoneId)?(points=>setZonePoints(points)):undefined} onDraftPoint={(lat,lng)=>setZonePoints(old=>{const point:[number,number]=[lat,lng];return zoneForm.shape==='rectangle'?(old.length>=2?[point]:[...old,point]):old.length>=60?old:[...old,point]})} onSelect={(latitude,longitude)=>setZoneForm(prev=>({...prev,latitude:latitude.toFixed(6),longitude:longitude.toFixed(6)}))} onZoneClick={id=>{const zone=phase4Zones.find(z=>z.id===id);if(zone)openGeo(zone);}}/></div>
            {(me.role==='super_admin'||me.role==='company_admin')&&(zoneFormOpen||editingZoneId)&&<form className={editingZoneId?'nuqati-geo-form is-side is-editing':'nuqati-geo-form is-side'} id="nq-zone-form" onSubmit={addZone}>
              <h3>{editingZoneId?(lang==='en'?`Edit geofence: ${phase4Zones.find(z=>z.id===editingZoneId)?.name||''}`:`تعديل المنطقة: ${phase4Zones.find(z=>z.id===editingZoneId)?.name||''}`):(lang==='en'?'Create a geofence':'إنشاء منطقة جغرافية')}</h3>
              {editingZoneId&&<p className="nq-zone-edit-note">{lang==='en'?'Change the shape on the map: drag the centre or a corner, drag the edge dot to resize, + adds a corner. Name, type and limits are here. Crossings already recorded stay as they are.':'غيّر الشكل على الخريطة: اسحب المركز أو الزاوية، واسحب نقطة الحافة لتغيير الحجم، و+ يضيف زاوية. الاسم والنوع والحدود هنا. تبقى عمليات العبور المسجلة كما هي.'}</p>}
              <div className="entry-form"><label>{lang==='en'?'Zone name':'اسم المنطقة'}<input required value={zoneForm.name} onChange={e=>setZoneForm({...zoneForm,name:e.target.value})}/></label><label>{lang==='en'?'Shape':'الشكل'}<select value={zoneForm.shape} onChange={e=>{setZoneForm({...zoneForm,shape:e.target.value as 'circle'|'rectangle'|'polygon'});setZonePoints([])}}><option value="circle">{lang==='en'?'Circle':'دائرة'}</option><option value="rectangle">{lang==='en'?'Rectangle':'مستطيل'}</option><option value="polygon">{lang==='en'?'Custom polygon':'مضلع حر'}</option></select></label>{zoneForm.shape==='circle'&&<label>{lang==='en'?'Radius (m)':'نصف القطر (م)'}<input required type="number" min="50" max="20000" value={zoneForm.radius_m} onChange={e=>setZoneForm({...zoneForm,radius_m:e.target.value})}/></label>}<label>{lang==='en'?'Type':'النوع'}<select value={zoneForm.kind} onChange={e=>setZoneForm({...zoneForm,kind:e.target.value,mode:e.target.value==='restricted'?'restricted':'monitor'})}>{ZONE_KINDS.map(kind=><option key={kind} value={kind}>{kindText(kind,null,lang)}</option>)}</select></label>{zoneForm.kind==='custom'&&<label>{lang==='en'?'Name of the type':'اسم النوع'}<input required maxLength={40} value={zoneForm.kind_label} onChange={e=>setZoneForm({...zoneForm,kind_label:e.target.value})}/></label>}<label>{lang==='en'?'Mode':'الوضع'}<select value={zoneForm.mode} disabled={zoneForm.kind==='restricted'} onChange={e=>setZoneForm({...zoneForm,mode:e.target.value})}><option value="restricted">{lang==='en'?'Restricted (being inside is an event)':'محظورة (الوجود داخلها حدث)'}</option><option value="monitor">{lang==='en'?'Monitor (entries and exits)':'مراقبة (الدخول والخروج)'}</option></select></label><label>{lang==='en'?'Longest visit (minutes, optional)':'أطول زيارة (بالدقائق، اختياري)'}<input type="number" min="5" max="43200" value={zoneForm.max_visit_minutes} onChange={e=>setZoneForm({...zoneForm,max_visit_minutes:e.target.value})}/></label><label>{lang==='en'?'Speed limit (km/h, optional)':'حد السرعة (اختياري)'}<input type="number" min="10" max="200" value={zoneForm.speed_limit_kmh} onChange={e=>setZoneForm({...zoneForm,speed_limit_kmh:e.target.value})}/></label><button className="primary" disabled={zoneForm.shape==='circle'?(!zoneForm.latitude||!zoneForm.longitude):(zoneForm.shape==='rectangle'?zonePoints.length!==2:zonePoints.length<3)}>{editingZoneId?(lang==='en'?'Save changes':'حفظ التغييرات'):(lang==='en'?'Add zone':'إضافة المنطقة')}</button>{editingZoneId&&<button type="button" className="refresh" onClick={cancelZoneEdit}>{lang==='en'?'Cancel editing':'إلغاء التعديل'}</button>}{zoneForm.shape!=='circle'&&<><button type="button" className="refresh" disabled={!zonePoints.length} onClick={()=>setZonePoints(p=>p.slice(0,-1))}>{lang==='en'?'Undo point':'تراجع عن نقطة'}</button><button type="button" className="refresh" onClick={()=>setZonePoints([])}>{lang==='en'?'Clear corners':'مسح الزوايا'}</button></>}</div>
              <small className="nq-gz-form-note">{lang==='en'?'The type is for finding and colouring the zone and for the reports. A stay longer than the longest visit is marked in "Time inside geofences" and shown on the Overview while it lasts.':'النوع للعثور على المنطقة وتلوينها وللتقارير. الزيارة الأطول من الحد تُعلَّم في «الوقت داخل المناطق» وتظهر في النظرة العامة ما دامت مستمرة.'}</small>
              <small>{zoneForm.shape!=='circle'?`${zonePoints.length} ${lang==='en'?'corners selected':'زوايا محددة'}`:zoneForm.latitude&&zoneForm.longitude?`${zoneForm.latitude}, ${zoneForm.longitude}`:(lang==='en'?'Click on the map to select the new zone center.':'اضغط على الخريطة لتحديد مركز المنطقة الجديدة.')}</small>
            </form>}
          </div>
        </>:<div className="empty">{lang==='en'?'Select a company to show its geofences.':'اختر الشركة لعرض مناطقها.'}</div>}
        {showGeoDetails&&(()=>{const zone=phase4Zones.find(z=>z.id===selectedGeoId);if(!zone)return null;const companyVehicles=vehicles.filter(v=>v.company_id===Number(phase4Cid));return <div className="nuqati-geo-modal-backdrop" role="presentation" onClick={()=>setShowGeoDetails(false)}><div className="nuqati-geo-modal" role="dialog" aria-modal="true" aria-label={zone.name} onClick={e=>e.stopPropagation()}><div className="panel-heading"><h3>{zone.name}</h3><button type="button" className="refresh" onClick={()=>setShowGeoDetails(false)}>✕</button></div><GeofenceLocationsMap language={lang} zones={[zone]} focusedId={zone.id} latitude={null} longitude={null} radius={zone.radius_m} onSelect={()=>{}} onZoneClick={()=>{}}/><p>{kindIcon(zoneKind(zone))} {zoneKindText(zone,lang)} · {zone.mode} · {zone.shape&&zone.shape!=='circle'?zone.shape:`${zone.radius_m} m`} · {zone.latitude.toFixed(5)}, {zone.longitude.toFixed(5)}{zone.max_visit_minutes?` · ${lang==='en'?'longest visit':'أطول زيارة'} ${limitText(zone.max_visit_minutes,lang)}`:''}</p><h3>{lang==='en'?'Vehicles included in this geofence':'المركبات المشمولة في هذه المنطقة'}</h3><label className="nuqati-geo-check"><input disabled={me.role!=='super_admin'&&me.role!=='company_admin'} type="checkbox" checked={geoSelection===null} onChange={e=>setGeoSelection(e.target.checked?null:[])}/>{lang==='en'?'All company vehicles':'جميع مركبات الشركة'}</label><div className="nuqati-geo-vehicle-list">{companyVehicles.map(v=><label key={v.id} className="nuqati-geo-check"><input disabled={geoSelection===null||(me.role!=='super_admin'&&me.role!=='company_admin')} type="checkbox" checked={geoSelection===null||geoSelection.includes(v.id)} onChange={e=>setGeoSelection(prev=>e.target.checked?[...(prev||[]),v.id]:(prev||[]).filter(id=>id!==v.id))}/>{v.plate_number} · {v.make_model}</label>)}</div>{(me.role==='super_admin'||me.role==='company_admin')&&<div className="nuqati-geo-actions"><button className="primary" type="button" disabled={geoSelection!==null&&geoSelection.length===0} onClick={saveZoneVehicles}>{lang==='en'?'Save assigned vehicles':'حفظ المركبات'}</button><RowMenu lang={lang} label={lang==='en'?`Actions for ${zone.name}`:`إجراءات ${zone.name}`} items={[
  {id:'edit',label:lang==='en'?'Edit zone':'تعديل المنطقة',onSelect:()=>beginZoneEdit(zone)},
  {id:'delete',label:lang==='en'?'Delete zone':'حذف المنطقة',danger:true,onSelect:()=>{void (async()=>{if(!window.confirm(lang==='en'?'Delete this geofence?':'حذف هذه المنطقة؟'))return;await deleteZone(zone.id);setShowGeoDetails(false);})();}}]}/></div>}</div></div>})()}
      </section>}
      {tab==='assistance' && <>
        <OrganizedPageHeader lang={lang}
          titleEn="Workshop Requests" titleAr="طلبات الورشة"
          active={assistanceSection} onChange={value=>setAssistanceSection(value as typeof assistanceSection)}
          sections={[{id:'requests',en:'Tickets',ar:'التذاكر'},{id:'wallet',en:'Wallet card',ar:'بطاقة المحفظة'},
           ...(me.role==='super_admin'?[{id:'contacts',en:'Workshop contacts',ar:'أرقام اتصال الورشة'}]:[])]}/>
        {/* December 2026: the list with a state and a note became a ticket desk (WorkshopTickets.tsx): priority, assignee, due day,
            cost, a timeline, notes, and tickets a manager opens himself. Drivers send requests from the app as before. */}
        {assistanceSection==='requests'&&<h3 className="nq-wt-heading">{lang==='en'?'Workshop tickets':'تذاكر الورشة'}<InfoTip lang={lang} text={lang==='en'?'Driver reports, phone advice, technician and towing dispatch. Coordinates appear only if the driver explicitly shared them.':'بلاغات السائقين والاستشارات والإصلاح والسطحات. الموقع يظهر بموافقة السائق فقط.'}/><InfoTip lang={lang} caption={lang==='en'?'Dates':'التواريخ'} text={lang==='en'?'Using the active company; dates use Saudi Arabia time.':'حسب الشركة الحالية والتوقيت السعودي.'}/></h3>}
        {assistanceSection==='requests'&&<WorkshopTickets key={assistCompany} lang={lang} companyId={assistCompany} companyName={companies.find(c=>String(c.id)===assistCompany)?.name||''}
          canManage={['super_admin','workshop_staff','company_admin','fleet_manager'].includes(me.role)} load={request} vehicles={vehicles} drivers={drivers}/>}
        {assistanceSection==='wallet'&&<WalletCardDesk key={assistCompany} companyId={assistCompany} role={me.role} lang={lang} request={request}/>}
        {assistanceSection==='contacts'&&me.role==='super_admin'&&<section className="panel nq-privacy-panel nq-organized-panel">
          <div className="panel-heading"><div><h3>{lang==='en'?'Workshop contact numbers':'أرقام الاتصال بالورشة'}</h3>
          </div></div>
      <div className="nq-organized-contact-card"><div className="entry-form">{(['manager','mechanic','electrician','towing'] as const).map(k=><label key={k}>{lang==='en'?({manager:'Manager',mechanic:'Mechanic',electrician:'Electrician',towing:'Towing'} as Record<string,string>)[k]:({manager:'المدير',mechanic:'الفني الميكانيكي',electrician:'فني الكهرباء',towing:'السطحة'} as Record<string,string>)[k]}<input value={assistPhones[k]} onChange={e=>setAssistPhones({...assistPhones,[k]:e.target.value})} placeholder="+966..."/></label>)}<button type="button" className="primary" onClick={saveAssistPhones}>{lang==='en'?'Save workshop phones':'حفظ أرقام الورشة'}</button></div></div>
        </section>}
      </>}
      {tab==='privacy-audit'&&<div className="nq-privacy-header" dir={lang==='ar'?'rtl':'ltr'}>
        
        
        <nav className="nq-privacy-nav" aria-label={lang==='en'?'Privacy audit sections':'أقسام تدقيق الخصوصية'}>
          {([['requests','01',lang==='en'?'Privacy Mode':'وضع الخصوصية'],['lifecycle','02',lang==='en'?'Device & access events':'أحداث الجهاز والدخول'],['tracking','03',lang==='en'?'Tracking heartbeat':'حالة التتبع'],['notifications','04',lang==='en'?'Notifications':'الإشعارات'],['camera','05',lang==='en'?'Phone use while driving':'استخدام الهاتف أثناء القيادة']] as const).map(([id,num,name])=><button key={id} type="button" aria-pressed={privacySection===id} className={privacySection===id?'is-active':''} onClick={()=>setPrivacySection(id)}><span>{num}</span><strong>{name}</strong></button>)}
        </nav>
      </div>}
      {tab==='privacy-audit' && privacySection==='requests' && (me.role==='super_admin'||me.role==='company_admin'||me.role==='fleet_manager') && <section className="panel nq-privacy-panel">
       {/* December 2026, the owner: approvals and the Privacy Mode history are one section, the requests first */}
       <div className="panel-heading"><div><h3>{lang==='en'?'Privacy Mode · approval requests':'وضع الخصوصية · طلبات الموافقة'}<InfoTip lang={lang} text={lang==='en'?'Tracking continues until the driver receives approval.':'يستمر التتبع حتى وصول الموافقة إلى السائق.'}/></h3></div><button type="button" className="refresh" onClick={loadPrivacyRequests}>{lang==='en'?'Refresh requests':'تحديث الطلبات'}</button></div>
       <div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Company':'الشركة'}</th><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Requested':'تاريخ الطلب'}</th><th>{lang==='en'?'Status':'الحالة'}</th><th>{lang==='en'?'Action':'الإجراء'}</th></tr></thead><tbody>{privacyRequests.filter(r=>String(r.company_id)===activeCompanyId).map(r=><tr key={r.id}><td>{r.company_name}</td><td>{r.driver_name}</td><td>{new Date(r.requested_at).toLocaleString()}</td><td>{r.status}</td><td>{r.status==='pending'?<RowMenu lang={lang} label={lang==='en'?`Actions for ${r.driver_name}`:`إجراءات ${r.driver_name}`} items={[
  {id:'approve',label:lang==='en'?'Approve':'موافقة',onSelect:()=>privacyRequestAction(r.id,'approve')},
  {id:'reject',label:lang==='en'?'Reject':'رفض',danger:true,onSelect:()=>privacyRequestAction(r.id,'reject')}]}/>
  :['approved','active'].includes(r.status)?<RowMenu lang={lang} label={lang==='en'?`Actions for ${r.driver_name}`:`إجراءات ${r.driver_name}`} items={[
  {id:'revoke',label:lang==='en'?'Revoke':'إلغاء الموافقة',danger:true,onSelect:()=>privacyRequestAction(r.id,'revoke')}]}/>:null}</td></tr>)}</tbody></table></div>
       {privacyRequests.filter(r=>String(r.company_id)===activeCompanyId).length===0&&<p>{lang==='en'?'No requests found.':'لا توجد طلبات.'}</p>}
       {privacyError&&<p role="alert">{privacyError}</p>}
      </section>}
      {tab==='privacy-audit' && <section className="panel nq-privacy-panel">
        {privacySection==='lifecycle'&&(me.role==='super_admin'||me.role==='company_admin'||me.role==='fleet_manager')&&<LifecyclePrivacyAudit request={request} lang={lang} drivers={drivers} companies={companies} companyId={activeCompanyId} isSuperAdmin={false}/>}
         {privacySection==='tracking'&&<><h3>{lang==='en'?'Driver device tracking status':'حالة تتبع أجهزة السائقين'}<InfoTip lang={lang} text={lang==='en'?'Latest background-service heartbeat. A stale heartbeat means status is unknown, not that tracking has stopped.':'آخر إشارة من خدمة التتبع الخلفية. الإشارة القديمة تعني أن الحالة غير معروفة ولا تثبت توقف التتبع.'}/></h3>
        
        <div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Screen':'الشاشة'}</th><th>{lang==='en'?'Trip':'الرحلة'}</th><th>{lang==='en'?'GPS fix age':'عمر قراءة GPS'}</th><th>{lang==='en'?'Last seen':'آخر اتصال'}</th><th>{lang==='en'?'Queued GPS (last reported)':'نقاط GPS المنتظرة (آخر تقرير)'}</th><th>{lang==='en'?'Queued events':'الأحداث المنتظرة'}</th><th>{lang==='en'?'Queued trips':'الرحلات المنتظرة'}</th></tr></thead><tbody>{trackingHeartbeats.filter(r=>String(r.company_id)===activeCompanyId).map(r=>{const fresh=Date.now()-new Date(r.received_at).getTime()<90000;return <tr key={r.driver_id}><td>{drivers.find(d=>d.id===r.driver_id)?.full_name||`#${r.driver_id}`}</td><td>{!fresh?(lang==='en'?'Unknown (stale)':'غير معروف (قديم)'):r.screen_state==='locked'?(lang==='en'?'Locked':'مقفلة'):r.screen_state==='unlocked'?(lang==='en'?'Unlocked':'مفتوحة'):(lang==='en'?'Unknown':'غير معروف')}</td><td>{fresh?(r.trip_active?(lang==='en'?'Active':'نشطة'):(lang==='en'?'Inactive':'غير نشطة')):'—'}</td><td>{fresh&&r.gps_fix_age_s!=null?`${r.gps_fix_age_s}s`:'—'}</td><td>{new Date(r.received_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB')}</td><td>{lastReportedQueue(r,'queued_gps_points')}</td><td>{lastReportedQueue(r,'queued_safety_events')}</td><td>{lastReportedQueue(r,'queued_trips')}</td></tr>})}</tbody></table>{!trackingHeartbeats.length&&<div className="empty">{lang==='en'?'No device heartbeats received yet.':'لم تصل إشارات من الأجهزة بعد.'}</div>}</div><InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'* Old snapshot only. During disconnection the phone may queue additional trips and GPS points.':'* آخر قيمة معروفة فقط. عند انقطاع الاتصال قد يحتفظ الهاتف برحلات ونقاط جديدة.'}/>

        </>}
         {privacySection==='requests'&&<><div className="panel-heading"><div><h3>{lang==='en'?'Privacy Mode · history':'وضع الخصوصية · السجل'}<InfoTip lang={lang} text={lang==='en'?'Driver privacy selections, without location or route information.':'سجل اختيارات السائق لوضع الخصوصية دون حفظ الموقع أو مسار الرحلة.'}/></h3></div></div>
        {auditControls(privacyFilter,setPrivacyFilter,setPrivacyApplied,true)}
        <button type="button" className="refresh" disabled={privacyLoading} onClick={loadPrivacyAudit}><RefreshCw size={16}/>{lang==='en'?'Refresh audit data':'تحديث بيانات السجل'}</button>{' '}
        <button type="button" className="refresh" disabled={!privacyVisible.length} onClick={exportPrivacyAudit}>{lang==='en'?'Export selected CSV':'تصدير النتائج CSV'}</button>
        {privacyError&&<div className="notice" role="alert">{lang==='en'?'Unable to load privacy audit: ':'تعذر تحميل سجل الخصوصية: '}{privacyError}</div>}
        <p>{privacyApplied?(lang==='en'?`Showing ${privacyVisible.length} matching privacy records.`:`عرض ${privacyVisible.length} سجل خصوصية مطابق.`):(lang==='en'?'Select a company and driver, then Search to display records.':'اختر الشركة والسائق ثم اضغط بحث لعرض السجلات.')}</p>
        <div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Vehicle':'السيارة'}</th><th>{lang==='en'?'Company':'الشركة'}</th><th>{lang==='en'?'Action':'الإجراء'}</th><th>{lang==='en'?'Selected on phone':'وقت الاختيار على الهاتف'}</th><th>{lang==='en'?'Received by server':'وقت الاستلام بالخادم'}</th><th>{lang==='en'?'Event ID':'معرّف الحدث'}</th></tr></thead><tbody>{privacyVisible.map(r=><tr key={r.event_id}><td>{drivers.find(d=>d.id===r.driver_id)?.full_name||`#${r.driver_id}`}</td><td>{r.vehicle_id==null?'—':vehicles.find(v=>v.id===r.vehicle_id)?.plate_number||`#${r.vehicle_id}`}</td><td>{companies.find(c=>c.id===r.company_id)?.name||`#${r.company_id}`}</td><td><span className="status">{r.privacy_enabled?(lang==='en'?'Privacy ON':'الخصوصية مفعّلة'):(lang==='en'?'Privacy OFF':'الخصوصية متوقفة')}</span></td><td>{new Date(r.selected_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB')}</td><td>{new Date(r.received_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB')}</td><td title={r.event_id}>{r.event_id.slice(0,14)}…</td></tr>)}</tbody></table>{!privacyLoading&&!privacyError&&!privacyVisible.length&&<div className="empty">{privacyApplied?(lang==='en'?'No matching privacy events.':'لا توجد أحداث خصوصية مطابقة.'):(lang==='en'?'Select a driver and search.':'اختر السائق ثم ابحث.')}</div>}</div>
        </>}
         {privacySection==='notifications'&&<><h3 style={{marginTop:24}}>{lang==='en'?'Driving notification settings audit':'سجل إعدادات إشعارات القيادة'}<InfoTip lang={lang} text={lang==='en'?'Most recent changes submitted by drivers (offline changes appear after synchronization).':'آخر تغييرات الإشعارات المرسلة من السائقين (تظهر التغييرات دون اتصال بعد المزامنة).'}/></h3>
        
        {auditControls(notificationFilter,setNotificationFilter,setNotificationApplied,true)}
        <div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Vehicle':'السيارة'}</th><th>{lang==='en'?'Company':'الشركة'}</th><th>{lang==='en'?'Notifications':'الإشعارات'}</th><th>{lang==='en'?'Selected on phone':'وقت الاختيار'}</th><th>{lang==='en'?'Received':'وقت الاستلام'}</th></tr></thead><tbody>{notificationVisible.map(r=><tr key={r.event_id}><td>{drivers.find(d=>d.id===r.driver_id)?.full_name||`#${r.driver_id}`}</td><td>{r.vehicle_id==null?'—':vehicles.find(v=>v.id===r.vehicle_id)?.plate_number||`#${r.vehicle_id}`}</td><td>{companies.find(c=>c.id===r.company_id)?.name||`#${r.company_id}`}</td><td><span className="status">{r.notifications_enabled?(lang==='en'?'Enabled':'مفعّلة'):(lang==='en'?'Disabled':'متوقفة')}</span></td><td>{new Date(r.selected_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB')}</td><td>{new Date(r.received_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB')}</td></tr>)}</tbody></table>{!notificationVisible.length&&<div className="empty">{notificationApplied?(lang==='en'?'No matching notification changes.':'لا توجد تغييرات إشعارات مطابقة.'):(lang==='en'?'Select a driver and search.':'اختر السائق ثم ابحث.')}</div>}</div>
        </>}
         {privacySection==='camera'&&<div className="nq-pu">
        {/* December 2026: two events, a phone call and phone text (typing or using an app that is not a map), counted above the
            company's speed. The owner: the explanations folded away, a date and time filter, and nothing shown until a period is chosen. */}
        <div className="nq-pu-head"><h3>{lang==='en'?'Phone use while driving':'استخدام الهاتف أثناء القيادة'}</h3>
          <InfoTip lang={lang} caption={lang==='en'?'How it works':'كيف يعمل'} text={lang==='en'?'Recorded above the speed set in Configuration (20 km/h unless changed). A phone call is any call in progress. Phone text is the phone in use for something that is not a call or a map: on Android an app other than a map is open with the screen unlocked; on iPhone the screen is unlocked and the phone is being held and moved, because iPhone does not tell an app which other app is open. Each event during a trip takes 2 points off the 100-point safety score (not in the Flexible RAG model). Camera busy is not proof of a video call. No camera frames, photos or audio are uploaded.':'تُسجَّل فوق السرعة المحددة في الإعدادات (20 كم/س ما لم تُغيَّر). المكالمة الهاتفية هي أي مكالمة جارية. استخدام الهاتف هو استعماله لغير مكالمة أو خريطة: في أندرويد تطبيق غير الخرائط مفتوح والشاشة غير مقفلة؛ في آيفون الشاشة غير مقفلة والهاتف محمول ويتحرك، لأن آيفون لا يخبر التطبيق بأي تطبيق آخر مفتوح. كل حدث أثناء الرحلة يخصم نقطتين من درجة السلامة (من 100)، وليس في نموذج RAG المرن. انشغال الكاميرا لا يثبت إجراء مكالمة فيديو. لا يتم رفع صور أو فيديو أو صوت.'}/></div>
        <div className="nq-pu-filter" role="group" aria-label={lang==='en'?'Period':'الفترة'}>
          <div className="nq-pu-quick">{(['today','7d','30d'] as const).map(k=><button key={k} type="button" className="refresh" onClick={()=>{setPhonePeriod(v=>({...v,...quickPeriod(k)}));setPhoneApplied(null);}}>{k==='today'?(lang==='en'?'Today':'اليوم'):k==='7d'?(lang==='en'?'Last 7 days':'آخر 7 أيام'):(lang==='en'?'Last 30 days':'آخر 30 يوماً')}</button>)}</div>
          <label>{lang==='en'?'From':'من'}<input type="datetime-local" value={phonePeriod.from} onChange={e=>{setPhonePeriod(v=>({...v,from:e.target.value}));setPhoneApplied(null);}}/></label>
          <label>{lang==='en'?'To':'إلى'}<input type="datetime-local" value={phonePeriod.to} onChange={e=>{setPhonePeriod(v=>({...v,to:e.target.value}));setPhoneApplied(null);}}/></label>
          <label>{lang==='en'?'Driver':'السائق'}<select value={phonePeriod.driver} onChange={e=>{setPhonePeriod(v=>({...v,driver:e.target.value}));setPhoneApplied(null);}}><option value="">{lang==='en'?'All drivers':'كل السائقين'}</option>{drivers.filter(d=>String(d.company_id)===activeCompanyId).map(d=><option key={d.id} value={d.id}>{d.full_name}</option>)}</select></label>
          <button type="button" className="primary" disabled={!!periodProblem(phonePeriod,lang)||privacyLoading} title={periodProblem(phonePeriod,lang)||undefined} onClick={()=>setPhoneApplied({...phonePeriod})}>{lang==='en'?'Show':'عرض'}</button>
          <button type="button" className="refresh" onClick={()=>{setPhonePeriod({...emptyPhonePeriod});setPhoneApplied(null);}}>{lang==='en'?'Clear':'مسح'}</button>
        </div>
        {!phoneApplied?<div className="nq-pu-empty">{lang==='en'?'Choose a period, then Show.':'اختر الفترة ثم اضغط عرض.'}</div>:<>
        <div className="nq-pu-counts" role="list">{phoneUseCounts(phoneVisible).map(row=><span key={row.kind} role="listitem" className={`is-${row.kind}`}><b>{row.count}</b> {phoneUseKindText(row.kind,lang)}</span>)}</div>
        <div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Vehicle':'السيارة'}</th><th>{lang==='en'?'Observation':'الملاحظة'}</th><th>{lang==='en'?'Speed km/h':'السرعة كم/س'}</th><th>{lang==='en'?'Time':'الوقت'}</th></tr></thead><tbody>{phoneVisible.map(r=><tr key={r.event_id}><td>{drivers.find(d=>d.id===r.driver_id)?.full_name||`#${r.driver_id}`}</td><td>{vehicles.find(v=>v.id===r.vehicle_id)?.plate_number||'—'}</td><td>{phoneUseText(r.event_type,lang)}</td><td>{r.speed_kmh?.toFixed(0)??'—'}</td><td>{new Date(r.observed_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB')}</td></tr>)}</tbody></table>{!phoneVisible.length&&<div className="empty">{lang==='en'?'No phone use in this period.':'لا استخدام للهاتف في هذه الفترة.'}</div>}</div>
        </>}
        </div>}
        {privacySection==='requests'&&<div className="tip">{lang==='en'?'Audit entries record privacy selection only. No private-trip GPS positions are stored in this audit.':'يسجل هذا السجل اختيار وضع الخصوصية فقط ولا يخزن مواقع GPS للرحلات الخاصة.'}</div>}
      </section>}
      {tab==='configuration'&&<section className="panel nq-config" dir={lang==='ar'?'rtl':'ltr'}>
        <div className="nq-config-company nq-config-bar"><strong>{lang==='en'?'Your company settings':'إعدادات شركتك'}<InfoTip lang={lang} text={lang==='en'?'Changes apply only to the selected company. Driver apps receive policies during synchronization.':'تُطبق التغييرات على الشركة المختارة فقط، وتصل لتطبيقات السائقين عند المزامنة.'}/></strong><button type="button" className="refresh" disabled={!configCid} onClick={()=>void loadConfiguration()}><RefreshCw size={16}/>{lang==='en'?'Reload settings':'إعادة تحميل الإعدادات'}</button></div>
        {configCid?<><nav className="nq-config-nav" aria-label={lang==='en'?'Configuration sections':'أقسام الإعدادات'}>{([['cfg-thresholds','01',lang==='en'?'Event rules':'قواعد الأحداث'],['cfg-scoring','02',lang==='en'?'Driver scoring':'تقييم السائقين'],['cfg-risk','03',lang==='en'?'Risk levels':'مستويات المخاطر'],['cfg-delivery','04',lang==='en'?'Delivery status':'حالة الاستلام']] as const).map(([id,n,title])=><button type="button" key={id} className={cfgOpen===id?'nq-config-active':''} onClick={()=>setConfigSection(id)} aria-pressed={cfgOpen===id}><span>{n}</span>{title}</button>)}</nav>
        {cfgOpen==='cfg-thresholds'&&(me.role==='super_admin'||me.role==='company_admin')&&<section id="cfg-thresholds" className="nq-config-section"><header><div><h3>{lang==='en'?'Event rules':'قواعد الأحداث'}<InfoTip lang={lang} text={lang==='en'?'A rule goes with the vehicle, not the driver: a driver is judged by the vehicle he is driving on that trip. Three levels: the company default, a group of vehicles, one vehicle. The most specific one wins. Lower acceleration values detect gentler changes; all are in km/h per second.':'القاعدة تتبع المركبة لا السائق: يُحكم السائق بقاعدة المركبة التي يقودها في تلك الرحلة. ثلاثة مستويات: قيم الشركة، مجموعة مركبات، مركبة واحدة. الأكثر تحديداً هو النافذ. القيم الأقل للتسارع ترصد تغيّرات أخف، وكلها بوحدة كم/ساعة لكل ثانية.'}/></h3></div></header>
        <h4 className="nq-er-level"><b>1</b>{lang==='en'?'Company default and vehicle classes':'قيم الشركة وفئات المركبات'}</h4>
        {/* 20 December 2026, the owner: Company default and each class open as tiles; inside, Sensitivity, Events on/off, In-vehicle
            alerts and, for trucks only, Truck ban times (rules: rulesByClassUi.ts) */}
        <ClassTiles lang={lang} companyId={me.role==='super_admin'?configCid:''} scope={thresholdScope} classes={VEHICLE_CLASSES}
          ownValues={Object.fromEntries(VEHICLE_CLASSES.map(cls=>[cls,!!thresholdSettings?.classes?.[cls]?.own]))}
          name={cls=>vehicleClassName(cls,lang)} covers={cls=>classCovers(cls,lang)} refreshKey={eventRulesRefresh} load={request}
          onPick={next=>{setThresholdScope(next);setRuleTab(tab=>keepTab(tab,next));if(thresholdSettings)fillThresholds(thresholdSettings,next);}}/>
        <div className="nq-rule-tabs" role="tablist" aria-label={thresholdScope==='all'?(lang==='en'?'Company default':'قيم الشركة'):vehicleClassName(thresholdScope,lang)}>
          {tabsFor(thresholdScope).map(tab=><button key={tab} type="button" role="tab" aria-selected={ruleTab===tab} className={(ruleTab===tab?'is-active':'')+(tab==='trucks'?' is-trucks':'')} onClick={()=>setRuleTab(tab)}>{tabText(tab,lang)}</button>)}
        </div>
        {ruleTab==='sensitivity'&&<>
        <p className="nq-er-help nq-rule-scope-note">{thresholdScope==='all'?(lang==='en'?'Saving sets the company-wide values and makes every class follow them again.':'الحفظ يضبط قيم الشركة ويجعل كل الفئات تتبعها من جديد.'):(lang==='en'?`Saving changes the class "${vehicleClassName(thresholdScope,lang)}" only (${classCovers(thresholdScope,lang)}); the other classes keep their values.`:`الحفظ يغيّر فئة «${vehicleClassName(thresholdScope,lang)}» فقط (${classCovers(thresholdScope,lang)})، وتحتفظ الفئات الأخرى بقيمها.`)}</p>
        <div className="nq-er-presets nq-er-company-presets" role="group" aria-label={lang==='en'?'Sensitivity':'الحساسية'}><span>{lang==='en'?`Sensitivity (${typeText(thresholdScope==='all'?'light':typeOfClass(thresholdScope),lang)})`:`الحساسية (${typeText(thresholdScope==='all'?'light':typeOfClass(thresholdScope),lang)})`}</span>
          {SENSITIVITIES.map(level=>{const type=thresholdScope==='all'?'light':typeOfClass(thresholdScope);const now=matchPreset(type,{harsh_accel_ms2:Number(accelThreshold)/3.6,harsh_brake_ms2:Number(brakeThreshold)/3.6,aggressive_accel_ms2:Number(aggressiveAccel)/3.6,aggressive_brake_ms2:Number(aggressiveBrake)/3.6});
            return <button key={level} type="button" className={now===level?'is-active':''} aria-pressed={now===level} onClick={()=>{const p=presetValues(type,level);setAccelThreshold(String(toKmhs(p.harsh_accel_ms2)));setBrakeThreshold(String(toKmhs(p.harsh_brake_ms2)));setAggressiveAccel(String(toKmhs(p.aggressive_accel_ms2)));setAggressiveBrake(String(toKmhs(p.aggressive_brake_ms2)));}}>{sensitivityText(level,lang)}</button>;})}
          <em>{lang==='en'?'or type your own values below':'أو اكتب قيمك في الأسفل'}</em></div>
        <div className="nq-threshold-grid nq-threshold-row">{([
          ['speed',lang==='en'?'Overspeeding':'تجاوز السرعة',lang==='en'?'Absolute speed limit':'الحد المطلق للسرعة',speedThreshold,setSpeedThreshold,'km/h',20,200,1],
          ['accel',lang==='en'?'Harsh acceleration':'التسارع العنيف',lang==='en'?'Rapid increase in speed':'زيادة سريعة في السرعة',accelThreshold,setAccelThreshold,'km/h/s',3.6,36,0.1],
          ['brake',lang==='en'?'Harsh braking':'الفرملة العنيفة',lang==='en'?'Rapid decrease in speed':'انخفاض سريع في السرعة',brakeThreshold,setBrakeThreshold,'km/h/s',3.6,36,0.1],
          ['aggressive-accel',lang==='en'?'Severe acceleration':'التسارع الشديد جداً',lang==='en'?'Higher severity threshold':'حد الحدث شديد الخطورة',aggressiveAccel,setAggressiveAccel,'km/h/s',3.6,72,0.1],
          ['aggressive-brake',lang==='en'?'Severe braking':'الفرملة الشديدة جداً',lang==='en'?'Higher severity threshold':'حد الحدث شديد الخطورة',aggressiveBrake,setAggressiveBrake,'km/h/s',3.6,72,0.1]
        ] as const).map(([key,title,desc,value,setValue,unit,min,max,step])=><label className="nq-threshold-card" key={key} title={desc}><strong>{title}</strong><div className="nq-input-unit"><input aria-label={title} type="number" min={min} max={max} step={step} value={value} onChange={e=>setValue(e.target.value)}/><span>{unit}</span></div>{unit==='km/h/s'&&<small>{lang==='en'?'Equivalent:':'ما يعادل:'} {Number.isFinite(Number(value))?(Number(value)/3.6).toFixed(2):'—'} m/s²</small>}</label>)}</div><div className="nq-config-savebar"><button type="button" className="primary" disabled={!configCid||!speedThreshold||!accelThreshold||!brakeThreshold||!aggressiveAccel||!aggressiveBrake||Number(aggressiveAccel)<Number(accelThreshold)||Number(aggressiveBrake)<Number(brakeThreshold)} onClick={saveSpeed}>{lang==='en'?'Save event thresholds':'حفظ حدود الأحداث'}</button></div>
        </>}
        {ruleTab==='events'&&(thresholdScope==='all'?<>
        {/* December 2026, the owner: each event's on / off is a drop list, with its GPS conditions on the same row (rules: eventConditionsUi.ts) */}
        <div className="nq-er-block nq-ev">
          <header className="nq-ev-head"><h3>{lang==='en'?'Events on or off (company default)':'تفعيل الأحداث أو إيقافها (قيم الشركة)'}</h3>
            <label className="nq-ev-gps"><span>{lang==='en'?'Require additional GPS event conditions':'اشتراط شروط GPS الإضافية'}</span>
              <select value={eventPolicy.enforce_gps_conditions?'on':'off'} onChange={e=>setEventPolicy(old=>({...old,enforce_gps_conditions:e.target.value==='on'}))}>
                <option value="on">{lang==='en'?'Required':'مطلوبة'}</option><option value="off">{lang==='en'?'Not required':'غير مطلوبة'}</option></select></label>
            <InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'Turning off GPS conditions bypasses age/HDOP/satellite/accuracy event gates, but does not disable GPS collection or its basic accuracy filter. Turning off event detection never stops GPS tracking.':'تعطيل شروط GPS يتجاوز شروط عمر القراءة والأقمار والدقة الإضافية للأحداث فقط، ولا يوقف تسجيل الموقع أو فلتر الدقة الأساسي. تعطيل الأحداث لا يوقف التتبع.'}/>
          </header>
          <div className="nq-ev-table" role="table" aria-label={lang==='en'?'Events and their GPS conditions':'الأحداث وشروط GPS'}>
            <div className="nq-ev-row is-head" role="row"><span role="columnheader">{lang==='en'?'Event':'الحدث'}</span><span role="columnheader">{lang==='en'?'Detection':'الرصد'}</span><span role="columnheader">{lang==='en'?'GPS conditions':'شروط GPS'}</span><span role="columnheader"/></div>
            {eventKinds.map(kind=>{const c=eventConditions.find(x=>x.event_type===kind);const on=eventPolicy.enabled[kind]!==false;const label=eventName(kind,lang);return <Fragment key={kind}>
            <div className={'nq-ev-row'+(on?'':' is-off')} role="row">
              <span role="cell"><b>{label}</b></span>
              <span role="cell"><select aria-label={`${label} · ${lang==='en'?'detection':'الرصد'}`} className={on?'is-on':'is-off'} value={on?'on':'off'} onChange={e=>setEventPolicy(old=>({...old,enabled:{...old.enabled,[kind]:e.target.value==='on'}}))}>
                <option value="on">{lang==='en'?'On':'مفعّل'}</option><option value="off">{lang==='en'?'Off':'متوقف'}</option></select></span>
              <span role="cell" className="nq-ev-summary">{on?conditionSummary(c,eventPolicy.enforce_gps_conditions,lang):(lang==='en'?'Not recorded':'لا يُسجَّل')}</span>
              <span role="cell"><button type="button" className="refresh" disabled={!c||!on} aria-expanded={openEvent===kind} onClick={()=>setOpenEvent(openEvent===kind?null:kind)}>{openEvent===kind?(lang==='en'?'Hide conditions':'إخفاء الشروط'):(lang==='en'?'Edit conditions':'تعديل الشروط')}</button></span>
            </div>
            {openEvent===kind&&c&&on&&<div className="nq-ev-edit" role="row"><div role="cell">
              <h4>{lang==='en'?'Advanced: GPS conditions for recording an event':'متقدم: شروط GPS لتسجيل الحدث'} · {label}</h4>
              <p className="nq-er-help">{lang==='en'?'Recorded only when ALL of these pass. Leave HDOP or satellites blank to skip that check.':'يُسجَّل فقط عند تحقق كل هذه الشروط. اترك تشتت الدقة أو الأقمار فارغاً لتجاوز ذلك الشرط.'}</p>
              <div className="nq-ev-conds">
                  {([
                    ['max_gps_age_seconds','gps_age_operator',lang==='en'?'GPS age (seconds)':'عمر قراءة الموقع (ثانية)',0.1,60,0.1],
                    ['max_hdop','hdop_operator',lang==='en'?'GPS HDOP':'تشتت دقة الموقع',0.1,50,0.1],
                    ['min_satellites','satellites_operator',lang==='en'?'GPS satellites':'عدد الأقمار الصناعية',1,50,1],
                    ['max_accuracy_m','accuracy_operator',lang==='en'?'GPS accuracy (meters)':'خطأ الموقع (متر)',1,500,1]
                  ] as const).map(([field,operator,title,min,max,step],idx)=><div key={field} className="nq-ev-cond">
                    <span>{title}</span>
                    <select aria-label={title+' operator'} value={(c as any)[operator]||(operator==='satellites_operator'?'>':'<')} onChange={e=>editCondition(kind,operator,e.target.value)}>{['<','<=','=','>=','>'].map(op=><option key={op} value={op}>{op}</option>)}</select>
                    <input aria-label={title+' value'} type="number" min={min} max={max} step={step} placeholder={lang==='en'?'Disabled':'معطل'} value={(c as any)[field]??''} onChange={e=>editCondition(kind,field,e.target.value===''&&field!=='max_gps_age_seconds'&&field!=='max_accuracy_m'?null:e.target.value)}/>
                    {idx<3&&<b className="nq-ev-and">{lang==='en'?'and':'و'}</b>}
                  </div>)}
              </div>
              <div className="nq-ev-edit-actions"><button type="button" className="primary" onClick={()=>saveEventCondition(c)}>{lang==='en'?'Save event conditions':'حفظ شروط الحدث'}</button>
              <InfoTip lang={lang} caption={lang==='en'?'More details':'المزيد من التفاصيل'} text={lang==='en'?'All enabled conditions must pass. Blank HDOP or satellite fields disable that specific check. Missing required GPS metrics reject events.':'يجب تحقق جميع الشروط المفعلة. ترك قيمة تشتت الدقة أو الأقمار فارغة يعطل ذلك الشرط. نقص بيانات الموقع المطلوبة يمنع تسجيل المخالفة.'}/></div>
            </div></div>}
            </Fragment>;})}
          </div>
          <div className="nq-config-savebar"><button type="button" className="primary" onClick={saveEventPolicy}>{lang==='en'?'Save event switches':'حفظ إعدادات الأحداث'}</button></div>
        </div>
        </>:<ClassEventSwitches key={'ces'+configCid+thresholdScope} lang={lang} companyId={me.role==='super_admin'?configCid:''} vehicleClass={thresholdScope}
          className={vehicleClassName(thresholdScope,lang)} load={request} onSaved={()=>setEventRulesRefresh(n=>n+1)}/>)}
        {(ruleTab==='sensitivity'||ruleTab==='events')&&<EventRules key={configCid} lang={lang} companyId={me.role==='super_admin'?configCid:''} refreshKey={eventRulesRefresh} load={request} vehicleClass={thresholdScope==='all'?null:thresholdScope}/>}
        {ruleTab==='alerts'&&<InVehicleAlerts key={'iva'+configCid+thresholdScope} lang={lang} companyId={me.role==='super_admin'?configCid:''} canEdit={me.role==='super_admin'||me.role==='company_admin'} load={request}
          vehicleClass={thresholdScope==='all'?null:thresholdScope} className={thresholdScope==='all'?'':vehicleClassName(thresholdScope,lang)}/>}
        {/* the company's own admin turns the emergency numbers of the driver app on or off here (the owner, 21 December 2026) */}
        {ruleTab==='alerts'&&(me.role==='super_admin'||me.role==='company_admin')&&Number(configCid)>0&&<CompanyOwnSwitches key={'own'+configCid} companyId={Number(configCid)} lang={lang} request={request}/>}
        {ruleTab==='trucks'&&isTruck(thresholdScope)&&<TruckBans key={'tb'+configCid+thresholdScope} lang={lang} companyId={me.role==='super_admin'?configCid:''} load={request} vehicleClass={thresholdScope}/>}
        </section>}
        {cfgOpen==='cfg-scoring'&&<section id="cfg-scoring" className="nq-config-section"><header><div><h3>{lang==='en'?'Driver score & penalties':'تقييم السائق والخصومات'}</h3></div></header>
        {(me.role==='super_admin'||me.role==='company_admin')&&<FlexibleRagSettings request={request} companyId={configCid} lang={lang}/>}
        {(me.role==='super_admin'||me.role==='company_admin')&&<details style={{margin:'14px 0',padding:14,border:'1px solid #35495a',borderRadius:10}}><summary style={{cursor:'pointer',fontWeight:700}}>{lang==='en'?'Driver Safety Score · Configurable weights':'نقاط سلامة السائق · أوزان قابلة للتعديل'}</summary><button className="refresh" style={{marginTop:10}} onClick={()=>loadScorePolicy(configCid)}>{lang==='en'?'Load scoring policy':'تحميل سياسة التقييم'}</button>{scorePolicy&&scorePolicyCompany===configCid&&<div className="entry-form" style={{marginTop:12}}>{(['harsh_acceleration','harsh_braking','harsh_cornering','speeding','excessive_speeding'] as const).map(k=><label key={k}>{({harsh_acceleration:lang==='en'?'Harsh acceleration %':'التسارع العنيف %',harsh_braking:lang==='en'?'Harsh braking %':'الفرملة العنيفة %',harsh_cornering:lang==='en'?'Harsh cornering %':'الانعطاف الحاد %',speeding:lang==='en'?'Speeding %':'تجاوز السرعة %',excessive_speeding:lang==='en'?'Excessive speeding %':'تجاوز السرعة الشديد %'} as Record<string,string>)[k]}<input type="number" min="0" max="100" step="1" value={scorePolicy.weights[k]} onChange={e=>setScorePolicy((v:any)=>({...v,weights:{...v.weights,[k]:Number(e.target.value)}}))}/></label>)}<label>{lang==='en'?'Excessive speed margin (km/h)':'هامش تجاوز السرعة الشديد (كم/ساعة)'}<input type="number" min="5" max="100" value={scorePolicy.excessive_speed_margin_kmh} onChange={e=>setScorePolicy((v:any)=>({...v,excessive_speed_margin_kmh:Number(e.target.value)}))}/></label><label>{lang==='en'?'Events per 100 km for full category penalty':'الأحداث لكل ١٠٠ كم للخصم الكامل'}<input type="number" min="1" max="100" value={scorePolicy.events_per_100km_full_penalty} onChange={e=>setScorePolicy((v:any)=>({...v,events_per_100km_full_penalty:Number(e.target.value)}))}/></label><strong>{lang==='en'?'Total':'المجموع'}: {Object.values(scorePolicy.weights).reduce((a:number,b:any)=>a+Number(b),0)}%</strong><button className="primary" onClick={saveScorePolicy}>{lang==='en'?'Save score policy':'حفظ سياسة التقييم'}</button></div>}</details>}
        </section>}
        {cfgOpen==='cfg-scoring'&&<details style={{margin:'14px 0',padding:14,border:'1px solid #35495a',borderRadius:10}}>
          <summary>{lang==='en'?'Speeding session durations':'مدد جلسات تجاوز السرعة'}</summary>
          <button className="refresh" disabled={speedSessionsLoading} onClick={loadSpeedSessions}>{lang==='en'?'Load sessions':'عرض الجلسات'}</button>
          <div style={{overflowX:'auto'}}><table><thead><tr><th>{lang==='en'?'Trip':'الرحلة'}</th><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Severity':'الخطورة'}</th><th>{lang==='en'?'Duration (s)':'المدة (ث)'}</th><th>{lang==='en'?'Ended':'النهاية'}</th></tr></thead><tbody>{speedSessions.map((s:any,i:number)=><tr key={i}><td>{s.trip_id}</td><td>{s.driver_id}</td><td>{s.severity==='aggressive'?(lang==='en'?'Aggressive':'شديد'):(lang==='en'?'Normal':'عادي')}</td><td>{Number(s.duration_seconds).toFixed(1)}</td><td>{new Date(s.ended_at).toLocaleString(lang==='en'?'en-GB':'ar-SA')}</td></tr>)}</tbody></table></div>
        </details>}
        {cfgOpen==='cfg-risk'&&<section id="cfg-risk" className="nq-config-section"><h3>{lang==='en'?'Thresholds':'الحدود'}</h3>
        <div className="entry-form nq-cfg-thresholds">{(['cornering_ms2','min_cornering_speed_kmh','camera_use_speed_kmh','risk_medium_below','risk_high_below','risk_critical_below'] as const).map(k=><label key={k}>{({cornering_ms2:lang==='en'?'Harsh cornering (m/s²)':'الانعطاف الحاد (م/ث²)',min_cornering_speed_kmh:lang==='en'?'Minimum cornering speed (km/h)':'أدنى سرعة للانعطاف (كم/ساعة)',camera_use_speed_kmh:lang==='en'?'Phone use while driving (call, typing, apps) counts above (km/h)':'يُحتسب استخدام الهاتف أثناء القيادة (مكالمة، كتابة، تطبيقات) فوق (كم/ساعة)',risk_medium_below:lang==='en'?'Medium risk below score':'مخاطر متوسطة تحت درجة',risk_high_below:lang==='en'?'High risk below score':'مخاطر عالية تحت درجة',risk_critical_below:lang==='en'?'Critical risk below score':'مخاطر حرجة تحت درجة'} as Record<string,string>)[k]}<input type="number" step="any" value={phase4Settings[k]} onChange={e=>setPhase4Settings(v=>({...v,[k]:Number(e.target.value)}))}/></label>)}</div>
        <h3 className="nq-cfg-sub">{lang==='en'?'Safety features':'ميزات السلامة'}</h3><div className="nq-cfg-features"><div className="nq-motion-check" style={{display:'flex',alignItems:'center',gap:8}}><label style={{display:'flex',alignItems:'center',gap:8}}><input type="checkbox" style={{width:'auto'}} checked={phase4Settings.motion_sensor_check===true} onChange={e=>setPhase4Settings(v=>({...v,motion_sensor_check:e.target.checked}))}/>{lang==='en'?'Confirm harsh events with the phone\'s motion sensors':'تأكيد الأحداث الحادة بحساسات الحركة في الهاتف'}</label><InfoTip lang={lang} text={lang==='en'?'A harsh braking, acceleration or cornering event seen by GPS is dropped when the accelerometer of the phone felt less than half of the limit. If the sensors give nothing, GPS decides alone.':'يُلغى حدث الفرملة أو التسارع أو الانعطاف الحاد المرصود بالـGPS إذا شعر حساس الهاتف بأقل من نصف الحد. إذا لم تعمل الحساسات يقرر الـGPS وحده.'}/></div><div className="nq-road-speed">{lang==='en'?'Speeding by road limit (Off, Trial, On) is set on the Road Speed page.':'السرعة حسب حد الطريق (إيقاف، تجربة، تفعيل) تُضبط في صفحة سرعة الطرق.'} <button type="button" className="refresh" onClick={()=>setTab('road-speed')}>{lang==='en'?'Open Road Speed':'فتح سرعة الطرق'}</button></div><div className="nq-crash-detection" style={{display:'flex',alignItems:'center',gap:8,flexWrap:'wrap'}}><label style={{display:'flex',alignItems:'center',gap:8}}>{lang==='en'?'Crash detection':'رصد الحوادث'}<select data-crash-detection value={phase4Settings.crash_detection||'trial'} onChange={e=>setPhase4Settings(v=>({...v,crash_detection:e.target.value as 'off'|'trial'|'on'}))} style={{width:'auto'}}><option value="off">{lang==='en'?'Off':'متوقف'}</option><option value="trial">{lang==='en'?'Trial: record only, nobody is told':'تجربة: تسجيل فقط دون إبلاغ أحد'}</option><option value="on">{lang==='en'?'On: ask the driver, alert managers':'مفعّل: سؤال السائق وتنبيه المديرين'}</option></select></label><InfoTip lang={lang} text={lang==='en'?'During a trip the phone looks for a hard jolt, the vehicle stopping and the phone lying still. On: the driver is asked "Are you OK?" for 30 seconds; no answer or "Call for help" raises an SOS alert and e-mails the company managers. Trial: findings are only listed on the SOS Alerts page, to see how often it would ask. Never changes a score.':'أثناء الرحلة يبحث الهاتف عن صدمة قوية وتوقف المركبة وسكون الهاتف. مفعّل: يُسأل السائق «هل أنت بخير؟» لمدة 30 ثانية، وإذا لم يرد أو طلب المساعدة يُرفع نداء استغاثة ويُرسل بريد لمديري الشركة. تجربة: تُعرض النتائج فقط في صفحة نداءات الاستغاثة. لا يؤثر على النقاط.'}/></div><button className="primary" disabled={!phase4Cid} onClick={savePhase4Settings}>{lang==='en'?'Save policy':'حفظ السياسة'}</button></div>
        </section>}{cfgOpen==='cfg-delivery'&&<section id="cfg-delivery" className="nq-config-section"><h3>{lang==='en'?'Policy delivery acknowledgment':'تأكيد استلام سياسة القيادة'}</h3>
        <div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Vehicle class':'فئة المركبة'}</th><th>{lang==='en'?'Status':'الحالة'}</th><th>{lang==='en'?'Received at':'وقت الاستلام'}</th></tr></thead><tbody>{policyAcks.map(a=><tr key={a.driver_id}><td>{a.driver_name}</td><td>{a.vehicle_class?<span className={'nq-vclass nq-vclass-'+a.vehicle_class.toLowerCase()}>{a.vehicle_class}</span>:'—'}</td><td>{a.status==='received'?(lang==='en'?'Received':'تم الاستلام'):(lang==='en'?'Pending':'معلق')}</td><td>{a.received_at?new Date(a.received_at).toLocaleString():'—'}</td></tr>)}</tbody></table></div></section>}
      </>:<div className="nq-selection-empty">{lang==='en'?'Select a company to configure its driving policies.':'اختر شركة لضبط سياسات القيادة الخاصة بها.'}</div>}
      </section>}
      {tab==='reports'&&<ReportSuite lang={lang} role={me.role} userId={me.id} selected={reportSuiteSelected} onSelect={id=>{
        if(id==='privacy-audit'||id==='mobile-diagnostics'||id==='overview'||id==='historical-tracking'){
          setReportSuiteSelected(null);setTab(id);
        }else setReportSuiteSelected(id);
      }}>
      {(['movement','daily-trips','utilization','daily-rag'] as const).includes(reportSuiteSelected as ConceptReportKind)&&reportSuiteSelected&&<ConceptFleetReports key={String(activeCompanyId)+'-'+reportSuiteSelected} kind={reportSuiteSelected as ConceptReportKind} lang={lang} companyId={activeCompanyId} drivers={drivers} vehicles={vehicles}/>}
      {reportSuiteSelected==='geofence'&&<GeofenceReport request={request} lang={lang} companyId={Number(activeCompanyId)||null} companies={companies} drivers={drivers}/>}
      {reportSuiteSelected==='subscriptions'&&<ReportSubscriptions key={activeCompanyId} request={request} lang={lang} role={me.role} companyId={me.company_id} selectedCompany={reportCompany} companies={companies} drivers={drivers} vehicles={vehicles}/>}
      {(reportSuiteSelected==='performance'||reportSuiteSelected==='monthly'||reportSuiteSelected==='rag')&&<section className="panel"><h3>{lang==='en'?(reportSuiteSelected==='monthly'?'Monthly Report Filters':reportSuiteSelected==='rag'?'RAG Report Filters':'Driver Safety & Performance Reports'):(reportSuiteSelected==='monthly'?'معايير التقارير الشهرية':reportSuiteSelected==='rag'?'معايير تقرير RAG':'تحليلات الأسطول · تقارير السائقين')}</h3><InfoTip lang={lang} caption={lang==='en'?'More details':'المزيد من التفاصيل'} text={lang==='en'?'Company administrators see only their own drivers. Select a driver for individual trip and violation details. Latest location is not necessarily live.':'يرى مديرو الشركات سائقي شركاتهم فقط. اختر سائقًا لعرض الرحلات والمخالفات. قد لا يكون آخر موقع مسجل مباشرًا.'}/>
        <div className="entry-form">
        {reportSuiteSelected==='performance'&&<label>{lang==='en'?'Period':'الفترة'}<select value={reportPeriod} onChange={e=>setReportPeriod(e.target.value)}>{['daily','weekly','monthly','yearly'].map(x=><option key={x} value={x}>{lang==='en'?x:({daily:'يومي',weekly:'أسبوعي',monthly:'شهري',yearly:'سنوي'} as Record<string,string>)[x]}</option>)}</select></label>}
        {(reportSuiteSelected==='performance'||reportSuiteSelected==='monthly')&&<label>{lang==='en'?'Driver':'السائق'}<select value={reportDriver} onChange={e=>{setReportDriver(e.target.value);setReport(null);setMonthlyReport(null)}}><option value="">{lang==='en'?'All drivers':'جميع السائقين'}</option>{drivers.filter(d=>d.company_id===Number(me.role==='super_admin'?activeCompanyId:me.company_id)).map(d=><option key={d.id} value={d.id}>{d.full_name}</option>)}</select></label>}
        {reportSuiteSelected==='performance'&&<button className="primary" disabled={reportLoading||(!reportCompany&&me.role==='super_admin')} onClick={()=>fetchReport()}>{reportLoading?(lang==='en'?'Loading…':'جار التحميل…'):(lang==='en'?'Generate report':'إنشاء التقرير')}</button>} {reportSuiteSelected==='performance'&&<button className="refresh" disabled={!report} onClick={exportReport}>{lang==='en'?'Export CSV':'تصدير CSV'}</button>}</div>
        {reportSuiteSelected==='monthly'&&<details open style={{margin:'16px 0',padding:16,border:'1px solid #35495a',borderRadius:12}}>
          <summary style={{fontWeight:700,cursor:'pointer'}}>{lang==='en'?'Monthly Reports Center — PDF / CSV / Excel':'مركز التقارير الشهرية — PDF / CSV / Excel'}</summary>
          <div className="entry-form" style={{marginTop:12}}>
            <label>{lang==='en'?'Report month':'شهر التقرير'}<input type="month" value={reportMonth} onChange={e=>{setReportMonth(e.target.value);setMonthlyReport(null);}}/></label>
            <button className="primary" disabled={monthlyBusy||!reportMonth||(!reportCompany&&me.role==='super_admin')} onClick={loadMonthlyReport}>{monthlyBusy?'Loading…':lang==='en'?'Generate monthly reports':'إنشاء التقارير الشهرية'}</button>
          </div>
          <InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'Uses the company and driver filters above. Leave driver as All drivers for company-wide reports.':'يستخدم فلتر الشركة والسائق أعلاه. اختر جميع السائقين للحصول على تقارير الشركة كاملة.'}/>
          {monthlyReport&&<>
            <div className="stats" style={{marginTop:12}}><article className="stat-card"><span>{lang==='en'?'Vehicles':'المركبات'}</span><strong>{monthlyReport.vehicles.length}</strong></article><article className="stat-card"><span>{lang==='en'?'Drivers':'السائقون'}</span><strong>{monthlyReport.drivers.length}</strong></article></div>
            {(['vehicles','utilization','rag','vehicle_rag','violations'] as const).map(kind=><div key={kind} style={{padding:'12px 0',borderBottom:'1px solid #35495a',display:'flex',justifyContent:'space-between',alignItems:'center',gap:12,flexWrap:'wrap'}}>
              <strong>{({vehicles:lang==='en'?'Vehicles & assigned drivers':'المركبات والسائقون المعينون',utilization:lang==='en'?'Driver utilization by vehicle':'استخدام السائق لكل مركبة',rag:lang==='en'?'Monthly RAG score: drivers':'تصنيف السائقين الشهري',vehicle_rag:lang==='en'?'Monthly RAG score: vehicles':'تصنيف المركبات الشهري',violations:lang==='en'?'Monthly driver violations':'مخالفات السائقين الشهرية'} as Record<string,string>)[kind]}</strong>
              <div style={{display:'flex',gap:8,flexWrap:'wrap'}}>{(['pdf','csv','xlsx'] as const).map(fmt=><button key={fmt} className="refresh" onClick={()=>downloadMonthlyReport(kind,fmt)}>{fmt==='xlsx'?'Excel':fmt.toUpperCase()}</button>)}</div>
            </div>)}
            <div className="table-wrap" style={{marginTop:14}}><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Trips':'الرحلات'}</th><th>km</th><th>{lang==='en'?'Hours':'الساعات'}</th><th>{monthlyReport.score_model==='flexible_rag'?(lang==='en'?'RAG penalty ↓':'درجة RAG ↓'):(lang==='en'?'Score / 100':'التقييم / ١٠٠')}</th><th>RAG</th><th>{lang==='en'?'Total violations':'مجموع المخالفات'}</th></tr></thead><tbody>{monthlyReport.drivers.map((d:any)=><tr key={d.driver_id}><td>{d.driver_name}</td><td>{d.trip_count}</td><td>{d.distance_km}</td><td>{d.driving_hours}</td><td>{d.score??'—'}</td><td style={{fontWeight:700,color:d.rag==='Green'?'#22c55e':d.rag==='Amber'?'#eab308':d.rag==='Red'?'#ef4444':'inherit'}}>{d.rag}</td><td>{d.total_violations}</td></tr>)}</tbody></table></div>
            <h4 style={{margin:'18px 0 0'}}>{lang==='en'?'Vehicles: from their own record':'المركبات: من سجلها الخاص'}</h4>
            <div className="table-wrap" data-monthly-vehicles style={{marginTop:8}}><table><thead><tr><th>{lang==='en'?'Vehicle':'المركبة'}</th><th>{lang==='en'?'Source':'المصدر'}</th><th>{lang==='en'?'Trips':'الرحلات'}</th><th>km</th><th>{lang==='en'?'Hours':'الساعات'}</th><th>{monthlyReport.score_model==='flexible_rag'?(lang==='en'?'RAG penalty ↓':'درجة RAG ↓'):(lang==='en'?'Score / 100':'التقييم / ١٠٠')}</th><th>RAG</th><th>{lang==='en'?'Not scored km':'كم غير مقيَّمة'}</th></tr></thead><tbody>{monthlyReport.vehicles.map((v:any)=><tr key={v.vehicle_id}><td>{v.plate_number}</td><td>{v.source==='mixed'?(lang==='en'?'More than one':'أكثر من مصدر'):v.source?sourceLabel(v.source,lang):'—'}</td><td>{v.trip_count}</td><td>{v.distance_km}</td><td>{v.driving_hours}</td><td>{v.score??'—'}</td><td style={{fontWeight:700,color:v.rag==='Green'?'#22c55e':v.rag==='Amber'?'#eab308':v.rag==='Red'?'#ef4444':'inherit'}}>{v.rag}</td><td>{v.unscored_km||'—'}</td></tr>)}</tbody></table></div>
            <InfoTip lang={lang} caption={lang==='en'?'About the vehicles table':'حول جدول المركبات'} text={lang==='en'?'A vehicle is reported from its own record: its tracker, else its dashcam, else the phone trips driven in it. Drivers above are reported from their own phones. A vehicle is scored on its phone trips; kilometres from a tracker or dashcam are not scored yet.':'تُعرض المركبة من سجلها الخاص: جهاز التتبع، ثم كاميرا المركبة، ثم رحلات الهاتف التي قيدت بها. السائقون أعلاه من هواتفهم. تُقيَّم المركبة على رحلات الهاتف؛ كيلومترات جهاز التتبع أو الكاميرا لا تُقيَّم بعد.'}/>
            <InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'Excessive speeding is included within speeding totals. Driving hours represent completed-trip duration. No data means insufficient distance for scoring.':'تجاوز السرعة الشديد جزء من مجموع تجاوز السرعة. ساعات القيادة هي مدة الرحلات المكتملة. عدم وجود نقاط يعني عدم كفاية المسافة.'}/>
          </>}
        </details>}
        {reportSuiteSelected==='rag'&&<FlexibleRagReports request={request} companyId={me.role==='super_admin'?reportCompany:me.company_id} lang={lang}/>}
        {reportSuiteSelected==='performance'&&report&&<><div className="stats"><article className="stat-card"><span>{lang==='en'?'Drivers':'السائقون'}</span><strong>{report.driver_count}</strong></article><article className="stat-card"><span>{lang==='en'?'Trips':'الرحلات'}</span><strong>{report.trip_count}</strong></article><article className="stat-card"><span>{lang==='en'?'Average official score':'متوسط النتيجة الرسمية'}</span><strong>{report.average_score??'No data'}</strong></article></div>
        <div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Trips':'الرحلات'}</th><th>{lang==='en'?'Official score':'النتيجة الرسمية'}</th><th>{lang==='en'?'Risk':'المخاطر'}</th><th>{lang==='en'?'Speeding':'تجاوز السرعة'}</th><th>{lang==='en'?'Harsh braking':'الفرملة العنيفة'}</th><th>{lang==='en'?'Harsh acceleration':'التسارع العنيف'}</th><th>{lang==='en'?'Harsh cornering':'الانعطاف الحاد'}</th><th>{lang==='en'?'Last GPS':'آخر موقع GPS'}</th></tr></thead><tbody>{report.drivers.map((d:any)=><tr key={d.driver_id}><td>{d.driver_name}</td><td>{d.trips}</td><td>{d.score??'—'}</td><td>{d.risk??'—'}</td><td>{d.violations.speeding}</td><td>{d.violations.harsh_braking}</td><td>{d.violations.harsh_acceleration}</td><td>{d.violations.harsh_cornering??0}</td><td>{d.latest_location?<><a href={`https://www.openstreetmap.org/?mlat=${d.latest_location.latitude}&mlon=${d.latest_location.longitude}#map=15/${d.latest_location.latitude}/${d.latest_location.longitude}`} target="_blank" rel="noreferrer">{lang==='en'?'View map':'عرض الخريطة'}</a><small> {new Date(d.latest_location.recorded_at).toLocaleString()}</small></>:(lang==='en'?'No GPS data':'لا توجد بيانات موقع')}</td></tr>)}</tbody></table></div>

      </>}
      </section>}
      </ReportSuite>}
      {tab==='live-tracking'&&<section ref={liveSection} className={'panel nuqati-tracking-page nq-lt '+(liveWall?'is-wall':'')} dir={lang==='ar'?'rtl':'ltr'}>
        <div className="nq-lt-top">
          <div className="nq-lt-views" role="tablist" aria-label={lang==='en'?'Live Tracking views':'عروض التتبع المباشر'}>
            <button type="button" role="tab" aria-selected={liveView==='map'} className={liveView==='map'?'is-active':''} onClick={()=>setLiveView('map')}>{lang==='en'?'Map':'الخريطة'}</button>
            <button type="button" role="tab" aria-selected={liveView==='phones'} className={liveView==='phones'?'is-active':''} onClick={()=>setLiveView('phones')}>{lang==='en'?'Phones':'الهواتف'}</button>
          </div>
          <div className="nq-lt-fresh">
            {liveUpdatedSeconds!==null&&<span className={'nq-lt-pulse '+(liveUpdatedSeconds>45?'is-late':'')} role="status"><i/>{lang==='en'?`Updated ${liveAgeText(liveUpdatedSeconds,lang)} ago`:`آخر تحديث قبل ${liveAgeText(liveUpdatedSeconds,lang)}`}</span>}
            {liveView==='map'&&<button type="button" className={'nq-lt-wall '+(liveWall?'is-on':'')} aria-pressed={liveWall} onClick={toggleLiveWall}>{liveWall?(lang==='en'?'Leave wall screen':'إنهاء شاشة العرض'):(lang==='en'?'Wall screen':'شاشة العرض')}</button>}
            <button type="button" className="nq-icon-button nq-lt-refresh" disabled={!reportCompany&&me.role==='super_admin'} title={lang==='en'?'Refresh positions':'تحديث المواقع'} aria-label={lang==='en'?'Refresh positions':'تحديث المواقع'} onClick={()=>void fetchLiveSnapshot()}><RefreshCw size={16}/></button>
          </div>
        </div>
        {liveError&&<div className="notice" role="alert">{liveError}</div>}
        {liveView==='phones'&&<>
        {Boolean(activeCompanyId)&&<div className="nq-live-connection-panel">
          <div className="nq-live-connection-heading"><div><h3>{lang==='en'?'Driver connectivity & phone upload queues':'اتصال السائقين وقوائم الرفع في الهواتف'}<InfoTip lang={lang} text={lang==='en'?'Last seen is a server-confirmed heartbeat. Queued counts are the last values reported by the phone, not a live reading during an outage.':'آخر اتصال هو آخر إشارة مؤكدة من الخادم. أعداد الانتظار هي آخر قيم أرسلها الهاتف، وليست قراءة مباشرة أثناء الانقطاع.'}/></h3></div></div>
          <div className="table-wrap"><table><thead><tr>
            <th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Last seen by server':'آخر اتصال بالخادم'}</th><th>{lang==='en'?'Connection':'الاتصال'}</th><th>{lang==='en'?'Queued GPS':'نقاط GPS المنتظرة'}</th><th>{lang==='en'?'Queued events':'الأحداث المنتظرة'}</th><th>{lang==='en'?'Queued trips':'الرحلات المنتظرة'}</th>
          </tr></thead><tbody>{drivers.filter(d=>String(d.company_id)===activeCompanyId).map(d=>{
            const hb=trackingHeartbeats.find(h=>h.driver_id===d.id&&String(h.company_id)===activeCompanyId);
            const fresh=!!hb&&Date.now()-new Date(hb.received_at).getTime()<=90000;
            return <tr key={d.id}><td>{d.full_name}</td><td>{hb?new Date(hb.received_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB'):(lang==='en'?'Never reported':'لم يتصل بعد')}</td><td><span className={'nq-connection-state '+(fresh?'is-online':'is-unknown')}>{!hb?(lang==='en'?'Unknown':'غير معروف'):fresh?(lang==='en'?'Connected':'متصل'):(lang==='en'?'Stale / unconfirmed':'قديم / غير مؤكد')}</span></td><td>{lastReportedQueue(hb,'queued_gps_points')}</td><td>{lastReportedQueue(hb,'queued_safety_events')}</td><td>{lastReportedQueue(hb,'queued_trips')}</td></tr>;
          })}</tbody></table></div>
          <InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'* Last reported before communication stopped. Actual phone queue may have grown. “Stale” does not mean the driver is parked or tracking has stopped.':'* آخر قيمة قبل انقطاع الاتصال، وقد تكون بيانات الهاتف المعلقة قد زادت. البيانات القديمة لا تعني توقف السيارة أو التتبع.'}/>
        </div>}
        {!activeCompanyId&&<div className="empty">{lang==='en'?'Choose a company to see its phones.':'اختر شركة لعرض هواتفها.'}</div>}
        {['super_admin','company_admin'].includes(me.role)&&<details className="nuqati-live-active-settings"><summary>{lang==='en'?'Configure active event types':'إعداد الأحداث النشطة'}</summary><div>{eventKinds.map(kind=><label key={kind}><input type="checkbox" checked={liveActiveKinds.includes(kind)} onChange={e=>setLiveActiveKinds(prev=>e.target.checked?[...prev,kind]:prev.filter(k=>k!==kind))}/>{kind.replaceAll('_',' ')}</label>)}</div><button type="button" className="primary" onClick={()=>void saveLiveEventKinds()}>{lang==='en'?'Save active events':'حفظ الأحداث النشطة'}</button></details>}
        </>}
        {liveView==='map'&&(liveSnapshot?<div className={'nq-lt-stage '+(liveListFolded?'is-folded':'')}>
          <aside className="nq-lt-list" aria-label={lang==='en'?'Vehicles':'المركبات'}>
            <div className="nq-lt-listviews" role="tablist">
              <button type="button" role="tab" aria-selected={liveListView==='vehicles'} className={liveListView==='vehicles'?'is-active':''} onClick={()=>setLiveListView('vehicles')}>{lang==='en'?'Vehicles':'المركبات'}</button>
              <button type="button" role="tab" aria-selected={liveListView==='events'} className={liveListView==='events'?'is-active':''} onClick={()=>setLiveListView('events')}>{lang==='en'?'Events':'الأحداث'}{liveFeed.length>0&&<b>{liveFeed.length}</b>}</button>
            </div>
            {liveListView==='events'&&<div className="nq-lt-rows nq-lt-feed">
              {liveFeed.map(e=>{
                const who=livePositions.find(p=>p.driver_id===e.driver_id);
                return <button key={e.id} type="button" className={'nq-lt-feed-row '+(e.layer==='active'?'is-active':'')} onClick={()=>{if(who&&visibleLivePositions.some(p=>p.vehicle_id===who.vehicle_id))setLiveVehicleId(who.vehicle_id);setLiveFocus({latitude:e.latitude,longitude:e.longitude,key:`${e.id}:${Date.now()}`});}}>
                  <EventMark type={e.type} size={20} lang={lang}/><span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong>{liveEventLabel(e.type,lang)}</strong><span className="nq-lt-speed">{liveEventValue(e.type,e.value,lang)}</span></span>
                  <span className="nq-lt-row-line nq-lt-row-sub"><span dir="auto">{who?`${who.plate} · ${who.driver_name||'—'}`:'—'}</span><span className="nq-lt-age">{new Date(e.recorded_at).toLocaleTimeString(lang==='ar'?'ar-SA':'en-GB',{timeZone:'Asia/Riyadh',hour:'2-digit',minute:'2-digit'})}</span></span></span>
                </button>;})}
              {liveFeed.length===0&&<div className="nq-lt-none"><strong>{lang==='en'?'No events in the last 30 minutes':'لا أحداث خلال آخر ٣٠ دقيقة'}</strong></div>}
            </div>}
            {liveListView==='vehicles'&&<>
            <div className="nq-lt-chips" role="group" aria-label={lang==='en'?'Filter by status':'التصفية حسب الحالة'}>
              {([['all',lang==='en'?'All':'الكل',livePositions.length,''],['moving',lang==='en'?'Moving':'متحركة',liveMovingCount,'moving'],['stationary',lang==='en'?'Stopped':'متوقفة',liveStationaryCount,'stationary'],['offline',lang==='en'?'Offline':'غير متصلة',liveUnknownCount,'unknown']] as [LiveMotionFilter,string,number,string][]).map(([id,text,count,dot])=>
                <button key={id} type="button" className={'nq-lt-chip '+(liveMotionFilter===id?'is-active':'')} aria-pressed={liveMotionFilter===id} onClick={()=>{if(id==='all'){setLiveMotionFilter('all');setLiveVehicleId(null);}else chooseLiveMotion(id);}}>{dot&&<i className={'nuqati-live-dot '+dot}/>}<span>{text}</span><b>{count}</b></button>)}
            </div>
            <div className="nq-lt-find">
              <div className="nq-lt-search"><Search size={15}/><input aria-label={lang==='en'?'Search vehicles by plate or driver':'البحث عن مركبة باللوحة أو السائق'} placeholder={lang==='en'?'Plate or driver':'اللوحة أو السائق'} value={fleetVehicleSearch} onChange={e=>setFleetVehicleSearch(e.target.value)}/>{fleetVehicleSearch&&<button type="button" aria-label={lang==='en'?'Clear search':'مسح البحث'} onClick={()=>setFleetVehicleSearch('')}><X size={14}/></button>}</div>
              <select className="nq-lt-sort" aria-label={lang==='en'?'Sort vehicles':'ترتيب المركبات'} value={liveSort} onChange={e=>setLiveSort(e.target.value as LiveSort)}>
                <option value="moving">{lang==='en'?'Moving first':'المتحركة أولاً'}</option><option value="recent">{lang==='en'?'Last update':'آخر تحديث'}</option><option value="plate">{lang==='en'?'Plate':'اللوحة'}</option>
              </select>
            </div>
            {livePin&&<div className="nq-lt-near"><MapPin size={13}/><span>{lang==='en'?'Nearest to the pin first':'الأقرب إلى العلامة أولاً'}</span><button type="button" onClick={()=>{setLivePin(null);setLivePicking(false);}}>{lang==='en'?'Clear':'مسح'}</button></div>}
            <div className="nq-lt-rows">
              {visibleLivePositions.map(p=>{
                const kind=p.state==='moving'?'moving':p.state==='stationary'?'stationary':'unknown';
                const inside=(p.geofences||[]).filter(z=>z.status==='inside').map(z=>z.name).join(', ');
                const alerts=p.driver_id!==null?(liveEventCounts.get(p.driver_id)||0):0;
                return <div key={p.vehicle_id} className={'nq-lt-row is-'+kind+(displayedLiveVehicleId===p.vehicle_id?' is-selected':'')}>
                  <button type="button" className="nq-lt-row-main" aria-pressed={displayedLiveVehicleId===p.vehicle_id} onClick={()=>setLiveVehicleId(displayedLiveVehicleId===p.vehicle_id?null:p.vehicle_id)}>
                    <i className={'nuqati-live-dot '+kind} title={kind==='moving'?(lang==='en'?'Moving':'متحركة'):kind==='stationary'?(lang==='en'?'Stopped':'متوقفة'):(lang==='en'?'Offline / uncertain':'غير متصلة / غير مؤكدة')}/>
                    <span className="nq-lt-row-text">
                      <span className="nq-lt-row-line"><strong dir="auto">{p.plate}</strong>{p.vehicle_class&&<span className={'nq-vclass nq-vclass-'+String(p.vehicle_class).toLowerCase()}>{p.vehicle_class}</span>}{alerts>0&&<span className="nq-lt-alert" title={lang==='en'?`${alerts} active event(s) in the last 30 minutes`:`${alerts} حدث نشط خلال آخر ٣٠ دقيقة`}>{alerts}</span>}<span className="nq-lt-speed">{kind==='unknown'||p.speed_kmh==null?'—':<><b>{Math.round(Number(p.speed_kmh))}</b> {lang==='en'?'km/h':'كم/س'}</>}</span></span>
                      <span className="nq-lt-row-line nq-lt-row-sub"><span dir="auto">{p.driver_name||(lang==='en'?'No driver':'لا يوجد سائق')}{inside&&<> · <MapPin size={11}/>{inside}</>}</span><span className="nq-lt-age" title={p.recorded_at?new Date(p.recorded_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB',{timeZone:'Asia/Riyadh'}):''}>{livePin&&typeof p.latitude==='number'&&typeof p.longitude==='number'?distanceText(distanceKm(livePin[0],livePin[1],p.latitude,p.longitude),lang):p.state==='privacy'?(lang==='en'?'Private':'خاص'):liveAgeText(p.age_seconds,lang)}</span></span>
                    </span>
                  </button>
                  {['super_admin','company_admin','fleet_manager'].includes(me.role)&&<button type="button" className="nq-lt-ask" title={lang==='en'?'Request position':'طلب الموقع'} aria-label={lang==='en'?`Request position of ${p.plate}`:`طلب موقع ${p.plate}`} onClick={()=>void requestNewLivePosition(p.vehicle_id)}><RefreshCw size={13}/></button>}
                </div>;})}
              {visibleLivePositions.length===0&&<div className="nq-lt-none"><Search size={22}/><strong>{lang==='en'?'No matching vehicles':'لا توجد مركبات مطابقة'}</strong><button type="button" className="refresh" onClick={clearLiveFilters}>{lang==='en'?'Reset filters':'إعادة التصفية'}</button></div>}
            </div>
            </>}
            {liveRequestMessage&&<div className="nq-lt-feedback" role="status">{liveRequestMessage}</div>}
          </aside>
          <div className="nq-lt-map">
            <button type="button" className="nq-lt-fold" aria-expanded={!liveListFolded} title={liveListFolded?(lang==='en'?'Show the vehicle list':'إظهار قائمة المركبات'):(lang==='en'?'Hide the vehicle list':'إخفاء قائمة المركبات')} aria-label={liveListFolded?(lang==='en'?'Show the vehicle list':'إظهار قائمة المركبات'):(lang==='en'?'Hide the vehicle list':'إخفاء قائمة المركبات')} onClick={()=>setLiveListFolded(v=>!v)}>{liveListFolded?'›':'‹'}</button>
            <details className="nq-lt-layers"><summary>{lang==='en'?'Layers':'الطبقات'}</summary><div>
              <label><input type="checkbox" checked={liveShowZones} onChange={e=>setLiveShowZones(e.target.checked)}/>{lang==='en'?'Geofences':'المناطق الجغرافية'}</label>
              <label><input type="checkbox" checked={liveShowActive} onChange={e=>setLiveShowActive(e.target.checked)}/>{lang==='en'?'Active events':'الأحداث النشطة'}</label>
              {['super_admin','company_admin','fleet_manager'].includes(me.role)&&<label><input type="checkbox" checked={liveShowPassive} onChange={e=>setLiveShowPassive(e.target.checked)}/>{lang==='en'?'Reference events':'أحداث مرجعية'}</label>}
              <label><input type="checkbox" checked={liveLabels} onChange={e=>setLiveLabels(e.target.checked)}/>{lang==='en'?'Plates always':'اللوحات دائماً'}</label>
              {liveMapHasSatellite&&<label><input type="checkbox" checked={liveBase==='satellite'} onChange={e=>setLiveBase(e.target.checked?'satellite':'streets')}/>{lang==='en'?'Satellite':'القمر الصناعي'}</label>}
            </div></details>
            <button type="button" className={'nq-lt-nearest '+(livePicking?'is-on':'')} aria-pressed={livePicking} title={lang==='en'?'Click the map to list the nearest vehicles':'انقر على الخريطة لعرض أقرب المركبات'} onClick={()=>{setLivePicking(v=>!v);if(livePicking)setLivePin(null);}}>{livePicking?(lang==='en'?'Click the map…':'انقر على الخريطة…'):(lang==='en'?'Nearest':'الأقرب')}</button>
            <LiveFleetMap lang={lang} positions={visibleLivePositions} zones={liveSnapshot.zones||[]} events={liveSnapshot.events||[]} selectedVehicleId={displayedLiveVehicleId} showZones={liveShowZones} showActive={liveShowActive} showPassive={liveShowPassive} limitEventsToPositions={liveMotionFilter!=='all'||Boolean(fleetVehicleSearch.trim())} fitKey={`${reportCompany}|${liveMotionFilter}|${liveWall&&displayedLiveVehicleId===null?liveFetchedAt:''}`} trail={liveTrail} follow={liveFollow} base={liveBase} labels={liveLabels||liveWall} picking={livePicking} pin={livePin} focus={liveFocus} replay={liveReplay} hiddenMarks={liveHiddenMarks}
              onFollowOff={()=>setLiveFollow(false)} onSelect={id=>setLiveVehicleId(id)} onPoint={(latitude,longitude)=>{setLivePin([latitude,longitude]);setLivePicking(false);setLiveListView('vehicles');setLiveListFolded(false);}}/>
            {MARK_GROUPS.some(g=>liveMarkCounts[g]>0)&&<div className="nq-lt-marks" role="group" aria-label={lang==='en'?'Violations on the map: click a kind to hide or show it':'المخالفات على الخريطة: انقر على نوع لإخفائه أو إظهاره'}>
              {MARK_GROUPS.filter(g=>liveMarkCounts[g]>0).map(g=>{const off=liveHiddenMarks.includes(g);
                return <button key={g} type="button" className={off?'is-off':''} aria-pressed={!off} title={(off?(lang==='en'?'Show: ':'إظهار: '):(lang==='en'?'Hide: ':'إخفاء: '))+MARKS[g][lang]} onClick={()=>setLiveHiddenMarks(v=>off?v.filter(x=>x!==g):[...v,g])}><EventMark group={g} size={18} lang={lang}/><span>{MARKS[g][lang]}</span><b>{liveMarkCounts[g]}</b></button>;})}
            </div>}
            <div className="nq-lt-about">
              <InfoTip lang={lang} text={lang==='en'?'Locations reflect the last reported GPS fix, not guaranteed current positions. Grey status means stale, private or uncertain GPS. Vehicle status uses valid GPS from the last 5 minutes: moving ≥5 km/h, stationary ≤2 km/h. Other readings are uncertain or offline. Active event layers can be configured independently of historical records.':'المواقع هي آخر قراءات GPS وليست بالضرورة المواقع الحالية. الحالة الرمادية تعني معلومات قديمة أو خاصة أو غير مؤكدة. تعتمد حالة المركبة على GPS صالح خلال آخر ٥ دقائق: متحركة بسرعة ٥ كم/س فأكثر ومتوقفة بسرعة ٢ كم/س فأقل. القراءات الأخرى غير مؤكدة أو غير متصلة. يمكن ضبط طبقات الأحداث بمعزل عن السجل التاريخي.'}/>
            </div>
          </div>
          {selectedLivePosition&&<LiveVehiclePanel key={selectedLivePosition.vehicle_id} lang={lang} position={selectedLivePosition} companyId={me.role==='super_admin'?reportCompany:''} refreshKey={liveFetchedAt}
            canAsk={['super_admin','company_admin','fleet_manager'].includes(me.role)} canMessage={['super_admin','company_admin','fleet_manager'].includes(me.role)} canShare={['super_admin','company_admin','fleet_manager'].includes(me.role)} call={request} load={request} ageText={liveAgeText}
            follow={liveFollow} trailOn={liveTrailOn} onFollow={setLiveFollow} onTrailOn={setLiveTrailOn} onTrail={setLiveTrail} onReplay={setLiveReplay} onClose={()=>setLiveVehicleId(null)}
            onHistory={()=>{setHistoryVehicleId(String(selectedLivePosition.vehicle_id));setTab('historical-tracking');}} onMessage={()=>setTab('messages')} onAsk={()=>void requestNewLivePosition(selectedLivePosition.vehicle_id)}/>}
        </div>:<div className="empty">{lang==='en'?'Choose a company to load vehicle positions.':'اختر شركة لعرض مواقع المركبات.'}</div>)}
      </section>}
      {tab==='historical-tracking'&&<section className="panel nuqati-trips-page nuqati-history-page">
        <div className="nq-lt nq-hx-switch"><div className="nq-lt-views" role="tablist" aria-label={lang==='en'?'Historical Tracking views':'عروض التتبع التاريخي'}>
          <button type="button" role="tab" aria-selected={historyView==='trips'} className={historyView==='trips'?'is-active':''} onClick={()=>setHistoryView('trips')}>{lang==='en'?'Trips':'الرحلات'}</button>
          <button type="button" role="tab" aria-selected={historyView==='vehicles'} className={historyView==='vehicles'?'is-active':''} onClick={()=>setHistoryView('vehicles')}>{lang==='en'?'Vehicles':'المركبات'}</button>
          <button type="button" role="tab" aria-selected={historyView==='map'} className={historyView==='map'?'is-active':''} onClick={()=>setHistoryView('map')}>{lang==='en'?'Map':'الخريطة'}</button>
        </div></div>
        {historyView==='map'&&((me.role!=='super_admin'||Boolean(reportCompany))
          ?<HistoryExplorer key={reportCompany} lang={lang} companyId={me.role==='super_admin'?reportCompany:''} load={request} initialVehicleId={historyVehicleId} initialDate={historyDay}
              vehicles={vehicles.filter(v=>me.role!=='super_admin'||String(v.company_id)===reportCompany).map(v=>({id:v.id,plate_number:v.plate_number,make_model:v.make_model}))}/>
          :<div className="nuqati-history-no-company"><Route size={32}/><strong>{lang==='en'?'Select a company above':'اختر شركة من الأعلى'}</strong></div>)}
        {historyView==='vehicles'&&((me.role!=='super_admin'||Boolean(reportCompany))
          ?<VehicleTrips key={reportCompany} lang={lang} companyId={me.role==='super_admin'?reportCompany:''} load={request} initialVehicleId={historyVehicleId}
              vehicles={vehicles.filter(v=>me.role!=='super_admin'||String(v.company_id)===reportCompany).map(v=>({id:v.id,plate_number:v.plate_number,make_model:v.make_model}))}
              onShowDay={(vehicleId,date)=>{setHistoryVehicleId(String(vehicleId));setHistoryDay(date);setHistoryView('map');}}/>
          :<div className="nuqati-history-no-company"><Route size={32}/><strong>{lang==='en'?'Select a company above':'اختر شركة من الأعلى'}</strong></div>)}
        {historyView==='trips'&&<>
        <header className="nuqati-history-hero">
          <div className="nuqati-history-hero-title">
            
            
          </div>
          <div className="nuqati-history-hero-actions">
            <label>{lang==='en'?'Report period':'فترة التقرير'}
              <select aria-label={lang==='en'?'Historical report period':'فترة تقرير التتبع التاريخي'} value={reportPeriod} onChange={e=>{const period=e.target.value;setReportPeriod(period);setPreciseTrips(null);setSelectedTripId(null);setSelectedRoute(null);setHistoryRoutes({});stopRangePlayback();void fetchReport(period,'',reportCompany);}}>
                {(['daily','weekly','monthly','yearly'] as const).map(x=><option key={x} value={x}>{({daily:lang==='en'?'Today':'اليوم',weekly:lang==='en'?'This week':'هذا الأسبوع',monthly:lang==='en'?'This month':'هذا الشهر',yearly:lang==='en'?'This year':'هذا العام'})[x]}</option>)}
              </select>
            </label>
            <button type="button" className="primary" disabled={reportLoading||rangeSearching||(!reportCompany&&me.role==='super_admin')} onClick={()=>preciseTrips!==null?void loadPreciseTrips():void fetchReport(reportPeriod,'',reportCompany)}><RefreshCw size={16}/>{reportLoading||rangeSearching?(lang==='en'?'Loading…':'جار التحميل…'):(lang==='en'?'Refresh trips':'تحديث الرحلات')}</button>
          </div>
        </header>
        {(report||preciseTrips)?(()=>{
          const trips:any[]=preciseTrips??(report?.drivers||[]).flatMap((d:any)=>(d.trip_details||[]).map((t:any)=>({...t,driver_name:d.driver_name,driver_id:d.driver_id})));
          const eventCount=(t:any):number=>eventCountOf(t);
          const vehicleFor=(t:any)=>vehicles.find(v=>v.id===t.vehicle_id);
          const baseTrips=trips.filter((t:any)=>(!historyDriverId||String(t.driver_id)===historyDriverId)&&(!historyVehicleId||String(t.vehicle_id)===historyVehicleId)&&(!historySite||driverDetails[String(t.driver_id)]?.site_name===historySite)&&(!tripSearch||`${t.id} ${t.driver_name||''} ${vehicleFor(t)?.plate_number||''} ${vehicleFor(t)?.make_model||''}`.toLowerCase().includes(tripSearch.trim().toLowerCase())));
          const filteredTrips=baseTrips.filter((t:any)=>(tripStatusFilter==='all'||t.status===tripStatusFilter)&&(!historyEventsOnly||eventCount(t)>0));
          const shown:any[]=sortTrips(filteredTrips,tripSort.key,tripSort.dir,(t:any)=>vehicleFor(t)?.plate_number||'',Date.now());
          const totalKm=shown.reduce((sum:number,t:any)=>sum+Number(t.distance_km||0),0);
          const totalMinutes=shown.reduce((sum:number,t:any)=>sum+Math.max(0,(new Date(t.ended_at||Date.now()).getTime()-new Date(t.started_at).getTime())/60000),0);
          const violations=shown.reduce((sum:number,t:any)=>sum+eventCount(t),0);
          const activeCount=baseTrips.filter((t:any)=>t.status==='active').length;
          const completedCount=baseTrips.filter((t:any)=>t.status==='completed').length;
          const eventsCount=baseTrips.filter((t:any)=>eventCount(t)>0).length;
          const hasCompany=me.role!=='super_admin'||Boolean(reportCompany);
          const resetHistoryFilters=()=>{setHistoryDriverId('');setHistoryVehicleId('');setHistorySite('');setTripFrom('');setTripTo('');setPreciseTrips(null);setTripSearch('');setTripStatusFilter('all');setHistoryEventsOnly(false);setTripSort(DEFAULT_SORT);setSelectedTripId(null);setSelectedRoute(null);setHistoryRoutes({});stopRangePlayback();};
          const visibleSelectedTripId=shown.some((t:any)=>t.id===selectedTripId)?selectedTripId:null;
          return <div className="nuqati-history-content">
            <div className="nuqati-history-kpis" aria-label={lang==='en'?'Filtered trip statistics':'إحصائيات الرحلات بعد التصفية'}>
              <article><span><Route size={16}/>{lang==='en'?'Matching trips':'الرحلات المطابقة'}</span><strong>{shown.length.toLocaleString('en-US')}</strong><small>{lang==='en'?'of '+trips.length+' loaded trips':'من أصل '+trips.length+' رحلة محمّلة'}</small></article>
              <article><span><MapPin size={16}/>{lang==='en'?'Distance traveled':'المسافة المقطوعة'}</span><strong>{totalKm.toFixed(1)} <em>{lang==='en'?'km':'كم'}</em></strong></article>
              <article><span><Clock3 size={16}/>{lang==='en'?'Driving time':'وقت القيادة'}</span><strong>{Math.floor(totalMinutes/60)}<em>{lang==='en'?'h':'س'}</em> {Math.floor(totalMinutes%60)}<em>{lang==='en'?'m':'د'}</em></strong></article>
              <article><span><Shield size={16}/>{lang==='en'?'Safety events':'أحداث السلامة'}</span><strong>{violations.toLocaleString('en-US')}</strong></article>
              <article><span><Activity size={16}/>{lang==='en'?'Active journeys':'الرحلات الجارية'}</span><strong>{shown.filter((t:any)=>t.status==='active').length}</strong></article>
            </div>
            <div className="nuqati-history-filters">
              <div className="nuqati-history-section-heading"><div><h3>{lang==='en'?'Find a journey':'البحث عن رحلة'}</h3></div>
                <button type="button" className="nuqati-history-reset" onClick={resetHistoryFilters}><X size={15}/>{lang==='en'?'Reset filters':'إعادة ضبط التصفية'}</button>
              </div>
              <div className="nuqati-history-status-tabs" role="group" aria-label={lang==='en'?'Trip status filter':'تصفية حالة الرحلة'}>
                <button type="button" className={tripStatusFilter==='all'&&!historyEventsOnly?'is-active':''} aria-pressed={tripStatusFilter==='all'&&!historyEventsOnly} onClick={()=>{setTripStatusFilter('all');setHistoryEventsOnly(false)}}>{lang==='en'?'All trips':'كل الرحلات'}<b>{baseTrips.length}</b></button>
                <button type="button" className={tripStatusFilter==='active'&&!historyEventsOnly?'is-active':''} aria-pressed={tripStatusFilter==='active'&&!historyEventsOnly} onClick={()=>{setTripStatusFilter('active');setHistoryEventsOnly(false)}}><i className="nuqati-history-state-dot active"/>{lang==='en'?'Active':'جارية'}<b>{activeCount}</b></button>
                <button type="button" className={tripStatusFilter==='completed'&&!historyEventsOnly?'is-active':''} aria-pressed={tripStatusFilter==='completed'&&!historyEventsOnly} onClick={()=>{setTripStatusFilter('completed');setHistoryEventsOnly(false)}}><i className="nuqati-history-state-dot complete"/>{lang==='en'?'Completed':'مكتملة'}<b>{completedCount}</b></button>
                <button type="button" className={historyEventsOnly?'is-active':''} aria-pressed={historyEventsOnly} onClick={()=>{setTripStatusFilter('all');setHistoryEventsOnly(true)}}><Shield size={14}/>{lang==='en'?'With events':'بها أحداث'}<b>{eventsCount}</b></button>
              </div>
              <div className="nuqati-history-filter-grid">
                <label>{lang==='en'?'Driver':'السائق'}<select aria-label={lang==='en'?'Historical driver filter':'تصفية السائق'} value={historyDriverId} onChange={e=>setHistoryDriverId(e.target.value)}><option value="">{lang==='en'?'All drivers':'جميع السائقين'}</option>{drivers.filter(d=>me.role!=='super_admin'||String(d.company_id)===reportCompany).map(d=><option key={d.id} value={d.id}>{d.full_name}</option>)}</select></label>
                <label>{lang==='en'?'Vehicle':'المركبة'}<select aria-label={lang==='en'?'Historical vehicle filter':'تصفية المركبة'} value={historyVehicleId} onChange={e=>setHistoryVehicleId(e.target.value)}><option value="">{lang==='en'?'All vehicles':'جميع المركبات'}</option>{vehicles.filter(v=>me.role!=='super_admin'||String(v.company_id)===reportCompany).map(v=><option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}</select></label>
                {!isIndividual(companies.find(c=>String(c.id)===(me.role==='super_admin'?reportCompany:String(me.company_id))))&&<label>{lang==='en'?'Site / department':'الموقع / القسم'}<select aria-label={lang==='en'?'Historical site filter':'تصفية الموقع'} value={historySite} onChange={e=>setHistorySite(e.target.value)}><option value="">{lang==='en'?'All sites':'جميع المواقع'}</option>{[...new Set(drivers.filter(d=>me.role!=='super_admin'||String(d.company_id)===reportCompany).map(d=>driverDetails[String(d.id)]?.site_name||'').filter(Boolean))].sort().map(site=><option key={site} value={site}>{site}</option>)}</select></label>}
              </div>
              <details className="nuqati-history-range" open={Boolean(tripFrom||tripTo)}><summary><Clock3 size={16}/>{lang==='en'?'Custom date and time range':'نطاق تاريخ ووقت مخصص'}{preciseTrips!==null&&<span className="nuqati-history-range-pill">{lang==='en'?'Custom range active':'النطاق المخصص مفعّل'}</span>}</summary>
                <div className="nuqati-history-range-body"><label>{lang==='en'?'From (your local time)':'من (توقيت جهازك)'}<input type="datetime-local" value={tripFrom} onChange={e=>setTripFrom(e.target.value)}/></label><label>{lang==='en'?'To (your local time)':'إلى (توقيت جهازك)'}<input type="datetime-local" value={tripTo} onChange={e=>setTripTo(e.target.value)}/></label>
                  <button type="button" className="primary" disabled={rangeSearching||!hasCompany} onClick={()=>void loadPreciseTrips()}><Search size={15}/>{rangeSearching?(lang==='en'?'Searching…':'جار البحث…'):(lang==='en'?'Search range':'بحث في النطاق')}</button>
                  <button type="button" className="refresh" onClick={()=>{setPreciseTrips(null);setTripFrom('');setTripTo('');setSelectedTripId(null);setSelectedRoute(null);setHistoryRoutes({});stopRangePlayback();}}>{lang==='en'?'Back to report period':'العودة إلى فترة التقرير'}</button>
                </div><InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'Exact-time search retrieves up to 1,000 trips. Apply the range again after changing a driver or vehicle to search on the server.':'يعرض البحث الدقيق حتى ١٠٠٠ رحلة. أعد تطبيق النطاق بعد تغيير السائق أو المركبة ليُعاد البحث على الخادم.'}/>
              </details>
            </div>
            <TripsTable lang={lang} trips={shown} loaded={trips.length} vehicleFor={vehicleFor} search={tripSearch} onSearch={setTripSearch} sort={tripSort} onSort={setTripSort}
              onOpen={id=>void viewTripRoute(id)} onPlay={()=>void startRangePlayback(chronologicalIds(shown))} playDisabled={!shown.length||routeLoading}
              onDelete={canDeleteTrip?(id,status)=>void deleteTripFromWeb(id,status):null}
              onPassenger={['super_admin','company_admin','fleet_manager'].includes(me.role)?id=>void markTripPassenger(id):null} onResetFilters={resetHistoryFilters}/>
            {visibleSelectedTripId!==null&&(()=>{
              const open=shown.find((t:any)=>t.id===visibleSelectedTripId);if(!open)return null;
              const ids=shown.map((t:any)=>t.id);
              const move=(id:number|null)=>()=>{if(id===null)return;stopRangePlayback();void viewTripRoute(id);};
              const prevId=neighbour(ids,open.id,-1),nextId=neighbour(ids,open.id,1);
              const plotted=Object.keys(historyRoutes).map(Number);
              return <TripDialog lang={lang} trip={open} vehicle={vehicleFor(open)} route={selectedRoute&&selectedRoute.trip_id===open.id?selectedRoute:null} loading={routeLoading}
                position={ids.indexOf(open.id)+1} total={ids.length} onPrev={prevId===null?null:move(prevId)} onNext={nextId===null?null:move(nextId)}
                layers={historyLayers} onLayers={setHistoryLayers}
                compareRoutes={Object.values(historyRoutes)} compareBusy={historyBusy} onToggleCompare={id=>void toggleHistoryTrip(id)}
                compareOptions={shown.filter((t:any)=>canAddCompare(plotted,t.id,open.id)).map((t:any)=>({id:t.id,label:`#${t.id} · ${vehicleFor(t)?.plate_number||'—'} · ${riyadhDate(t.started_at,lang)}`}))}
                queue={{playing:rangePlaying,position:rangeCursor+1,length:rangePlaying?rangeQueue.length:shown.length,canStart:shown.length>0}}
                onPlayQueue={()=>void startRangePlayback(chronologicalIds(shown))} onStopQueue={stopRangePlayback} onPlaybackEnded={nextRangeTrip}
                canDelete={canDeleteTrip} onDeleteTrip={()=>void deleteTripFromWeb(open.id,open.status)} onDeleteEvent={eventId=>void deleteTripEvent(open.id,eventId)}
                onExportKml={()=>exportHistoryKml(selectedRoute)}
                onClose={()=>{historyRouteRequestRef.current++;setSelectedTripId(null);setSelectedRoute(null);setRouteLoading(false);setHistoryRoutes({});stopRangePlayback();}}/>;
            })()}
            <InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'GPS paths and safety events reflect uploaded records. Custom date searches may be limited to the first 1,000 results; narrow the range for complete results. Times are displayed in Saudi Arabia time.':'تعرض مسارات GPS وأحداث السلامة البيانات التي رُفعت إلى الخادم. قد يقتصر البحث الزمني المخصص على أول ١٠٠٠ نتيجة؛ قلّص النطاق للحصول على نتائج كاملة. تُعرض الأوقات بتوقيت السعودية.'}/>
          </div>;
        })():<div className="nuqati-history-no-company"><Route size={32}/><strong>{lang==='en'?'No trip records loaded yet':'لم تُحمّل سجلات الرحلات بعد'}</strong><p>{lang==='en'?'Select a company above and refresh to view its trips.':'اختر شركة من الأعلى ثم حدّث لعرض رحلاتها.'}</p></div>}
        </>}
      </section>}
      {tab==='roles'&&(me.role==='super_admin'||me.role==='company_admin')&&<RolesAccess key={reportCompany} lang={lang} companyId={me.role==='super_admin'?reportCompany:''} meId={me.id} meRole={me.role} myPermissions={me.permissions??null} load={request}/>}
      {tab==='attendance'&&<AttendanceSheet key={reportCompany} lang={lang} companyId={me.role==='super_admin'?reportCompany:''} load={request}
        companyName={companies.find(c=>String(c.id)===(me.role==='super_admin'?reportCompany:String(me.company_id)))?.name||''}
        vehicles={vehicles.filter(v=>String(v.company_id)===(me.role==='super_admin'?reportCompany:String(me.company_id)))}
        canMakeCode={['super_admin','company_admin','fleet_manager'].includes(me.role)}/>}
      {tab==='sos-alerts'&&<SosAlerts key={reportCompany} lang={lang} companyId={me.role==='super_admin'?reportCompany:''} load={request}
        canAcknowledge={['super_admin','company_admin','fleet_manager'].includes(me.role)} onChanged={()=>setSosTick(n=>n+1)}/>}
      {tab==='passenger-trips'&&<PassengerTrips key={reportCompany} lang={lang} companyId={me.role==='super_admin'?reportCompany:''} load={request}
        canConvert={['super_admin','company_admin','fleet_manager'].includes(me.role)} canDelete={canDeleteTrip}
        plateOf={id=>vehicles.find(v=>v.id===id)?.plate_number||''} onChanged={()=>{if(report)void fetchReport(reportPeriod,'',reportCompany);}}/>}
      {tab==='overview' && <>
        {/* December 2026: what needs attention today, and the fleet's safety score with its trend, target, behaviours and drivers.
            Always "now": the date range under it is for the charts that follow. */}
        {/* December 2026: the platform's promise next to the fleet's live motion, at the very top (OverviewHero.tsx) */}
        <OverviewHero lang={lang} motion={overviewData?.motion} error={overviewMotionError}
          onOpenLive={document.querySelector('[data-nav="live-tracking"]')?()=>setTab('live-tracking'):undefined}/>
        <OverviewInsights key={activeCompanyId} lang={lang} companyId={me.role==='super_admin'?activeCompanyId:''} load={request}
          openPage={page=>setTab(page as typeof tab)} canOpen={page=>Boolean(document.querySelector(`[data-nav="${page}"]`))}/>
        <div className="nuqati-overview-range nq-overview-filters" aria-label={lang==='en'?'Overview date and time':'تاريخ ووقت النظرة العامة'}>
          <div className="nuqati-overview-presets"><strong className="nq-range-label">{lang==='en'?'Quick range':'فترة سريعة'}</strong>{[[1,'Today','اليوم'],[2,'Yesterday','أمس'],[7,'Week','أسبوع'],[30,'Month','شهر']].map(([days,en,ar])=><button key={String(en)} type="button" className={overviewDays===Number(days)?'is-active':''} aria-pressed={overviewDays===Number(days)} onClick={()=>{if(days===2){const d=new Date();d.setUTCDate(d.getUTCDate()-1);const date=d.toISOString().slice(0,10);setOverviewDays(2);setOverviewFrom(date);setOverviewTo(date);setOverviewFromTime('00:00');setOverviewToTime('23:59');setOverviewApplied({from:date,to:date,fromTime:'00:00',toTime:'23:59'});}else overviewPreset(Number(days));}}>{lang==='en'?en:ar}</button>)}</div>
          <label><span className="nq-overview-date-label">{lang==='en'?'From':'من'}</span> <input type="date" value={overviewFrom} onChange={e=>setOverviewFrom(e.target.value)}/><input type="time" value={overviewFromTime} onChange={e=>setOverviewFromTime(e.target.value)}/></label>
          <label><span className="nq-overview-date-label">{lang==='en'?'To':'إلى'}</span> <input type="date" value={overviewTo} onChange={e=>setOverviewTo(e.target.value)}/><input type="time" value={overviewToTime} onChange={e=>setOverviewToTime(e.target.value)}/></label>
          <button type="button" className="primary" onClick={applyOverviewRange}>{lang==='en'?'Apply':'تطبيق'}</button>
        </div>
        <div className="nuqati-overview-actions"><button type="button" className="refresh" aria-expanded={overviewCustomize} onClick={()=>setOverviewCustomize(!overviewCustomize)}><UserCog size={16}/>{lang==='en'?'Customize Overview':'تخصيص النظرة العامة'}</button></div>
        {overviewCustomize&&<div className="nuqati-overview-customize"><div><strong>{lang==='en'?'Visible overview widgets':'عناصر النظرة العامة'}</strong></div><div className="nuqati-overview-customize-list">{overviewWidgetOptions.map(o=><label key={o.id}><input type="checkbox" checked={showOverviewWidget(o.id)} onChange={e=>setOverviewWidget(o.id,e.target.checked)}/>{lang==='en'?o.en:o.ar}</label>)}</div><button className="refresh" type="button" onClick={()=>{overviewWidgetOptions.forEach(o=>setOverviewWidget(o.id,true));}}>{lang==='en'?'Show all':'إظهار الكل'}</button></div>}
        <section className="nuqati-overview-dashboard">
          <div className="nuqati-overview-toolbar"><div><h2>{lang==='en'?'Fleet utilisation & driver performance':'استخدام الأسطول وأداء السائقين'}<InfoTip lang={lang} text={lang==='en'?'Trip starts and driving-behavior events · UTC days · auto-refresh 60s':'بداية الرحلات وأحداث سلوك القيادة · أيام UTC · تحديث كل 60 ثانية'}/></h2></div><div className="nq-overview-refresh"><button type="button" className="refresh" onClick={loadOverview}><RefreshCw size={15}/>{lang==='en'?'Refresh':'تحديث'}</button></div></div>
          {overviewError&&<p className="notice">{overviewError}</p>}
          {overviewData&&<>
            {showOverviewWidget('kpis')&&<div className="nuqati-overview-kpis">{[
              [lang==='en'?'Trip distance (km)':'مسافة الرحلات (كم)',overviewData.totals.distance_km],
              [lang==='en'?'Trips':'الرحلات',overviewData.totals.trips],
              [lang==='en'?'Drivers with trips':'سائقون لديهم رحلات',overviewData.totals.drivers_active],
              [lang==='en'?'Driving-behavior events':'أحداث سلوك القيادة',overviewData.totals.violations]
            ].map(([name,value])=><article key={String(name)}><small>{name}</small><strong>{Number(value).toLocaleString()}</strong></article>)}</div>}
            <div className="nuqati-overview-grid">
              {showOverviewWidget('vehicleUse')&&<VehicleUseCard key={activeCompanyId} lang={lang} companyId={me.role==='super_admin'?activeCompanyId:''} load={request}
                onOpenVehicle={id=>{const v=vehicles.find(x=>x.id===id);if(v)beginVehicleEdit(v);else setTab('vehicles');}}
                onOpenBoard={document.querySelector('[data-nav="assignment-board"]')?()=>setTab('assignment-board'):undefined}/>}
                            {showOverviewWidget('distance')&&<OverviewBars title={lang==='en'?'Distance of trips started each day (km)':'مسافة الرحلات التي بدأت يومياً (كم)'} rows={overviewData.days} series={[{key:'distance_km',label:lang==='en'?'Km':'كم',color:'#5b9de3'}]}/>}
{showOverviewWidget('violations')&&<OverviewBars title={lang==='en'?'Daily driving-behavior events':'أحداث سلوك القيادة اليومية'} rows={overviewData.days} series={[{key:'speeding',label:lang==='en'?'Speeding':'السرعة',color:'#ef7777'},{key:'harsh_braking',label:lang==='en'?'Braking':'فرملة',color:'#e6ab57'},{key:'harsh_acceleration',label:lang==='en'?'Acceleration':'تسارع',color:'#5baee2'},{key:'harsh_cornering',label:lang==='en'?'Cornering':'انعطاف',color:'#ab87e3'}]}/>}
            </div>
            {showOverviewWidget('insights')&&<div className="nuqati-overview-insights"><article><small>{lang==='en'?'Fleet vehicles':'مركبات الأسطول'}</small><strong>{Number(overviewData.vehicle_count||0).toLocaleString()}</strong></article><article><small>{lang==='en'?'Unique vehicles with trips in period':'المركبات الفريدة ذات الرحلات خلال الفترة'}</small><strong>{Number(overviewData.totals.vehicles_with_trips||0)}</strong></article><article><small>{lang==='en'?'Driving-behavior events':'أحداث سلوك القيادة'}</small><strong>{overviewData.totals.violations}</strong></article></div>}
            <InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'All daily figures use UTC trip-start dates. Trip distance includes active and completed trips and is assigned to the day the trip started. Vehicle use counts a vehicle as used when a real trip started in the last 7 days; trips not yet uploaded from a phone without signal are not counted. Driving-behavior events include severe variants but exclude GPS speeding-session and geofence notification records.':'تعتمد الأرقام اليومية على تاريخ بدء الرحلة بتوقيت UTC. تشمل المسافة الرحلات الجارية والمكتملة وتُنسب إلى يوم بدء الرحلة. تُعد المركبة مستخدمة إذا بدأت لها رحلة فعلية خلال آخر 7 أيام؛ الرحلات التي لم تُرفع بعد من جوال بلا إشارة لا تُحسب. تشمل أحداث سلوك القيادة الحالات الشديدة وتستثني سجلات جلسات السرعة وإشعارات النطاق الجغرافي.'}/>
          </>}
        </section>




      </>}
      {tab==='vehicles' && (creatingVehicle
        ? <VehicleEditPage key="new-vehicle" vehicle={null} companyId={Number(activeCompanyId)}
            companyName={companies.find(c=>String(c.id)===activeCompanyId)?.name||`#${activeCompanyId}`}
            drivers={drivers} vehicles={vehicles} lang={lang} canEdit canCorrectOdometer={false}
            onClose={()=>setCreatingVehicle(false)} onSave={async()=>{}} onCreate={createVehicleFromEditor} photo={token?{api:API,token}:undefined}/>
        : editingVehicleId!==null
        ? (()=>{const target=vehicles.find(v=>v.id===editingVehicleId);
          return target?<><VehicleStatusCard key={'status-'+target.id} vehicleId={target.id} plate={target.plate_number} status={target.status} lang={lang} request={request}
              canChange={['super_admin','company_admin'].includes(me.role)} onChanged={()=>{void load();}}/>
            <VehicleEditPage key={target.id} vehicle={target} companyId={target.company_id}
            companyName={companies.find(c=>c.id===target.company_id)?.name||`#${target.company_id}`}
            drivers={drivers} vehicles={vehicles} lang={lang}
            canEdit={me.role==='super_admin'||me.role==='company_admin'}
            canCorrectOdometer={me.role==='super_admin'}
            onClose={()=>setEditingVehicleId(null)} onSave={saveVehicleEdit} photo={token?{api:API,token}:undefined}/></>
           :<section className="panel"><p>{lang==='en'?'Vehicle not found.':'تعذر العثور على المركبة.'}</p><button type="button" className="refresh" onClick={()=>setEditingVehicleId(null)}>{lang==='en'?'Back to vehicles':'العودة للمركبات'}</button></section>;
        })()
        : <section className="panel"><div className="panel-heading"><div><h3>{lang==='en'?'Vehicle Management':'إدارة السيارات'}</h3></div></div>
          {(me.role==='super_admin'||me.role==='company_admin')&&<button type="button" className="primary" style={{marginBottom:20}} onClick={beginVehicleCreate}><Plus size={16}/> {lang==='en'?'Add a new vehicle':'إضافة مركبة جديدة'}</button>}
          {(vehicleViewCompany||vehicleViewSearch.trim())&&<div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Plate / Open details':'اللوحة / فتح التفاصيل'}</th><th>{lang==='en'?'Vehicle':'المركبة'}</th><th>{lang==='en'?'Class':'الفئة'}</th><th>{lang==='en'?'Status':'الحالة'}</th><th>{lang==='en'?'Door number':'رقم الباب'}</th><th>{lang==='en'?'Odometer':'قراءة العداد'}</th><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Company':'الشركة'}</th>{(me.role==='super_admin'||me.role==='company_admin')&&<th>{lang==='en'?'Actions':'الإجراءات'}</th>}</tr></thead>
          <tbody>{visibleVehicleRows.map(v=><tr key={v.id} className="nq-ve-row-clickable" onClick={()=>beginVehicleEdit(v)}><td><button type="button" className="nq-ve-plate-link" onClick={e=>{e.stopPropagation();beginVehicleEdit(v);}}>{v.plate_number}</button></td><td>{v.make_model||'—'}{v.year?` (${v.year})`:''}</td><td><span className={'nq-vclass nq-vclass-'+(v.vehicle_class||'LV').toLowerCase()} title={vehicleClassName(v.vehicle_class,lang)}>{v.vehicle_class||'LV'}</span></td><td><span className="nq-vstatus" style={{['--c' as any]:STATUS_COLOUR[readStatus(v.status)]}}>{statusName(v.status,lang)}</span></td><td>{v.door_number||'—'}</td><td>{v.odometer_km==null?(lang==='en'?'Not recorded':'غير مسجل'):`${v.odometer_km.toLocaleString('en-US')} ${lang==='en'?'km':'كم'}`}</td><td>{drivers.find(d=>d.id===v.assigned_driver_id)?.full_name||(lang==='en'?'Unassigned':'غير معيّن')}</td><td>{companies.find(c=>c.id===v.company_id)?.name||`#${v.company_id}`}</td>{(me.role==='super_admin'||me.role==='company_admin')&&<td><RowMenu lang={lang} label={lang==='en'?`Actions for ${v.plate_number}`:`إجراءات ${v.plate_number}`} items={[
              {id:'edit',icon:<Pencil size={15}/>,label:lang==='en'?'Edit all fields':'تعديل جميع الحقول',onSelect:()=>beginVehicleEdit(v)},
              ...(me.role==='super_admin'?[{id:'delete',danger:true,icon:<Trash2 size={15}/>,label:lang==='en'?'Delete':'حذف',onSelect:()=>{void adminDelete('vehicles',v.id);}}]:[]),
            ]}/></td>}</tr>)}</tbody>
          </table>{!visibleVehicleRows.length&&<div className="nq-selection-empty">{!vehicleViewCompany&&!vehicleViewSearch.trim()?(lang==='en'?'Choose a company or search by plate to display vehicles.':'اختر الشركة أو ابحث برقم اللوحة لعرض المركبات.'):(lang==='en'?'No matching vehicles.':'لا توجد مركبات مطابقة.')}</div>}</div>}
          {!(vehicleViewCompany||vehicleViewSearch.trim())&&<div className="nq-selection-empty">{lang==='en'?'Choose a company or search a plate number to view vehicles.':'اختر شركة أو ابحث عن لوحة لعرض المركبات.'}</div>}
          <details className="nq-ve-add-form"><summary>{lang==='en'?'GPS hardware devices':'أجهزة تتبع GPS'}</summary><HardwareDevices key={activeCompanyId} vehicles={visibleVehicles} token={token} lang={lang}/></details>
        </section>)}
      {(tab==='drivers'||tab==='passengers') && (creatingDriver ? <DriverEditPage key="new-driver" initialKind={tab==='passengers'?'passenger':'driver'} driver={null} details={null} lang={lang} companyId={Number(me.role==='super_admin'?activeCompanyId:me.company_id)} companyName={companies.find(c=>c.id===Number(me.role==='super_admin'?activeCompanyId:me.company_id))?.name||`#${me.role==='super_admin'?activeCompanyId:me.company_id}`} needsSite={siteRequired(activeAccount)} vehicles={vehicles} onClose={()=>setCreatingDriver(false)} onSave={async()=>{}} onCreate={createDriverFromEditor} photo={token?{api:API,token}:undefined}/> : editingDriver!==null ? (()=>{const d=drivers.find(item=>item.id===editingDriver);const details=driverDetails[String(editingDriver)];return driverEditorLoading?<section className="panel"><p>{lang==='en'?'Loading driver details…':'جارٍ تحميل بيانات السائق…'}</p></section>:d&&details?<DriverEditPage key={d.id} driver={d} details={details} lang={lang} companyId={d.company_id} needsSite={siteRequired(companies.find(c=>c.id===d.company_id))} companyName={companies.find(c=>c.id===d.company_id)?.name||`#${d.company_id}`} vehicles={vehicles} lastLogin={driverLogins[String(d.id)]} onClose={()=>setEditingDriver(null)} onSave={saveDriverEdit} photo={token?{api:API,token}:undefined} canManageAccess={me.role==='super_admin'||me.role==='company_admin'} deviceSession={driverSession} onReleaseDevice={releaseDriverDevice} onResetPassword={resetDriverPassword} onUnlockSignIn={unlockDriverSignIn} cityOnly={me.role!=='super_admin'}/>:<section className="panel"><p>{lang==='en'?'Driver details unavailable.':'بيانات السائق غير متاحة.'}</p><button type="button" className="refresh" onClick={()=>setEditingDriver(null)}>{lang==='en'?'Back to drivers':'العودة للسائقين'}</button></section>;})() : <section className="panel"><div className="panel-heading"><div><h3>{tab==='passengers'?(lang==='en'?'Passenger Management':'إدارة الركاب'):(lang==='en'?'Driver Management':'إدارة السائقين')}</h3></div></div>{(me.role==='super_admin'||me.role==='company_admin'||me.role==='fleet_manager')&&<button type="button" className="primary" style={{marginBottom:20}} onClick={beginDriverCreate}><Plus size={16}/> {tab==='passengers'?(lang==='en'?'Add a passenger':'إضافة راكب'):(lang==='en'?'Add a driver':'إضافة سائق')}</button>}<h3>{tab==='passengers'?(lang==='en'?'Registered passengers':'الركاب المسجلون'):(lang==='en'?'Registered drivers':'السائقون المسجلون')}</h3>{companyPlace&&<p className="nq-country-note">{lang==='en'?`Country: ${companyPlace.country_en} (set by Nuqati). Open a driver to change his city.`:`الدولة: ${companyPlace.country_ar} (تضبطها نقاطي). افتح السائق لتغيير مدينته.`}</p>}<button type="button" className="refresh" onClick={loadDriverExtras}>{lang==='en'?'Refresh app login acknowledgments':'تحديث سجلات دخول التطبيق'}</button>{(driverViewCompany||driverViewSearch.trim())?<div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Name':'الاسم'}</th><th>{lang==='en'?'Phone':'الهاتف'}</th><th>{lang==='en'?'Company':'الشركة'}</th><th>{lang==='en'?'City':'المدينة'}</th><th>{lang==='en'?'Status':'الحالة'}</th><th>{lang==='en'?'Vehicle':'السيارة'}</th><th>{lang==='en'?'App login acknowledgment (UTC)':'تأكيد دخول التطبيق (بالتوقيت العالمي)'}</th>{canSwitchKind&&<th>{lang==='en'?'Actions':'الإجراءات'}</th>}</tr></thead><tbody>{visibleDriverRows.map(d=><tr key={d.id} className={canSetCity?'nq-ve-row-clickable':''} onClick={()=>{if(canSetCity)void beginDriverEdit(d);}}><td>{canSetCity?<button type="button" className="nq-ve-plate-link" onClick={e=>{e.stopPropagation();void beginDriverEdit(d);}}>{d.full_name}</button>:d.full_name}{d.kind==='passenger'&&<span className="nq-kind-tag">{lang==='en'?'Passenger':'راكب'}</span>}</td><td>{d.phone}</td><td>{companies.find(c=>c.id===d.company_id)?.name}</td><td>{companyPlace?.cities.find(c=>c.code===d.city)?.[lang==='en'?'en':'ar']||'—'}</td><td>{lang==='en'?d.status:({active:'نشط',inactive:'غير نشط',archived:'مؤرشف'} as Record<string,string>)[d.status]||d.status}</td><td>{d.kind==='passenger'?'—':vehicles.find(v=>v.assigned_driver_id===d.id)?.plate_number||(lang==='en'?'Not assigned':'غير معيّن')}</td><td>{driverLogins[String(d.id)]?new Date(driverLogins[String(d.id)]).toLocaleString(lang==='ar'?'ar-SA':'en-GB'):(lang==='en'?'Never acknowledged':'لم يتم تأكيد الدخول')}</td>{canSwitchKind&&<td onClick={e=>e.stopPropagation()}><RowMenu lang={lang} label={lang==='en'?`Actions for ${d.full_name}`:`إجراءات ${d.full_name}`} items={[
              ...(me.role==='super_admin'?[{id:'edit',icon:<Pencil size={15}/>,label:lang==='en'?'Edit all fields':'تعديل جميع الحقول',onSelect:()=>{void beginDriverEdit(d);}}]:canSetCity?[{id:'edit',icon:<Pencil size={15}/>,label:lang==='en'?'Open (change the city)':'فتح (تغيير المدينة)',onSelect:()=>{void beginDriverEdit(d);}}]:[]),
              {id:'kind',icon:<Users size={15}/>,label:d.kind==='passenger'?(lang==='en'?'Make driver':'تحويل إلى سائق'):(lang==='en'?'Make passenger':'تحويل إلى راكب'),onSelect:()=>{void switchDriverKind(d);}},
              ...(me.role==='super_admin'?[{id:'delete',danger:true,icon:<Trash2 size={15}/>,label:lang==='en'?'Delete':'حذف',onSelect:()=>{void adminDelete('drivers',d.id);}}]:[]),
            ]}/></td>}</tr>)}</tbody></table>{!visibleDriverRows.length&&<div className="nq-selection-empty">{lang==='en'?'No matching drivers.':'لا يوجد سائقون مطابقون.'}</div>}</div>:<div className="nq-selection-empty">{lang==='en'?'Choose a company or search for a driver to display records.':'اختر الشركة أو ابحث عن سائق لعرض السجلات.'}</div>}</section>)}
      {/* December 2026: errors the two apps report, for support only */}
      {tab==='mobile-diagnostics'&&me.role==='super_admin'&&<AppErrors lang={lang} load={request}/>}
      {tab==='mobile-diagnostics' && <MobileDiagnostics token={token} lang={lang}/>}
      {tab==='maintenance' && <>
        <OrganizedPageHeader lang={lang}
         titleEn="Maintenance Alerts" titleAr="تنبيهات الصيانة"
         active={maintenanceGroup} onChange={value=>setMaintenanceSection(value==='odometers'?'odometer-current':value==='records'?(canService?'service-records':'history'):value as typeof maintenanceSection)}
         sections={[{id:'reminders',en:'Reminders',ar:'التذكيرات'},
          {id:'odometers',en:'Odometers',ar:'العدادات'},
          {id:'records',en:'Service history',ar:'سجل الصيانة'},
          {id:'oil',en:'Oil-life estimator',ar:'تقدير عمر الزيت'}]}/>
        {/* December 2026: eight tabs became four. Reminders is the new list (ServiceReminders.tsx); the pages inside Odometers and
            Service history are the ones that were tabs before, chosen by this second row. */}
        {maintenanceGroup==='odometers'&&<div className="nq-mt-sub" role="group" aria-label={lang==='en'?'Odometer pages':'صفحات العداد'}>
          {([['odometer-current','Current odometers','العدادات الحالية'],['odometer-history','Odometer history','سجل قراءات العداد'],...(canManage?[['odometer-record','Record a reading','تسجيل قراءة']]:[])] as string[][]).map(([id,en,ar])=>
            <button key={id} type="button" className={maintenanceSection===id?'is-active':''} aria-pressed={maintenanceSection===id} onClick={()=>setMaintenanceSection(id as typeof maintenanceSection)}>{lang==='en'?en:ar}</button>)}</div>}
        {maintenanceGroup==='records'&&<div className="nq-mt-sub" role="group" aria-label={lang==='en'?'Service history pages':'صفحات سجل الصيانة'}>
          {([...(canService?[['service-records','Invoices and warranty','الفواتير والضمان']]:[]),['history','Driver service history','سجل إفادات السائق']] as string[][]).map(([id,en,ar])=>
            <button key={id} type="button" className={maintenanceSection===id?'is-active':''} aria-pressed={maintenanceSection===id} onClick={()=>setMaintenanceSection(id as typeof maintenanceSection)}>{lang==='en'?en:ar}</button>)}</div>}
        {maintenanceSection==='reminders'&&<ServiceReminders key={activeCompanyId} lang={lang} companyId={me.role==='super_admin'?activeCompanyId:''} vehicles={vehicles} load={request}/>}
        {odometerSection==='record'&&<section className="panel nq-privacy-panel nq-organized-panel"><div className="panel-heading"><div><h3>{lang==='en'?'Record Odometer Reading':'تسجيل قراءة العداد'}<InfoTip lang={lang} text={lang==='en'?'GPS distance is an estimate and does not replace the vehicle odometer.':'قراءة GPS تقديرية وليست بديلًا عن عداد السيارة الفعلي.'}/></h3></div></div><form onSubmit={addReading} className="entry-form" style={{display:canManage?undefined:'none'}}><label>{lang==='en'?'Vehicle':'السيارة'}<select value={readingVehicle} onChange={e=>setReadingVehicle(e.target.value)} required><option value="">{lang==='en'?'Choose vehicle':'اختر السيارة'}</option>{vehicles.map(v=><option value={v.id} key={v.id}>{v.plate_number} — {v.make_model}</option>)}</select></label><label>{lang==='en'?'Reading (km)':'القراءة (كم)'}<input type="number" min="0" step="0.1" value={reading} onChange={e=>setReading(e.target.value)} required/></label><label>{lang==='en'?'Source':'المصدر'}<select value={source} onChange={e=>setSource(e.target.value)}><option value="MANUAL">{lang==='en'?'Manual entry':'إدخال يدوي'}</option><option value="GPS">{lang==='en'?'GPS estimate':'تقدير GPS'}</option></select></label><button className="primary"><Plus size={16}/> {lang==='en'?'Save reading':'حفظ القراءة'}</button></form></section>}
{odometerSection==='current'&&<section className="panel nq-privacy-panel nq-organized-panel"><div className="odometer-current-section">
  <h3>{lang==='ar'?'العداد الحالي لكل سيارة':'Current odometer for every vehicle'}</h3>
  <div className="entry-form">
    <label>{lang==='ar'?'السيارة':'Vehicle'}
      <select value={currentOdometerVehicle} onChange={e=>setCurrentOdometerVehicle(e.target.value)}>
        <option value="all">{lang==='ar'?'جميع السيارات':'All vehicles'}</option>
        {vehicles.filter(v=>listCompany==='all'||String(v.company_id)===listCompany).map(v=><option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}
      </select>
    </label>
    <label>{lang==='ar'?'العداد من (كم)':'Odometer from (km)'}
      <input type="number" min="0" step="0.1" value={currentOdometerMin} onChange={e=>setCurrentOdometerMin(e.target.value)} placeholder={lang==='ar'?'الحد الأدنى':'Minimum km'}/>
    </label>
    <label>{lang==='ar'?'العداد إلى (كم)':'Odometer to (km)'}
      <input type="number" min="0" step="0.1" value={currentOdometerMax} onChange={e=>setCurrentOdometerMax(e.target.value)} placeholder={lang==='ar'?'الحد الأعلى':'Maximum km'}/>
    </label>
    <button type="button" className="refresh" onClick={()=>{setCurrentOdometerVehicle('all');setCurrentOdometerMin('');setCurrentOdometerMax('');}}>{lang==='ar'?'مسح الفلاتر':'Clear filters'}</button>
  </div>
  <div className="table-wrap"><table><thead><tr>
    <th>{lang==='ar'?'السيارة':'Vehicle'}</th><th>{lang==='ar'?'الشركة':'Company'}</th><th>{lang==='ar'?'العداد الحالي (كم)':'Current odometer (km)'}</th>
  </tr></thead><tbody>
    {visibleVehicles.filter(v=>
      (currentOdometerVehicle==='all'||String(v.id)===currentOdometerVehicle)&&
      ((currentOdometerMin===''&&currentOdometerMax==='')||(
        v.odometer_km!=null&&
        (currentOdometerMin===''||v.odometer_km>=Number(currentOdometerMin))&&
        (currentOdometerMax===''||v.odometer_km<=Number(currentOdometerMax))
      ))
    ).map(v=><tr key={v.id}>
      <td>{v.plate_number} — {v.make_model}</td>
      <td>{companies.find(c=>c.id===v.company_id)?.name||'#'+v.company_id}</td>
      <td>{v.odometer_km==null?'—':v.odometer_km.toLocaleString('en-US')}</td>
    </tr>)}
  </tbody></table>
  {!visibleVehicles.some(v=>(currentOdometerVehicle==='all'||String(v.id)===currentOdometerVehicle)&&((currentOdometerMin===''&&currentOdometerMax==='')||(v.odometer_km!=null&&(currentOdometerMin===''||v.odometer_km>=Number(currentOdometerMin))&&(currentOdometerMax===''||v.odometer_km<=Number(currentOdometerMax)))))&&<div className="empty">{lang==='ar'?'لا توجد سيارات تطابق الفلاتر':'No vehicles match these filters.'}</div>}
  </div>
</div></section>}

{odometerSection==='history'&&<section className="panel nq-privacy-panel nq-organized-panel"><div className="odometer-history-section" style={{marginTop:22,display:'grid',gap:14}}>
  <h3>{lang==='ar'?'سجل قراءات العداد المحفوظة لجميع السيارات':'Odometer History — Saved Readings for All Vehicles'}</h3>
  <div className="entry-form">
    <label>{lang==='ar'?'السيارة':'Vehicle'}<select value={odometerHistoryVehicle} onChange={e=>{setOdometerHistoryVehicle(e.target.value);clearOdometerSearch();}}><option value="all">{lang==='ar'?'جميع السيارات':'All vehicles'}</option>{vehicles.filter(v=>listCompany==='all'||String(v.company_id)===listCompany).map(v=><option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}</select></label>
    <label>{lang==='ar'?'من تاريخ ووقت':'From date/time'}<input type="datetime-local" value={odometerHistoryFrom} onChange={e=>{setOdometerHistoryFrom(e.target.value);clearOdometerSearch();}}/></label>
    <label>{lang==='ar'?'إلى تاريخ ووقت':'To date/time'}<input type="datetime-local" value={odometerHistoryTo} onChange={e=>{setOdometerHistoryTo(e.target.value);clearOdometerSearch();}}/></label>
    <label>{lang==='ar'?'المصدر':'Source'}<select value={odometerHistorySource} onChange={e=>{setOdometerHistorySource(e.target.value);clearOdometerSearch();}}><option value="all">{lang==='ar'?'جميع المصادر':'All sources'}</option><option value="MANUAL">{lang==='ar'?'يدوي':'Manual'}</option><option value="GPS">{lang==='ar'?'تقدير GPS':'GPS estimate'}</option></select></label>
    <button type="button" className="primary" onClick={loadOdometerHistory} disabled={odometerHistoryLoading}><Search size={15}/>{odometerHistoryLoading?(lang==='ar'?'جاري البحث...':'Searching...'):(lang==='ar'?'بحث':'Search')}</button>
    <button type="button" className="refresh" onClick={()=>{setOdometerHistoryVehicle('all');setOdometerHistorySource('all');setOdometerHistoryFrom('');setOdometerHistoryTo('');clearOdometerSearch();}}>{lang==='ar'?'مسح':'Clear'}</button>
  </div>
{odometerHistorySearched&&<div className="table-wrap"><table><thead><tr><th>{lang==='ar'?'التاريخ':'Date'}</th><th>{lang==='ar'?'السيارة':'Vehicle'}</th><th>{lang==='ar'?'الشركة':'Company'}</th><th>{lang==='ar'?'القراءة (كم)':'Reading (km)'}</th><th>{lang==='ar'?'المصدر':'Source'}</th><th>{lang==='ar'?'ملاحظات':'Notes'}</th></tr></thead><tbody>{odometerRecords.filter(r=>(listCompany==='all'||String(r.company_id)===listCompany)&&(odometerHistoryVehicle==='all'||String(r.vehicle_id)===odometerHistoryVehicle)).map(r=>{const v=vehicles.find(v=>v.id===r.vehicle_id);return <tr key={r.id}><td>{new Date(r.created_at).toLocaleString(lang==='ar'?'ar-SA':'en-GB')}</td><td>{v?`${v.plate_number} — ${v.make_model}`:`#${r.vehicle_id}`}</td><td>{companies.find(c=>c.id===r.company_id)?.name||'#'+r.company_id}</td><td>{r.reading_km.toLocaleString('en-US')}</td><td>{lang==='en'?({MANUAL:'Manual',GPS:'GPS estimate'} as Record<string,string>)[r.source]||r.source:({MANUAL:'يدوي',GPS:'تقدير GPS'} as Record<string,string>)[r.source]||r.source}</td><td>{r.note==='تم الإدخال من لوحة نقاطي'?(lang==='en'?'Entered from Nuqati dashboard':r.note):r.note||'—'}</td></tr>;})}</tbody></table>{odometerRecords.filter(r=>(listCompany==='all'||String(r.company_id)===listCompany)&&(odometerHistoryVehicle==='all'||String(r.vehicle_id)===odometerHistoryVehicle)).length===0&&<div className="empty">{lang==='ar'?'لا توجد قراءات مطابقة':'No matching readings'}</div>}</div>}
  <p style={{opacity:.75,fontSize:12}}>{lang==='ar'?'يعرض البحث حتى 500 قراءة مطابقة.':'Search returns up to 500 matching readings.'}</p>
  {!odometerHistorySearched&&<div className="empty">{lang==='ar'?'اختر معايير البحث ثم اضغط بحث لعرض القراءات المحفوظة.':'Select search filters and press Search to display saved readings.'}</div>}
</div>
<div className="tip">{lang==='en'?'Readings are saved with source and date. Editing or deleting historical readings is not supported in this version.':'تُحفظ القراءات بسجل مستقل مع المصدر والتاريخ. لا تدعم النسخة الحالية تصحيح القراءات السابقة أو حذفها من الواجهة.'}</div>
</section>}
        {/* 'alerts' and 'schedule' below were the first list and form (by km, four services). Reminders replaced them and nothing
            opens them now; they are kept until the next clean-up of this page. */}
        {odometerSection===null&&maintenanceSection!=='reminders'&&<section className="panel nq-privacy-panel nq-organized-panel"><div className="panel-heading"><div><h3>{lang==='en'?({alerts:'Odometer-based maintenance alerts',schedule:'Set maintenance reminders',history:'Driver-reported maintenance',oil:'Oil-life estimation','service-records':'Invoices, warranty and service history'} as Record<string,string>)[maintenanceSection]:({alerts:'تنبيهات الصيانة حسب العداد',schedule:'ضبط تذكيرات الصيانة',history:'إفادات السائق عن الصيانة',oil:'تقدير عمر الزيت','service-records':'الفواتير والضمان وسجل الصيانة'} as Record<string,string>)[maintenanceSection]}</h3>{maintenanceSection==='schedule'&&<InfoTip lang={lang} caption={lang==='en'?'More details':'المزيد من التفاصيل'} text={lang==='en'?'Select a vehicle, enter the last service odometer and service interval. Reminders are estimates and require checking the actual odometer.':'لا حاجة لربط نظام ورشة أو تصوير اللوحة. اختر السيارة وسجل آخر صيانة والفاصل بالكيلومتر. التنبيهات تقديرية وتحتاج مراجعة العداد الفعلي.'}/>}</div></div><div className="maintenance-vehicle-filter"><label>{lang==='en'?'Select vehicle to view maintenance':'اختر السيارة لعرض الصيانة'}<select value={maintenanceVehicle} onChange={e=>setMaintenanceVehicle(e.target.value)}><option value="">{lang==='en'?'— Select a vehicle —':'— اختر سيارة —'}</option>{vehicles.map(v=><option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}</select></label>{maintenanceVehicle&&<div className="maintenance-vehicle-summary"><strong>{vehicles.find(v=>String(v.id)===maintenanceVehicle)?.plate_number}</strong><span>{lang==='en'?'Current odometer':'العداد الحالي'}: {schedules.find(m=>String(m.vehicle_id)===maintenanceVehicle&&m.current_odometer_km!=null)?.current_odometer_km?.toLocaleString('en-US')??(lang==='en'?'Unknown':'غير معروف')} {lang==='en'?'km':'كم'}</span><span>{lang==='en'?'Services':'الخدمات'}: {schedules.filter(m=>String(m.vehicle_id)===maintenanceVehicle).length}</span></div>}</div>{maintenanceSection==='history'&&maintenanceVehicle&&driverServiceHistory.length>0&&<div className="panel" style={{marginBottom:16}}><h3>{lang==='en'?'Driver-reported maintenance history':'سجل الصيانة حسب إفادة السائق'}<InfoTip lang={lang} text={lang==='en'?'Unknown means the driver could not confirm that service. It is not a verified service completion.':'غير معروف يعني أن السائق لم يتمكن من تأكيد الصيانة، وليس إثباتًا على إتمامها.'}/></h3><div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Driver':'السائق'}</th><th>{lang==='en'?'Service':'الصيانة'}</th><th>{lang==='en'?'Driver answer':'إفادة السائق'}</th><th>{lang==='en'?'Mileage':'العداد'}</th><th>{lang==='en'?'Interval':'الفاصل'}</th></tr></thead><tbody>{driverServiceHistory.map((r,i)=><tr key={`${r.driver_id}-${r.service_type}-${i}`}><td>{r.driver_name}</td><td>{({ENGINE_OIL:lang==='en'?'Engine oil':'زيت المحرك',SPARK_PLUGS:lang==='en'?'Spark plugs':'البواجي',TRANSMISSION_OIL:lang==='en'?'Gear oil':'زيت القير',TYRES:lang==='en'?'Tyres':'الإطارات'} as Record<string,string>)[r.service_type]||r.service_type}</td><td>{r.knowledge==='UNKNOWN'?(lang==='en'?'Does not know':'لا يعرف'):(r.reading_type==='NEXT'?(lang==='en'?'Next change':'التغيير القادم'):(lang==='en'?'Last change':'آخر تغيير'))}</td><td>{r.reading_km==null?'—':`${r.reading_km.toLocaleString('en-US')} km`}</td><td>{r.interval_km==null?'—':`${r.interval_km.toLocaleString('en-US')} km`}</td></tr>)}</tbody></table></div></div>}{maintenanceSection==='history'&&(!maintenanceVehicle||driverServiceHistory.length===0)&&<div className="nq-selection-empty">{lang==='en'?(maintenanceVehicle?'No driver-reported service history for this vehicle.':'Select a vehicle to review driver-reported maintenance history.'):(maintenanceVehicle?'لا يوجد سجل صيانة مُبلّغ من السائق لهذه المركبة.':'اختر مركبة لعرض سجل الصيانة حسب إفادة السائق.')}</div>}
        {maintenanceSection==='schedule'&&!maintenanceVehicle&&<div className="nq-selection-empty">{lang==='en'?'Select a vehicle above to configure its service intervals.':'اختر مركبة من الأعلى لضبط فترات الصيانة.'}</div>}{maintenanceSection==='schedule'&&<form onSubmit={saveSchedule} className="entry-form" style={{display:canManage&&!!maintenanceVehicle?undefined:'none'}}><label>{lang==='en'?'Service':'الخدمة'}<select value={serviceType} onChange={e=>{setServiceType(e.target.value);setInterval(e.target.value==='ENGINE_OIL'?'5000':e.target.value==='SPARK_PLUGS'||e.target.value==='TYRES'?'60000':'80000')}}><option value="ENGINE_OIL">{lang==='en'?'Engine oil':'زيت المحرك'}</option><option value="SPARK_PLUGS">{lang==='en'?'Spark plugs':'البواجي'}</option><option value="TRANSMISSION_OIL">{lang==='en'?'Transmission oil':'زيت القير'}</option><option value="TYRES">{lang==='en'?'Tyre replacement (60,000 km / 1 year)':'تغيير الإطارات (٦٠٬٠٠٠ كم / سنة)'}</option></select></label><label>{lang==='en'?'Interval (km)':'الفاصل (كم)'}<input type="number" min="1" value={interval} onChange={e=>setInterval(e.target.value)} required/></label><label>{lang==='en'?'Last service odometer (km)':'عداد آخر صيانة (كم)'}<input type="number" min="0" value={lastService} onChange={e=>setLastService(e.target.value)} required/></label><label>{lang==='en'?'Notify before due (km)':'التنبيه قبل الموعد (كم)'}<input type="number" min="0" value={warningBefore} onChange={e=>setWarningBefore(e.target.value)} required/></label><button className="primary"><Plus size={16}/> {lang==='en'?'Save / Update Reminder':'حفظ / تحديث التذكير'}</button></form>}{maintenanceSection==='alerts'&&<>
      <section className="nuqati-filter-bar" aria-label="Fleet list filters">
        <label>{lang==='en'?'Search':'بحث'}<input value={maintenanceSearch} onChange={e=>setMaintenanceSearch(e.target.value)} placeholder={lang==='en'?'Plate, service or status':'اللوحة أو نوع الصيانة أو الحالة'}/></label>
          <label>{lang==='en'?'Status':'الحالة'}<select value={maintenanceStatus} onChange={e=>setMaintenanceStatus(e.target.value)}>
            <option value="all">{lang==='en'?'All statuses':'كل الحالات'}</option>
            {(['OK','DUE_SOON','OVERDUE','UNKNOWN'] as const).map(status=><option value={status} key={status}>{lang==='en'?({OK:'OK',DUE_SOON:'Due soon',OVERDUE:'Overdue',UNKNOWN:'Unknown'} as Record<string,string>)[status]:({OK:'سليم',DUE_SOON:'قريب الاستحقاق',OVERDUE:'متأخر',UNKNOWN:'غير معروف'} as Record<string,string>)[status]}</option>)}
          </select></label>
        <button type="button" className="refresh" onClick={()=>{setMaintenanceSearch('');setMaintenanceStatus('all');}}>{lang==='en'?'Clear':'مسح'}</button>
      </section>
<div className="table-wrap"><table><thead><tr><th>{lang==='en'?'Vehicle':'السيارة'}</th><th>{lang==='en'?'Service':'الخدمة'}</th><th>{lang==='en'?'Next due':'الموعد القادم'}</th><th>{lang==='en'?'Remaining':'المتبقي'}</th><th>{lang==='en'?'Status':'الحالة'}</th>{me.role==='super_admin'&&<th>{lang==='en'?'Actions':'الإجراءات'}</th>}</tr></thead><tbody>{visibleMaintenanceSchedules.map(m=><tr key={m.id}><td>{vehicles.find(v=>v.id===m.vehicle_id)?.plate_number||m.vehicle_id}</td><td>{(lang==='en'?({ENGINE_OIL:'Engine oil',SPARK_PLUGS:'Spark plugs',TRANSMISSION_OIL:'Transmission oil',TYRES:'Tyres'} as Record<string,string>):({ENGINE_OIL:'زيت المحرك',SPARK_PLUGS:'البواجي',TRANSMISSION_OIL:'زيت القير',TYRES:'الإطارات'} as Record<string,string>))[m.service_type]||m.service_type}</td><td>{m.next_due_km.toLocaleString('en-US')} كم</td><td>{m.remaining_km==null?'غير معروف':`${Math.round(m.remaining_km).toLocaleString('en-US')} ${lang==='en'?'km':'كم'}`}</td><td><span className="status">{(lang==='en'?({OK:'OK',DUE_SOON:'Due soon',OVERDUE:'Overdue',UNKNOWN:'Enter odometer'} as Record<string,string>):({OK:'سليم',DUE_SOON:'قريب',OVERDUE:'مستحق',UNKNOWN:'أدخل العداد'} as Record<string,string>))[m.status]||m.status}</span></td>{me.role==='super_admin'&&<td><RowMenu lang={lang} label={lang==='en'?'Actions for this reminder':'إجراءات هذا التذكير'} items={[
              {id:'delete',danger:true,icon:<Trash2 size={15}/>,label:lang==='en'?'Delete':'حذف',onSelect:()=>{void adminDelete('maintenance-schedules',m.id);}},
            ]}/></td>}</tr>)}</tbody></table>{maintenanceVehicle && visibleMaintenanceSchedules.length===0&&<div className="empty">{lang==='en'?'No maintenance services match the selected vehicle and filters.':'لا توجد خدمات صيانة مطابقة للمركبة والفلاتر المختارة.'}</div>}{!maintenanceVehicle&&<div className="empty">{lang==='en'?'Select a vehicle above to see its maintenance services.':'اختر سيارة من الأعلى لعرض خدمات صيانتها.'}</div>}</div><InfoTip lang={lang} caption={lang==='en'?'About this data':'حول هذه البيانات'} text={lang==='en'?'These are in-dashboard alerts, not automatic phone notifications. Adjust service intervals to manufacturer recommendations.':'هذه تنبيهات داخل لوحة الاختبار، وليست إشعارات هاتفية آلية بعد. فترات الخدمة قابلة للتعديل حسب توصيات الشركة المصنعة.'}/></>}</section>}{maintenanceSection==='oil'&&<SmartOilEstimator vehicleId={maintenanceVehicle} lang={lang} request={request}/>}{maintenanceSection==='service-records'&&canService&&<ServiceRecords key={`${activeCompanyId}-${maintenanceVehicle}`} request={request} lang={lang} token={token} api={API} vehicles={vehicles} drivers={drivers} vehicleId={maintenanceVehicle} companyId={activeCompanyId}/>}</>}</>}
      <footer>{lang==='en'?'Nuqati by Al-Riadah Workshop':'نقاطي من ورشة حلول الريادة'} © {new Date().getFullYear()} — {lang==='en'?'Al-Riadah Automotive Maintenance':'حلول الريادة لصيانة السيارات'} </footer>
    </main>
  </div>;
}
