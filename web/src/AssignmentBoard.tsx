// The Assignment board (December 2026): every vehicle on its own line with the driver who holds it, and a side panel of drivers.
// A manager drags a driver onto a line (or taps the driver, then the line) and the link is made at once, everywhere in the system.
// The Vehicles page and the Vehicle Handover page keep working as before and write the same link.
// What a drop means: assignmentBoardUi.ts. The server: backend/app/features/assignment_board.py.
import { useEffect, useRef, useState } from 'react';
import { blockedText, counts, doneText, dropPlan, initials, lines, linksBody, panelDrivers, readBoard, readChanges, reasonProblem, removePlan, undoLinks, vehicleText,
  type Board, type BoardDriver, type Lang, type Link, type Plan, type Show } from './assignmentBoardUi';
import { STATUS_COLOUR, asksToActivateParked, readStatus, statusName } from './vehicleStatusUi';
import './vehicle-status.css';
import './assignment-board.css';

type Request = (path: string, options?: RequestInit) => Promise<any>;
type Ask = { title: string; text: string; needsReason: boolean; choices: { label: string; links: Link[]; primary?: boolean }[] };

export default function AssignmentBoard({ companyId, lang, canChange, request, onChanged }: { companyId: string; lang: Lang; canChange: boolean; request: Request; onChanged?: () => void }) {
  const en = lang === 'en';
  const call = useRef(request); call.current = request;
  const [board, setBoard] = useState<Board | null>(null);
  const [search, setSearch] = useState('');
  const [show, setShow] = useState<Show>('all');
  const [tab, setTab] = useState<'free' | 'all'>('free');
  const [driverSearch, setDriverSearch] = useState('');
  const [picked, setPicked] = useState<number | null>(null);     // the driver chosen by a tap (or the keyboard), waiting for a line
  const [dragging, setDragging] = useState<number | null>(null); // the driver being dragged; it only colours the lines, so nothing moves under the pointer
  const [over, setOver] = useState<number | 'panel' | null>(null);
  const [ask, setAsk] = useState<Ask | null>(null);
  const [reason, setReason] = useState('');
  const [reasonError, setReasonError] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; undo: Link[] | null } | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    call.current('/api/v1/fleet/assignment-board' + (companyId ? `?company_id=${companyId}` : ''))
      .then(result => { if (alive) setBoard(readBoard(result)); })
      .catch(reason => { if (alive) setError(String(reason)); });
    return () => { alive = false; };
  }, [companyId, reload]);

  async function send(links: Link[], confirmed: boolean, why: string, isUndo = false, activateParked = false) {
    if (!board) return;
    setBusy(true); setError(''); setNote(null);
    try {
      let result;
      try { result = await call.current('/api/v1/fleet/assignment-board/links', { method: 'PUT', body: JSON.stringify(linksBody(companyId, links, confirmed, why, activateParked)) }); }
      catch (reason) {
        // only an Active vehicle has a driver; a Parked one asks first (December 2026)
        if (activateParked || !asksToActivateParked(String(reason)) || !window.confirm(en ? 'This vehicle is Parked. Make it Active and give it the driver?' : 'هذه المركبة متوقفة. تحويلها إلى نشطة وإعطاؤها السائق؟')) throw reason;
        result = await call.current('/api/v1/fleet/assignment-board/links', { method: 'PUT', body: JSON.stringify(linksBody(companyId, links, confirmed, why, true)) });
      }
      const changes = readChanges(result);
      setNote({ text: isUndo ? (en ? 'Put back.' : 'أُعيد كما كان.') : doneText(board, changes, lang), undo: isUndo || !changes.length ? null : undoLinks(changes) });
      setAsk(null); setReason(''); setPicked(null);
      setReload(n => n + 1);
      onChanged?.();
    } catch (reason) { setError(String(reason)); setAsk(null); setReload(n => n + 1); } finally { setBusy(false); }
  }

  function act(plan: Plan, subject: string) {
    setError(''); setReasonError('');
    if (plan.kind === 'nothing') { setPicked(null); return; }
    if (plan.kind === 'blocked') { setError(blockedText(plan, lang)); setPicked(null); return; }
    if (plan.kind === 'link') {
      if (!plan.needsReason) { void send(plan.links, false, ''); return; }
      setAsk({ title: en ? 'This vehicle was received in the app' : 'هذه المركبة استُلمت من التطبيق', needsReason: true,
        text: en ? `${subject} has a condition report from the driver's handover. Changing it here closes that handover. Write why.` : `${subject} لها تقرير حالة من استلام السائق. التغيير هنا يُغلق ذلك الاستلام. اكتب السبب.`,
        choices: [{ label: en ? 'Change' : 'تغيير', links: plan.links, primary: true }] });
      return;
    }
    const choices: Ask['choices'] = [];
    if (plan.swap) choices.push({ label: en ? 'Swap vehicles' : 'تبديل المركبتين', links: plan.swap, primary: true });
    choices.push({ label: en ? `Replace ${plan.current.full_name}` : `استبدال ${plan.current.full_name}`, links: plan.replace, primary: !plan.swap });
    setAsk({ title: en ? `${subject} has a driver` : `${subject} لها سائق`, needsReason: plan.needsReason,
      text: (en ? `${plan.current.full_name} holds this vehicle. Replacing leaves him without a vehicle.` : `${plan.current.full_name} يحمل هذه المركبة. الاستبدال يتركه بلا مركبة.`)
        + (plan.swap ? (en ? ' Swapping gives him the other vehicle.' : ' التبديل يعطيه المركبة الأخرى.') : '')
        + (plan.needsReason ? (en ? ' A handover made in the app will be closed: write why.' : ' سيُغلق استلام تم من التطبيق: اكتب السبب.') : ''),
      choices });
  }

  function choose(links: Link[]) {
    if (!board || !ask) return;
    if (ask.needsReason) { const why = reasonProblem(reason, board.min_reason, lang); if (why) { setReasonError(why); return; } }
    void send(links, true, ask.needsReason ? reason : '');
  }
  function dropOn(vehicleId: number, driverId: number | null) {
    setOver(null); setDragging(null);
    const v = board?.vehicles.find(x => x.id === vehicleId);
    if (!board || !canChange || driverId === null || !v) return;
    act(dropPlan(board, driverId, vehicleId), v.plate_number);
  }
  function takeOff(vehicleId: number) {
    const v = board?.vehicles.find(x => x.id === vehicleId);
    if (!board || !canChange || !v) return;
    act(removePlan(board, vehicleId), v.plate_number);
  }
  function dragged(event: React.DragEvent): number | null { const n = Number(event.dataTransfer.getData('text/plain')); return Number.isInteger(n) && n > 0 ? n : dragging; }

  if (error && !board) return <p role="alert" className="nq-ab-error">{error}</p>;
  if (!board) return <p className="nq-ab-loading">{en ? 'Loading…' : 'جارٍ التحميل…'}</p>;
  const total = counts(board);
  const rows = lines(board, search, show);
  const people = panelDrivers(board, tab, driverSearch);
  const inHand = board.drivers.find(d => d.id === picked) || null;

  function card(d: BoardDriver, where: 'panel' | 'line') {
    const lock = d.on_trip ? (en ? 'On a trip' : 'في رحلة') : d.handover && d.handover !== 'active' ? (en ? 'Handover in review' : 'استلام قيد المراجعة') : !d.active ? (en ? 'Not active' : 'غير نشط') : '';
    const plate = where === 'panel' && d.vehicle_id !== null ? board!.vehicles.find(v => v.id === d.vehicle_id)?.plate_number : '';
    return <button type="button" key={d.id} className={`nq-ab-driver${picked === d.id ? ' is-picked' : ''}${lock ? ' is-locked' : ''}`} draggable={canChange && !lock} aria-pressed={picked === d.id}
      disabled={!canChange} title={lock || (en ? 'Drag to a vehicle, or tap and then tap a vehicle' : 'اسحب إلى مركبة، أو اضغط ثم اضغط على مركبة')}
      onDragStart={e => { e.dataTransfer.setData('text/plain', String(d.id)); e.dataTransfer.effectAllowed = 'move'; window.setTimeout(() => setDragging(d.id), 0); }}
      onDragEnd={() => { setOver(null); setDragging(null); }}
      onClick={e => { e.stopPropagation(); setError(''); setPicked(picked === d.id ? null : d.id); }}>
      <span className="nq-ab-avatar" aria-hidden="true">{initials(d.full_name)}</span>
      <span className="nq-ab-driver-text"><strong>{d.full_name}</strong>{(lock || plate) && <small>{lock || plate}</small>}</span>
    </button>;
  }

  return <div className="nq-ab" dir={en ? 'ltr' : 'rtl'}>
    <div className="nq-ab-main">
      <div className="nq-ab-bar">
        <input type="search" className="nq-ab-search" value={search} onChange={e => setSearch(e.target.value)} placeholder={en ? 'Plate, vehicle or driver' : 'اللوحة أو المركبة أو السائق'} aria-label={en ? 'Search the lines' : 'بحث في الخطوط'}/>
        <div className="nq-ab-views" role="group" aria-label={en ? 'Which vehicles' : 'أي المركبات'}>
          {([['all', en ? `All ${total.vehicles}` : `الكل ${total.vehicles}`], ['free', en ? `No driver ${total.free}` : `بلا سائق ${total.free}`], ['taken', en ? `With driver ${total.taken}` : `مع سائق ${total.taken}`]] as [Show, string][])
            .map(([id, text]) => <button type="button" key={id} className={show === id ? 'is-active' : ''} aria-pressed={show === id} onClick={() => setShow(id)}>{text}</button>)}
        </div>
      </div>
      {inHand && <p className="nq-ab-hand" role="status">{en ? `${inHand.full_name} is selected. Tap a vehicle's line to place him.` : `تم اختيار ${inHand.full_name}. اضغط على خط مركبة لوضعه.`} <button type="button" onClick={() => setPicked(null)}>{en ? 'Cancel' : 'إلغاء'}</button></p>}
      {error && <p role="alert" className="nq-ab-error">{error}</p>}
      {note && <p role="status" className="nq-ab-note">{note.text} {note.undo && <button type="button" disabled={busy} onClick={() => void send(note.undo as Link[], true, '', true)}>{en ? 'Undo' : 'تراجع'}</button>}</p>}
      {rows.length === 0 ? <p className="nq-ab-loading">{board.vehicles.length ? (en ? 'No vehicle matches.' : 'لا مركبة مطابقة.') : (en ? 'Add vehicles on the Vehicles page first.' : 'أضف المركبات من صفحة المركبات أولاً.')}</p> :
        <ul className="nq-ab-lines" aria-label={en ? 'Vehicles and their drivers' : 'المركبات وسائقوها'}>{rows.map(({ vehicle, driver }) =>
          <li key={vehicle.id} className={`nq-ab-line${driver ? ' is-linked' : ''}${over === vehicle.id ? ' is-over' : ''}${(picked ?? dragging) !== null && (picked ?? dragging) !== vehicle.driver_id ? ' is-target' : ''}`}
            onDragOver={e => { if (canChange) { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; if (over !== vehicle.id) setOver(vehicle.id); } }}
            onDragLeave={() => setOver(current => (current === vehicle.id ? null : current))}
            onDrop={e => { e.preventDefault(); dropOn(vehicle.id, dragged(e)); }}
            onClick={() => { if (picked !== null) dropOn(vehicle.id, picked); }}>
            <div className="nq-ab-vehicle">
              <span className="nq-ab-plate">{vehicle.plate_number}</span>
              <span className="nq-ab-vehicle-text">{vehicleText(vehicle) || '—'}{vehicle.vehicle_class && <em>{vehicle.vehicle_class}</em>}
                {readStatus(vehicle.status) !== 'active' && <span className="nq-vstatus" style={{ ['--c' as any]: STATUS_COLOUR[readStatus(vehicle.status)] }}>{statusName(vehicle.status, lang)}</span>}</span>
            </div>
            <span className="nq-ab-rail" aria-hidden="true"/>
            <div className="nq-ab-slot">
              {driver ? <>{card(driver, 'line')}
                {vehicle.handover === 'active' && <span className="nq-ab-tag" title={en ? 'Received in the app with a condition report' : 'استُلمت من التطبيق مع تقرير حالة'}>{en ? 'Handover' : 'استلام'}</span>}
                {canChange && <button type="button" className="nq-ab-off" disabled={busy} aria-label={en ? `Take ${driver.full_name} off ${vehicle.plate_number}` : `إزالة ${driver.full_name} من ${vehicle.plate_number}`}
                  onClick={e => { e.stopPropagation(); takeOff(vehicle.id); }}>×</button>}</>
                : <span className="nq-ab-empty">{canChange ? (en ? 'Drop a driver here' : 'ضع سائقاً هنا') : (en ? 'No driver' : 'بلا سائق')}</span>}
            </div>
          </li>)}</ul>}
    </div>
    <aside className={`nq-ab-panel${over === 'panel' ? ' is-over' : ''}`} aria-label={en ? 'Drivers' : 'السائقون'}
      onDragOver={e => { if (canChange && dragging !== null && board.drivers.find(d => d.id === dragging)?.vehicle_id != null) { e.preventDefault(); if (over !== 'panel') setOver('panel'); } }}
      onDragLeave={() => setOver(current => (current === 'panel' ? null : current))}
      onDrop={e => { e.preventDefault(); setOver(null); const d = board.drivers.find(x => x.id === dragged(e)); if (d && d.vehicle_id !== null) takeOff(d.vehicle_id); }}>
      <div className="nq-ab-tabs" role="group" aria-label={en ? 'Which drivers' : 'أي السائقين'}>
        <button type="button" className={tab === 'free' ? 'is-active' : ''} aria-pressed={tab === 'free'} onClick={() => setTab('free')}>{en ? `No vehicle ${total.freeDrivers}` : `بلا مركبة ${total.freeDrivers}`}</button>
        <button type="button" className={tab === 'all' ? 'is-active' : ''} aria-pressed={tab === 'all'} onClick={() => setTab('all')}>{en ? `All ${board.drivers.length}` : `الكل ${board.drivers.length}`}</button>
      </div>
      <input type="search" className="nq-ab-search" value={driverSearch} onChange={e => setDriverSearch(e.target.value)} placeholder={en ? 'Driver name' : 'اسم السائق'} aria-label={en ? 'Search drivers' : 'بحث في السائقين'}/>
      <div className="nq-ab-people">{people.length ? people.map(d => card(d, 'panel')) : <p className="nq-ab-loading">{tab === 'free' ? (en ? 'Every driver has a vehicle.' : 'كل سائق لديه مركبة.') : (en ? 'No driver matches.' : 'لا سائق مطابق.')}</p>}</div>
      {canChange && <p className="nq-ab-tip">{en ? 'Drag a driver onto a vehicle. Drag him back here to take him off.' : 'اسحب سائقاً إلى مركبة. اسحبه إلى هنا لإزالته.'}</p>}
    </aside>
    {ask && <div className="nq-ab-veil" onClick={() => { if (!busy) setAsk(null); }}>
      <div className="nq-ab-ask" role="dialog" aria-modal="true" aria-label={ask.title} onClick={e => e.stopPropagation()}>
        <h3>{ask.title}</h3><p>{ask.text}</p>
        {ask.needsReason && <><textarea rows={3} value={reason} autoFocus onChange={e => { setReason(e.target.value); setReasonError(''); }} aria-label={en ? 'Reason' : 'السبب'} placeholder={en ? 'Driver moved to another site' : 'انتقل السائق إلى موقع آخر'}/>
          {reasonError && <p role="alert" className="nq-ab-error">{reasonError}</p>}</>}
        <div className="nq-ab-ask-buttons">
          <button type="button" disabled={busy} onClick={() => setAsk(null)}>{en ? 'Cancel' : 'إلغاء'}</button>
          {ask.choices.map(choice => <button type="button" key={choice.label} className={choice.primary ? 'is-primary' : ''} disabled={busy} onClick={() => choose(choice.links)}>{choice.label}</button>)}
        </div>
      </div>
    </div>}
  </div>;
}
