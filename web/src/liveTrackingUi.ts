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
  return {tripId:route.trip_id,points,events:route.violations.map(v=>({type:v.type,...words(v.type,v.value),latitude:v.latitude,longitude:v.longitude,recorded_at:v.recorded_at}))};
}

// Where each of today's trips sits on a 24-hour line, in percent. A trip still running ends "now".
export function dayBars(trips:TripRow[],dayStart:number,now:number):{id:number;left:number;width:number;active:boolean}[]{
  return trips.map(t=>{
    const from = Math.max(dayStart,Date.parse(t.started_at));
    const to = Math.min(dayStart+DAY_MS,t.ended_at?Date.parse(t.ended_at):now);
    return {id:t.id,left:(from-dayStart)/DAY_MS*100,width:Math.max(0.5,(to-from)/DAY_MS*100),active:t.status==='active'};
  }).filter(b=>Number.isFinite(b.left)&&Number.isFinite(b.width)&&b.left<100);
}


// ---- replaying a past trip, the nearest vehicles and the day picker (December 2026) ----

export type TimedPoint = {latitude:number;longitude:number;speed_kmh:number|null;ms:number};

// The points of a route that have a place and a time, in time order, at most `limit` of them (every n-th, always the last).
export function timedPoints(route:Route,limit=1500):TimedPoint[]{
  const all = route.points.map(p=>({latitude:p.latitude,longitude:p.longitude,speed_kmh:p.speed_kmh,ms:Date.parse(p.recorded_at)}))
    .filter(p=>Number.isFinite(p.ms)&&Number.isFinite(p.latitude)&&Number.isFinite(p.longitude)).sort((a,b)=>a.ms-b.ms);
  const every = Math.max(1,Math.ceil(all.length/limit));
  return all.filter((_,i)=>i%every===0||i===all.length-1);
}

export function bearingDeg(fromLat:number,fromLng:number,toLat:number,toLng:number):number{
  const r=Math.PI/180, y=Math.sin((toLng-fromLng)*r)*Math.cos(toLat*r);
  const x=Math.cos(fromLat*r)*Math.sin(toLat*r)-Math.sin(fromLat*r)*Math.cos(toLat*r)*Math.cos((toLng-fromLng)*r);
  return (Math.atan2(y,x)/r+360)%360;
}

// Where the vehicle was `elapsedMs` after the first point: between two points it is placed in proportion to the time. Before the
// start it is the first point, after the end the last. `heading` is null while it does not move.
export function replayAt(points:TimedPoint[],elapsedMs:number):{latitude:number;longitude:number;speed_kmh:number|null;heading:number|null;ms:number}|null{
  if(!points.length)return null;
  const first=points[0], last=points[points.length-1], at=first.ms+Math.max(0,elapsedMs);
  if(points.length===1||at<=first.ms)return {latitude:first.latitude,longitude:first.longitude,speed_kmh:first.speed_kmh,heading:null,ms:first.ms};
  if(at>=last.ms)return {latitude:last.latitude,longitude:last.longitude,speed_kmh:last.speed_kmh,heading:null,ms:last.ms};
  let low=0, high=points.length-1;
  while(high-low>1){const mid=(low+high)>>1; if(points[mid].ms<=at)low=mid; else high=mid;}
  const a=points[low], b=points[high], k=b.ms===a.ms?0:(at-a.ms)/(b.ms-a.ms);
  const moved=a.latitude!==b.latitude||a.longitude!==b.longitude;
  return {latitude:a.latitude+(b.latitude-a.latitude)*k,longitude:a.longitude+(b.longitude-a.longitude)*k,speed_kmh:a.speed_kmh,
    heading:moved?bearingDeg(a.latitude,a.longitude,b.latitude,b.longitude):null,ms:at};
}

// Straight-line distance in km (the earth as a sphere): good enough to say which vehicle is nearest.
export function distanceKm(lat1:number,lng1:number,lat2:number,lng2:number):number{
  const r=Math.PI/180, h=Math.sin((lat2-lat1)*r/2)**2+Math.cos(lat1*r)*Math.cos(lat2*r)*Math.sin((lng2-lng1)*r/2)**2;
  return 12742*Math.asin(Math.min(1,Math.sqrt(h)));
}
export function distanceText(km:number,lang:'en'|'ar'):string{
  if(km<1)return `${Math.round(km*1000/10)*10} ${lang==='en'?'m':'م'}`;
  return `${km<10?km.toFixed(1):Math.round(km)} ${lang==='en'?'km':'كم'}`;
}

// The calendar day in Saudi time: "2026-12-06" for an instant, and the instant a day begins.
export function riyadhDate(now:number):string{ return new Date(now+RIYADH_OFFSET_MS).toISOString().slice(0,10); }
export function riyadhDateStart(date:string):number{ return Date.parse(`${date}T00:00:00+03:00`); }
