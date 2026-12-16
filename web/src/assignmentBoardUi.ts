// The Assignment board: every vehicle on its own line with the driver who holds it; a manager drops a driver on a line.
// What a drop means is decided here, with no imports, so web/tests/assignmentBoard.test.ts runs it with plain Node.
// The server decides what is allowed (backend/app/features/assignment_board.py); this keeps the screen in step with it.
export type Lang = 'en' | 'ar';
export type Handover = 'active' | 'pending_receipt' | 'pending_return' | null;
export type BoardVehicle = { id: number; plate_number: string; make_model: string; year: number | null; vehicle_class: string; driver_id: number | null; handover: Handover; status: string };
export type BoardDriver = { id: number; full_name: string; active: boolean; vehicle_id: number | null; on_trip: boolean; handover: Handover };
export type Board = { vehicles: BoardVehicle[]; drivers: BoardDriver[]; min_reason: number };
export type Link = { vehicle_id: number; driver_id: number | null };
export type Change = { vehicle_id: number; from_driver_id: number | null; to_driver_id: number | null };
export type Show = 'all' | 'free' | 'taken';

const HANDOVERS = ['active', 'pending_receipt', 'pending_return'];
function handover(value: unknown): Handover { return HANDOVERS.includes(String(value)) ? (String(value) as Handover) : null; }
function id(value: unknown): number | null { const n = Number(value); return value !== null && value !== undefined && value !== '' && Number.isInteger(n) && n > 0 ? n : null; }

export function readBoard(value: unknown): Board {
  const v = (value && typeof value === 'object' ? value : {}) as any;
  const vehicles = (Array.isArray(v.vehicles) ? v.vehicles : []).filter((row: any) => row && id(row.id)).map((row: any) => ({
    id: Number(row.id), plate_number: String(row.plate_number || ''), make_model: String(row.make_model || ''), year: id(row.year),
    vehicle_class: String(row.vehicle_class || ''), driver_id: id(row.driver_id), handover: handover(row.handover), status: String(row.status || 'active') }));
  const drivers = (Array.isArray(v.drivers) ? v.drivers : []).filter((row: any) => row && id(row.id)).map((row: any) => ({
    id: Number(row.id), full_name: String(row.full_name || ''), active: row.active !== false, vehicle_id: id(row.vehicle_id),
    on_trip: row.on_trip === true, handover: handover(row.handover) }));
  const min = Number(v.min_reason);
  return { vehicles, drivers, min_reason: Number.isInteger(min) && min > 0 ? min : 12 };
}

export function driverOf(board: Board, driverId: number | null): BoardDriver | null { return board.drivers.find(d => d.id === driverId) || null; }
export function vehicleOf(board: Board, vehicleId: number | null): BoardVehicle | null { return board.vehicles.find(v => v.id === vehicleId) || null; }

export function counts(board: Board) {
  const taken = board.vehicles.filter(v => v.driver_id !== null).length;
  return { vehicles: board.vehicles.length, taken, free: board.vehicles.length - taken, freeDrivers: board.drivers.filter(d => d.vehicle_id === null && d.active).length };
}

function has(text: string, search: string): boolean { return text.toLowerCase().includes(search.trim().toLowerCase()); }

/** The lines of the board: one per vehicle, in plate order, each with its driver or nobody. */
export function lines(board: Board, search: string, show: Show): { vehicle: BoardVehicle; driver: BoardDriver | null }[] {
  return board.vehicles.map(vehicle => ({ vehicle, driver: driverOf(board, vehicle.driver_id) }))
    .filter(line => show === 'all' || (show === 'free') === (line.vehicle.driver_id === null))
    .filter(line => !search.trim() || has(`${line.vehicle.plate_number} ${line.vehicle.make_model} ${line.driver ? line.driver.full_name : ''}`, search));
}

/** The drivers of the side panel: those without a vehicle first (the ones to drop), or everyone. */
export function panelDrivers(board: Board, tab: 'free' | 'all', search: string): BoardDriver[] {
  return board.drivers.filter(d => (tab === 'all' || (d.vehicle_id === null && d.active)) && (!search.trim() || has(d.full_name, search)))
    .sort((a, b) => Number(a.vehicle_id !== null) - Number(b.vehicle_id !== null) || a.full_name.localeCompare(b.full_name));
}

export type Plan =
  | { kind: 'nothing' }
  | { kind: 'blocked'; why: 'trip' | 'review' | 'inactive'; name: string }
  | { kind: 'link'; links: Link[]; needsReason: boolean }
  | { kind: 'occupied'; current: BoardDriver; replace: Link[]; swap: Link[] | null; needsReason: boolean };

