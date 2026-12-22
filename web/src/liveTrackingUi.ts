// Live Tracking: the parts of the vehicle panel that are plain arithmetic, kept apart from the screen so they are tested on their own
// (web/tests/live_tracking.test.ts). No imports on purpose, except a type.
import type { LiveTrail } from './LiveFleetMap';

// How an event is worded for the reader (the panel passes tripDialogUi's eventLabel and eventValueText).
export type EventWords = (type:string,value:number)=>{label:string;detail:string};
// source and route_path come with the vehicle's own trips (/api/v1/fleet/vehicle-trips/search): a trip made by the vehicle's tracker
// has a negative id there, so it is never taken for a phone trip with the same number.
export type TripRow = {id:number;started_at:string;ended_at:string|null;status:string;distance_km:number|null;event_count:number;source?:'tracker'|'dashcam'|'phone';route_path?:string;driver_name?:string|null;max_speed_kmh?:number|null;vehicle_id?:number|null;end_reason?:string|null};
export type RoutePoint = {latitude:number;longitude:number;recorded_at:string;speed_kmh:number|null};
// Where a trip's route is read: the path the server gave with the trip, otherwise the phone trip's.
export function tripRoutePath(trip:{id:number;route_path?:string}):string{ return trip.route_path||`/api/v1/fleet/trips/${trip.id}/route`; }
// input_events: the tracker's inputs and outputs that changed during a vehicle's own trip (a door, the panic button, a relay)
export type InputEvent = {recorded_at:string;kind:string;number:number;on:boolean;role:string;latitude:number|null;longitude:number|null};
export type Route = {input_events?:InputEvent[];trip_id:number;status:string;points:RoutePoint[];violations:{id:number;type:string;value:number;latitude:number;longitude:number;recorded_at:string}[]};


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

// ---- Historical Tracking: one vehicle's whole day, and where violations gather (December 2026) ----

export type DaySegment = {kind:'driving'|'idle'|'parked';from:number;to:number;latitude:number|null;longitude:number|null};
export type DayStop = {n:number;kind:'idle'|'parked';from:number;to:number;minutes:number;latitude:number;longitude:number};
const STANDING_KMH = 3;          // slower than this is standing
const IDLE_MIN_MS = 120000;      // standing this long inside a trip is "idle" (engine on, not moving), shorter is traffic

// The day as pieces in time order: driving, idle (standing two minutes or more inside a trip) and parked (between trips, before the
// first and after the last, up to `until`). `routes` are the day's trips; each piece of standing carries the place it happened.
export function daySegments(routes:Route[],dayStart:number,until:number):DaySegment[]{
  const trips = routes.map(r=>timedPoints(r,100000)).filter(p=>p.length>0).sort((a,b)=>a[0].ms-b[0].ms);
  const out:DaySegment[] = [];
  const push = (s:DaySegment)=>{ if(s.to>s.from) out.push(s); };
  let cursor = dayStart, last:TimedPoint|null = null;
  for(const points of trips){
    const first = points[0], end = points[points.length-1];
    push({kind:'parked',from:cursor,to:Math.max(cursor,first.ms),latitude:(last||first).latitude,longitude:(last||first).longitude});
    let runStart = first.ms, standingFrom = -1;
    for(let i=0;i<points.length;i++){
      const standing = (points[i].speed_kmh??0)<STANDING_KMH;
      if(standing&&standingFrom<0)standingFrom=i;
      const closes = standingFrom>=0&&(!standing||i===points.length-1);
      if(closes){
        const lastStanding = standing?i:i-1;
        if(points[lastStanding].ms-points[standingFrom].ms>=IDLE_MIN_MS){
          push({kind:'driving',from:runStart,to:points[standingFrom].ms,latitude:null,longitude:null});
          push({kind:'idle',from:points[standingFrom].ms,to:points[lastStanding].ms,latitude:points[standingFrom].latitude,longitude:points[standingFrom].longitude});
          runStart = points[lastStanding].ms;
        }
        standingFrom = -1;
      }
    }
    push({kind:'driving',from:runStart,to:end.ms,latitude:null,longitude:null});
    cursor = Math.max(cursor,end.ms); last = end;
  }
  if(last)push({kind:'parked',from:cursor,to:Math.max(cursor,until),latitude:last.latitude,longitude:last.longitude});
  return out.filter(s=>s.to>dayStart).map(s=>({...s,from:Math.max(s.from,dayStart)}));
}

