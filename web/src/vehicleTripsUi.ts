// Vehicle trips (Historical Tracking): the plain arithmetic and wording of the list, kept apart from the screen so it is tested on
// its own (web/tests/vehicleTrips.test.ts). No imports on purpose.
//
// A vehicle has its own record, separate from its driver's (21 December 2026): its tracker's trips when it has a tracker, else its
// dashcam's, else its driver's phone trips. A tracker or dashcam trip starts when the ignition goes on and ends when it goes off.
export type VehicleTrip = {id:number;source:'tracker'|'dashcam'|'phone';vehicle_id:number;driver_name:string|null;started_at:string;ended_at:string|null;
  status:string;distance_km:number|null;max_speed_kmh:number|null;event_count:number;end_reason:string|null;route_path:string};
type Lang = 'en'|'ar';

export function sourceLabel(source:string,lang:Lang):string{
  if(source==='tracker')return lang==='en'?'Tracker':'جهاز التتبع';
  if(source==='dashcam')return lang==='en'?'Dashcam':'كاميرا المركبة';
  return lang==='en'?'Driver phone':'هاتف السائق';
}

/** Why a trip ended, when it is worth saying: the ordinary end (ignition off) says nothing. */
export function endNote(trip:{status:string;end_reason:string|null},lang:Lang):string{
  if(trip.status==='active')return '';
  if(trip.end_reason==='no_data')return lang==='en'?'The device went quiet':'انقطع الجهاز';
  if(trip.end_reason==='stopped')return lang==='en'?'Ended when the vehicle stopped':'انتهت عند توقف المركبة';
  return '';
}

export function tripMinutes(trip:{started_at:string;ended_at:string|null},now:number):number{
  const from=Date.parse(trip.started_at), to=trip.ended_at?Date.parse(trip.ended_at):now;
  return Number.isFinite(from)&&Number.isFinite(to)?Math.max(0,Math.round((to-from)/60000)):0;
}

export function totals(trips:VehicleTrip[],now:number):{trips:number;km:number;minutes:number;tracker:number;dashcam:number;phone:number;active:number}{
  return trips.reduce((sum,t)=>({trips:sum.trips+1,km:sum.km+Math.max(0,t.distance_km||0),minutes:sum.minutes+tripMinutes(t,now),
    tracker:sum.tracker+(t.source==='tracker'?1:0),dashcam:sum.dashcam+(t.source==='dashcam'?1:0),
    phone:sum.phone+(t.source==='tracker'||t.source==='dashcam'?0:1),active:sum.active+(t.status==='active'?1:0)}),
    {trips:0,km:0,minutes:0,tracker:0,dashcam:0,phone:0,active:0});
}

/** Newest first, as a list people read from the top. */
export function newestFirst(trips:VehicleTrip[]):VehicleTrip[]{
  return [...trips].sort((a,b)=>Date.parse(b.started_at)-Date.parse(a.started_at)||b.id-a.id);
}

/** The first and last instant of a range of Riyadh days ("2026-12-21"), or null when the range is not one to ask for. */
export function dayRange(from:string,to:string,maxDays=92):{start:string;end:string}|null{
  const a=Date.parse(`${from}T00:00:00+03:00`), b=Date.parse(`${to}T23:59:59+03:00`);
  if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a||b-a>maxDays*86400000)return null;
  return {start:new Date(a).toISOString(),end:new Date(b).toISOString()};
}