function blocked(board: Board, drivers: (BoardDriver | null)[], vehicles: (BoardVehicle | null)[]): Plan | null {
  for (const d of drivers) if (d && d.on_trip) return { kind: 'blocked', why: 'trip', name: d.full_name };
  for (const d of drivers) if (d && d.handover && d.handover !== 'active') return { kind: 'blocked', why: 'review', name: d.full_name };
  for (const v of vehicles) if (v && v.handover && v.handover !== 'active') return { kind: 'blocked', why: 'review', name: v.plate_number };
  return null;
}
function reasonNeeded(drivers: (BoardDriver | null)[], vehicles: (BoardVehicle | null)[]): boolean {
  return drivers.some(d => d && d.handover === 'active') || vehicles.some(v => v && v.handover === 'active');
}

/** What dropping a driver on a vehicle's line means. */
export function dropPlan(board: Board, driverId: number, vehicleId: number): Plan {
  const driver = driverOf(board, driverId), vehicle = vehicleOf(board, vehicleId);
  if (!driver || !vehicle || vehicle.driver_id === driver.id) return { kind: 'nothing' };
  if (!driver.active) return { kind: 'blocked', why: 'inactive', name: driver.full_name };
  const current = driverOf(board, vehicle.driver_id), old = vehicleOf(board, driver.vehicle_id);
  const stop = blocked(board, [driver, current], [vehicle, old]);
  if (stop) return stop;
  const needsReason = reasonNeeded([driver, current], [vehicle, old]);
  const link = [{ vehicle_id: vehicle.id, driver_id: driver.id }];
  if (!current) return { kind: 'link', links: link, needsReason };
  return { kind: 'occupied', current, replace: link, swap: old ? [...link, { vehicle_id: old.id, driver_id: current.id }] : null, needsReason };
}

/** Taking the driver off a vehicle's line. */
export function removePlan(board: Board, vehicleId: number): Plan {
  const vehicle = vehicleOf(board, vehicleId), driver = vehicle ? driverOf(board, vehicle.driver_id) : null;
  if (!vehicle || vehicle.driver_id === null) return { kind: 'nothing' };
  const stop = blocked(board, [driver], [vehicle]);
  if (stop) return stop;
  return { kind: 'link', links: [{ vehicle_id: vehicle.id, driver_id: null }], needsReason: reasonNeeded([driver], [vehicle]) };
}

/** The links that put back what a change replaced. */
export function undoLinks(changes: Change[]): Link[] { return changes.map(c => ({ vehicle_id: c.vehicle_id, driver_id: c.from_driver_id })); }
export function readChanges(value: unknown): Change[] {
  const list = value && typeof value === 'object' && Array.isArray((value as any).changes) ? (value as any).changes : [];
  return list.filter((c: any) => c && id(c.vehicle_id)).map((c: any) => ({ vehicle_id: Number(c.vehicle_id), from_driver_id: id(c.from_driver_id), to_driver_id: id(c.to_driver_id) }));
}

export function linksBody(companyId: string, links: Link[], confirmReplace: boolean, reason: string, activateParked = false) {
  const body: Record<string, unknown> = { links, confirm_replace: confirmReplace };
  if (activateParked) body.activate_parked = true;   // the manager answered "Make it Active?" for a Parked vehicle
  if (companyId) body.company_id = Number(companyId);
  if (reason.trim()) body.reason = reason.trim();
  return body;
}

export function reasonProblem(reason: string, min: number, lang: Lang): string {
  if (reason.trim().replace(/\s+/g, ' ').length >= min) return '';
  return lang === 'en' ? `Write why, in ${min} characters or more.` : `اكتب السبب في ${min} حرفاً أو أكثر.`;
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0] || '').charAt(0) + (parts.length > 1 ? parts[parts.length - 1].charAt(0) : '')).toUpperCase() || '?';
}
export function vehicleText(v: BoardVehicle): string { return [v.make_model, v.year].filter(Boolean).join(' '); }

export function blockedText(plan: { why: 'trip' | 'review' | 'inactive'; name: string }, lang: Lang): string {
  if (plan.why === 'trip') return lang === 'en' ? `${plan.name} has a trip running. Change the vehicle after the trip ends.` : `لدى ${plan.name} رحلة جارية. غيّر المركبة بعد انتهاء الرحلة.`;
  if (plan.why === 'inactive') return lang === 'en' ? `${plan.name} is not active.` : `${plan.name} غير نشط.`;
  return lang === 'en' ? `A handover is waiting for review (${plan.name}). Approve or reject it on the Vehicle Handover page first.`
    : `يوجد استلام بانتظار المراجعة (${plan.name}). اعتمده أو ارفضه من صفحة استلام وتسليم المركبات أولاً.`;
}

export function doneText(board: Board, changes: Change[], lang: Lang): string {
  const gained = changes.filter(c => c.to_driver_id !== null);
  if (!gained.length) return lang === 'en' ? 'Driver taken off the vehicle.' : 'أُزيل السائق من المركبة.';
  return gained.map(c => {
    const d = driverOf(board, c.to_driver_id), v = vehicleOf(board, c.vehicle_id);
    return lang === 'en' ? `${d ? d.full_name : 'Driver'} is now on ${v ? v.plate_number : 'the vehicle'}.` : `${d ? d.full_name : 'السائق'} الآن على ${v ? v.plate_number : 'المركبة'}.`;
  }).join(' ');
}