// The stops worth a pin: idle or parked for `minMinutes` or more, numbered in time order.
export function dayStops(segments:DaySegment[],minMinutes=3):DayStop[]{
  const stops:DayStop[] = [];
  for(const s of segments){
    if(s.kind==='driving'||s.latitude===null||s.longitude===null)continue;
    const minutes = (s.to-s.from)/60000;
    if(minutes>=minMinutes)stops.push({n:stops.length+1,kind:s.kind,from:s.from,to:s.to,minutes:Math.round(minutes),latitude:s.latitude,longitude:s.longitude});
  }
  return stops;
}

// The day's points of every trip in one list, in time order (for the map's route and for moving the marker to a time).
export function dayPoints(routes:Route[],limit=3000):TimedPoint[]{
  const all = routes.flatMap(r=>timedPoints(r,100000)).sort((a,b)=>a.ms-b.ms);
  const every = Math.max(1,Math.ceil(all.length/limit));
  return all.filter((_,i)=>i%every===0||i===all.length-1);
}

// The top speed in each of `buckets` equal slices of time between `from` and `to` (null where nothing was driven): the speed chart.
export function speedSeries(points:TimedPoint[],from:number,to:number,buckets=240):(number|null)[]{
  const series:(number|null)[] = Array.from({length:buckets},()=>null);
  if(to<=from)return series;
  for(const p of points){
    if(p.ms<from||p.ms>to||p.speed_kmh==null)continue;
    const i = Math.min(buckets-1,Math.floor((p.ms-from)/(to-from)*buckets));
    if(series[i]===null||p.speed_kmh>(series[i] as number))series[i]=p.speed_kmh;
  }
  return series;
}

export function durationText(minutes:number,lang:'en'|'ar'):string{
  const h=Math.floor(minutes/60), m=Math.round(minutes%60);
  if(lang==='en')return h?`${h} h ${m} min`:`${m} min`;
  return h?`${h} س ${m} د`:`${m} د`;
}

// Where violations gather: the map cut into squares of about `cellM` metres, the squares with the most events first. `groupOf`
// names the kind of an event type (eventMarks.markOf), so each place also says what happens there.
export function hotspots<T extends {type:string;latitude:number;longitude:number}>(events:T[],groupOf:(type:string)=>string,cellM=250,top=15):{latitude:number;longitude:number;count:number;kinds:Record<string,number>}[]{
  const cells = new Map<string,{lat:number;lng:number;count:number;kinds:Record<string,number>}>();
  for(const e of events){
    if(!Number.isFinite(e.latitude)||!Number.isFinite(e.longitude))continue;
    const dLat = cellM/111195, dLng = cellM/(111195*Math.max(0.01,Math.cos(e.latitude*Math.PI/180)));
    const key = `${Math.floor(e.latitude/dLat)}:${Math.floor(e.longitude/dLng)}`;
    const cell = cells.get(key)||{lat:0,lng:0,count:0,kinds:{}};
    cell.lat+=e.latitude; cell.lng+=e.longitude; cell.count++;
    const kind = groupOf(e.type); cell.kinds[kind]=(cell.kinds[kind]||0)+1;
    cells.set(key,cell);
  }
  return [...cells.values()].filter(c=>c.count>=2).sort((a,b)=>b.count-a.count).slice(0,top)
    .map(c=>({latitude:c.lat/c.count,longitude:c.lng/c.count,count:c.count,kinds:c.kinds}));
}
