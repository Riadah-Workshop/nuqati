// Live Tracking: the parts of the vehicle panel that are plain arithmetic, kept apart from the screen so they are tested on their own
// (web/tests/live_tracking.test.ts). No imports on purpose, except a type.
import type { LiveTrail } from './LiveFleetMap';

// How an event is worded for the reader (the panel passes tripDialogUi's eventLabel and eventValueText).
export type EventWords = (type:string,value:number)=>{label:string;detail:string};
export type TripRow = {id:number;started_at:string;ended_at:string|null;status:string;distance_km:number|null;event_count:number};
export type RoutePoint = {latitude:number;longitude:number;recorded_at:string;speed_kmh:number|null};
export type Route = {trip_id:number;status:string;points:RoutePoint[];violations:{id:number;type:string;value:number;latitude:number;longitude:number;recorded_at:string}[]};


const RIYADH_OFFSET_MS = 3*3600*1000;
export const DAY_MS = 24*3600*1000;
// Midnight in Saudi time (UTC+3, no summer time) of the day that contains `now`, as a UTC instant.
export function riyadhDayStart(now:number):number{ return Math.floor((now+RIYADH_OFFSET_MS)/DAY_MS)*DAY_MS-RIYADH_OFFSET_MS; }

// The route for the map: at most `limit` points (every n-th, always the last), with the events worded for the reader.
export function toLiveTrail(route:Route,words:EventWords,limit=800):LiveTrail{
  const every = Math.max(1,Math.ceil(route.points.length/limit));
  const points = route.points.filter((_,i)=>i%every===0||i===route.points.length-1).map(p=>[p.latitude,p.longitude,p.speed_kmh] as [number,number,number|null]);
  return {tripId:route.trip_id,points,events:route.violations.map(v=>({...words(v.type,v.value),latitude:v.latitude,longitude:v.longitude,recorded_at:v.recorded_at}))};
}

// Where each of today's trips sits on a 24-hour line, in percent. A trip still running ends "now".
export function dayBars(trips:TripRow[],dayStart:number,now:number):{id:number;left:number;width:number;active:boolean}[]{
  return trips.map(t=>{
    const from = Math.max(dayStart,Date.parse(t.started_at));
    const to = Math.min(dayStart+DAY_MS,t.ended_at?Date.parse(t.ended_at):now);
    return {id:t.id,left:(from-dayStart)/DAY_MS*100,width:Math.max(0.5,(to-from)/DAY_MS*100),active:t.status==='active'};
  }).filter(b=>Number.isFinite(b.left)&&Number.isFinite(b.width)&&b.left<100);
}

