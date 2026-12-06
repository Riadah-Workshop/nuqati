// The Live Tracking map (December 2026). Unlike FleetPositionMap, whose frame is rebuilt from scratch for every refresh, this frame is
// created once and then only told what changed (postMessage): the zoom and the place the user is looking at are kept, vehicles glide
// to their new position, a moving vehicle is an arrow that points where it is going, and vehicles close together become one counted
// bubble when zoomed out. The frame is the same kind of sandboxed `srcDoc` iframe with Leaflet inline (see leafletInline.ts).
import { useEffect, useMemo, useRef } from 'react';
import { leafletScriptTag, leafletStyleTag } from './leafletInline';
import { isSessionEvent, markOf, markTable } from './eventMarks';

type Zone = {id:string;name:string;latitude:number;longitude:number;radius_m:number;mode:string;vehicle_ids?:number[]|null;speed_limit_kmh?:number|null;shape?:string;polygon_points?:number[][]|null};
type Area = {id:string;name:string;status:string;speed_limit_kmh?:number|null};
type Position = {vehicle_id:number;plate:string;driver_name:string|null;driver_id:number|null;latitude:number|null;longitude:number|null;recorded_at:string|null;speed_kmh:number|null;accuracy_m?:number|null;age_seconds:number|null;state:string;trip_active:boolean;geofences:Area[]};
type Event = {id:number;driver_id:number;type:string;latitude:number;longitude:number;recorded_at:string;value:number;layer:'active'|'passive';label?:string;detail?:string};
// What the frame gets for an event: which mark to draw (eventMarks.ts) and the words for its popup.
type MapEvent = {latitude:number;longitude:number;recorded_at:string;mark:string;severe:boolean;label:string;detail:string;faded?:boolean};

// The route of the selected vehicle's trip: [latitude, longitude, km/h] points, oldest first, and the trip's events with their wording.
// `stretches` are the pieces of road driven while speeding (eventMarks.speedingStretches): speeding is drawn as road, not as a pin.
export type LiveTrail = {tripId:number;points:[number,number,number|null][];events:{type:string;label:string;detail:string;latitude:number;longitude:number;recorded_at:string}[];
  stretches?:{path:[number,number][];top:number;severe:boolean}[]};
export type LiveMapPayload = {type:'nq-live';positions:Position[];zones:Zone[];events:MapEvent[];selectedId:number|null;fitKey:string;trail:(Omit<LiveTrail,'events'>&{events:MapEvent[]})|null;follow:boolean;
  base:'streets'|'satellite';labels:boolean;picking:boolean;pin:[number,number]|null;focus:{latitude:number;longitude:number;key:string}|null;
  stops:LiveStop[];area:{latitude:number;longitude:number;radius_m:number}|null};
// A numbered stop of a vehicle's day (Historical Tracking).
export type LiveStop = {n:number;latitude:number;longitude:number;label:string;parked:boolean};
// Where the replayed vehicle is right now. Sent on its own, many times a second, so the rest of the map is not redrawn for it.
export type LiveReplayPoint = {latitude:number;longitude:number;heading:number|null}|null;

type MapProps = {positions:Position[];lang:'en'|'ar';zones?:Zone[];events?:Event[];selectedVehicleId?:number|null;showActive?:boolean;showPassive?:boolean;showZones?:boolean;limitEventsToPositions?:boolean;fitKey?:string;trail?:LiveTrail|null;follow?:boolean;base?:'streets'|'satellite';labels?:boolean;picking?:boolean;pin?:[number,number]|null;focus?:{latitude:number;longitude:number;key:string}|null;replay?:LiveReplayPoint;hiddenMarks?:string[];stops?:LiveStop[];area?:{latitude:number;longitude:number;radius_m:number}|null;
  onSelect?:(vehicleId:number)=>void;onFollowOff?:()=>void;onPoint?:(latitude:number,longitude:number)=>void};

// Satellite needs the map provider's key; without one only the street map exists.
export const liveMapHasSatellite = Boolean(import.meta.env.VITE_MAPTILER_API_KEY);

const serialize = (value:unknown)=>JSON.stringify(value).replace(/</g,'\\u003c').replace(/\u2028|\u2029/g,' ');

// What the frame is told. Kept apart from the component so that CI can build a frame with data already in it.
export function liveMapPayload({positions,zones=[],events=[],selectedVehicleId=null,showActive=true,showPassive=false,showZones=true,limitEventsToPositions=false,fitKey='',trail=null,follow=false,base='streets',labels=false,picking=false,pin=null,focus=null,hiddenMarks=[],stops=[],area=null}:Omit<MapProps,'lang'|'onSelect'|'onFollowOff'|'onPoint'|'replay'>):LiveMapPayload{
  const drivers = new Set((selectedVehicleId?positions.filter(p=>p.vehicle_id===selectedVehicleId):positions).map(p=>p.driver_id).filter((id):id is number=>id!==null));
  // An event becomes a mark of its kind. Kinds switched off in the legend are left out, and so are the "speeding for 40 s" session
  // events, which repeat the speeding event beside them.
  const shown=(type:string)=>!isSessionEvent(type)&&!hiddenMarks.includes(markOf(type).group);
  const toMark=(e:{type:string;latitude:number;longitude:number;recorded_at:string;label?:string;detail?:string},faded=false):MapEvent=>{
    const m=markOf(e.type);
    return {latitude:e.latitude,longitude:e.longitude,recorded_at:e.recorded_at,mark:m.group,severe:m.severe,label:e.label||String(e.type).replace(/_/g,' '),detail:e.detail||'',faded};
  };
  const stretches=trail&&!hiddenMarks.includes('speeding')?(trail.stretches||[]):[];
  // On Live the events of other drivers are hidden while one vehicle is selected; a page with no vehicles (Historical) shows all it is given.
  return {type:'nq-live',positions,selectedId:selectedVehicleId,fitKey,follow:Boolean(follow&&selectedVehicleId),base,labels,picking,pin,focus,stops,area,
    // with the stretches drawn, the speeding pins on the trail would only repeat them
    trail:trail?{tripId:trail.tripId,points:trail.points,stretches,events:trail.events.filter(e=>shown(e.type)&&!(stretches.length&&markOf(e.type).group==='speeding')).map(e=>toMark(e))}:null,
    zones:showZones?zones.filter(z=>!selectedVehicleId||z.vehicle_ids==null||z.vehicle_ids.includes(selectedVehicleId)):[],
    events:events.filter(e=>shown(e.type)&&(e.layer==='active'?showActive:showPassive)&&((!selectedVehicleId&&!limitEventsToPositions)||drivers.has(e.driver_id))).map(e=>toMark(e,e.layer!=='active'))};
}

// The whole frame as one HTML string. `initial` puts a first payload inside it (CI opens the frame on its own, with no parent page).
export function buildLiveMapHtml({lang,initial=null,initialReplay=null}:{lang:'en'|'ar';initial?:LiveMapPayload|null;initialReplay?:LiveReplayPoint}):string{
  const en = lang==='en';
  const words = {status:en?'Status':'الحالة',speed:en?'Speed':'السرعة',last:en?'Last GPS':'آخر تحديث',accuracy:en?'GPS accuracy':'دقة GPS',geofence:en?'Geofence':'المنطقة',
    outside:en?'Outside assigned geofences':'خارج المناطق المحددة',boundary:en?'Boundary uncertain':'الحد غير مؤكد',moving:en?'Moving':'متحركة',stationary:en?'Stopped':'متوقفة',
    offline:en?'Offline / uncertain':'غير متصلة / غير مؤكدة',fit:en?'Show all vehicles':'عرض كل المركبات',start:en?'Trip start':'بداية الرحلة',speeding:en?'Speeding':'تجاوز السرعة',replay:en?'Replay':'إعادة العرض',pin:en?'Nearest vehicles are measured from here':'تُقاس أقرب المركبات من هنا',kmh:en?'km/h':'كم/س',vehicles:en?'vehicles':'مركبات',locale:en?'en-GB':'ar-SA'};
  const key = serialize(import.meta.env.VITE_MAPTILER_API_KEY||'');
  return `<!doctype html><html dir="${en?'ltr':'rtl'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">${leafletStyleTag}<style>
html,body,#map{height:100%;width:100%;margin:0}body{font:13px system-ui,-apple-system,"Segoe UI",Arial,sans-serif}
.veh{position:relative}.veh svg{display:block;filter:drop-shadow(0 1px 2px #0005)}
.veh .dot{display:block;width:16px;height:16px;margin:5px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 0 1.5px #10283d,0 1px 3px #0006}
.veh .plate{display:none;position:absolute;top:29px;left:50%;transform:translateX(-50%);background:#10283d;color:#fff;border-radius:5px;padding:1px 6px;font-size:11px;font-weight:600;white-space:nowrap;box-shadow:0 1px 3px #0005}
body.labels .veh .plate,.veh.sel .plate{display:block}
.veh.sel::before{content:"";position:absolute;inset:-7px;border-radius:50%;border:3px solid #2563eb;background:#2563eb22}
.cluster{display:flex;align-items:center;justify-content:center;border-radius:50%;background:#10283d;color:#fff;border:3px solid #fff;box-shadow:0 2px 6px #0006;font-weight:700;font-size:13px;cursor:pointer;position:relative}
.cluster i{position:absolute;top:-6px;right:-6px;min-width:16px;height:16px;padding:0 3px;box-sizing:border-box;border-radius:8px;background:#22a565;border:2px solid #fff;font-style:normal;font-size:10px;line-height:12px;text-align:center}
.zone-name{background:#10283d;color:#c8fc61;border:1px solid #a5d84c;border-radius:5px;padding:2px 5px;white-space:nowrap;font-size:11px}
#fit{position:absolute;z-index:900;top:80px;left:10px;width:34px;height:34px;border-radius:4px;border:2px solid #0003;background:#fff;cursor:pointer;font-size:17px;line-height:1;padding:0;color:#10283d}
#fit:hover{background:#f4f4f4}
body.picking #map,body.picking .leaflet-interactive{cursor:crosshair}
.ghost svg{display:block;filter:drop-shadow(0 1px 3px #0008)}.ghost .dot{display:block;width:16px;height:16px;margin:5px;border-radius:50%;background:#2563eb;border:3px solid #fff;box-shadow:0 1px 4px #0008}
.ev svg{display:block;filter:drop-shadow(0 1px 2px #0006)}.ev.faded{opacity:.55}
.evb{display:flex;align-items:center;justify-content:center;border-radius:50%;border:2px solid #fff;box-shadow:0 1px 5px #0007;cursor:pointer}
.evb b{display:flex;align-items:center;justify-content:center;width:62%;height:62%;border-radius:50%;background:#fff;color:#10283d;font-size:11.5px;font-weight:800}
.spd{display:inline-block;min-width:22px;padding:1px 4px;border-radius:11px;background:#fff;border:3px solid #ea580c;color:#10283d;font-size:11px;font-weight:800;text-align:center;line-height:16px;box-shadow:0 1px 3px #0006;white-space:nowrap}.spd.severe{border-color:#b91c1c}
.stop{display:flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:50%;background:#10283d;color:#fff;border:2px solid #fff;box-shadow:0 1px 4px #0007;font-size:11.5px;font-weight:800}.stop.idle{background:#b45309}
.pin{width:18px;height:18px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:#2563eb;border:3px solid #fff;box-shadow:0 1px 4px #0008}
.legend{position:absolute;bottom:22px;inset-inline-end:10px;background:#fffffff2;color:#10283d;padding:6px 9px;border-radius:8px;z-index:900;box-shadow:0 1px 5px #0004;display:flex;gap:10px;font-size:11px}
.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-inline-end:4px}
.no-vehicles .legend>span:not(.bands){display:none}.no-vehicles:not(.has-trail) .legend{display:none}.no-vehicles .legend .bands{padding-inline-start:0;border-inline-start:0}
.legend .bands{display:none;gap:8px;padding-inline-start:10px;border-inline-start:1px solid #0002}body.has-trail .legend .bands{display:flex}
.legend .bands b{display:inline-block;width:14px;height:4px;border-radius:2px;margin-inline-end:4px;vertical-align:middle}
.leaflet-popup-content{margin:10px 12px;line-height:1.5}.leaflet-popup-content b{font-size:14px}
</style></head><body><div id="map"></div><button id="fit" type="button" title="${words.fit}" aria-label="${words.fit}">⤢</button>
<div class="legend"><span><i style="background:#22a565"></i>${words.moving}</span><span><i style="background:#f0a63a"></i>${words.stationary}</span><span><i style="background:#94a3b8"></i>${words.offline}</span><span class="bands"><span><b style="background:#38bdf8"></b>0–40</span><span><b style="background:#22a565"></b>40–80</span><span><b style="background:#f59e0b"></b>80–120</span><span><b style="background:#e11d48"></b>120+ ${words.kmh}</span></span></div>
${leafletScriptTag}<script>
(function(){
var T=${serialize(words)},M=${serialize(markTable(24))},KEY=${key},INITIAL=${serialize(initial)},REPLAY=${serialize(initialReplay?{at:[initialReplay.latitude,initialReplay.longitude],heading:initialReplay.heading}:null)};
var map=L.map('map',{zoomSnap:.5}).setView([24.7,46.7],6);
var streets=KEY?L.tileLayer('https://api.maptiler.com/maps/streets-v4/256/{z}/{x}/{y}.png?key='+encodeURIComponent(KEY),{maxZoom:19,attribution:'&copy; MapTiler &copy; OpenStreetMap'}):L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap'});
// Satellite with road names, from the same provider; only with its key.
var satellite=KEY?L.tileLayer('https://api.maptiler.com/maps/hybrid/256/{z}/{x}/{y}.jpg?key='+encodeURIComponent(KEY),{maxZoom:19,attribution:'&copy; MapTiler &copy; OpenStreetMap'}):null;
var baseName='streets';streets.addTo(map);
function setBase(name){if(name!=='satellite'||!satellite)name='streets';if(name===baseName)return;map.removeLayer(baseName==='satellite'?satellite:streets);baseName=name;(name==='satellite'?satellite:streets).addTo(map)}
var zoneLayer=L.layerGroup().addTo(map),areaLayer=L.layerGroup().addTo(map),trailLayer=L.layerGroup().addTo(map),stopLayer=L.layerGroup().addTo(map),eventLayer=L.layerGroup().addTo(map),clusterLayer=L.layerGroup().addTo(map);
var vehicles={},selectedId=null,fitKey=null,fitted=false,trailKey='',following=false,alwaysLabels=false,picking=false,pinMarker=null,pinKey='',focusKey='',ghost=null,ghostSeen=false,eventItems=[],stopKey='',areaKey='',lastTrail=[];
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function num(v){return typeof v==='number'&&isFinite(v)}
function fmtDate(s){if(!s)return '—';try{return new Date(s).toLocaleString(T.locale,{timeZone:'Asia/Riyadh'})}catch(e){return String(s)}}
function colorOf(s){return s==='moving'?'#22a565':s==='stationary'?'#f0a63a':'#94a3b8'}
function stateWord(s){return s==='moving'?T.moving:s==='stationary'?T.stationary:T.offline}
function bearing(a,b){var r=Math.PI/180,y=Math.sin((b[1]-a[1])*r)*Math.cos(b[0]*r),x=Math.cos(a[0]*r)*Math.sin(b[0]*r)-Math.sin(a[0]*r)*Math.cos(b[0]*r)*Math.cos((b[1]-a[1])*r);return (Math.atan2(y,x)/r+360)%360}
function iconFor(v){
  var c=colorOf(v.data.state),moving=v.data.state==='moving'&&v.heading!==null;
  var shape=moving?'<svg width="30" height="30" viewBox="0 0 30 30" style="transform:rotate('+Math.round(v.heading)+'deg)"><path d="M15 3 L24 25 L15 20 L6 25 Z" fill="'+c+'" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>':'<span class="dot" style="background:'+c+'"></span>';
  return L.divIcon({className:'veh'+(v.data.vehicle_id===selectedId?' sel':'')+(moving?' arrow':''),html:shape+'<span class="plate">'+esc(v.data.plate)+'</span>',iconSize:[30,30],iconAnchor:[15,15],popupAnchor:[0,-14]});
}
function tipFor(p){return '<b>'+esc(p.plate)+'</b> · '+stateWord(p.state)+(num(p.speed_kmh)&&p.state==='moving'?' · '+Math.round(p.speed_kmh)+' '+T.kmh:'')+(p.driver_name?'<br>'+esc(p.driver_name):'')}
// A vehicle moves to its new place over a second and a half instead of jumping there. A long jump (a new trip elsewhere) is not animated.
function glide(v,from,to,metres){
  if(v.frame){cancelAnimationFrame(v.frame);v.frame=null}
  if(metres<1||metres>2000||!window.requestAnimationFrame){v.marker.setLatLng(to);return}
  var start=null;
  function step(now){if(start===null)start=now;var k=Math.min(1,(now-start)/1500);v.marker.setLatLng([from[0]+(to[0]-from[0])*k,from[1]+(to[1]-from[1])*k]);v.frame=k<1?requestAnimationFrame(step):null}
  v.frame=requestAnimationFrame(step);
}
// Zoomed out, vehicles that would sit on top of each other (the same 64-pixel square) are shown as one bubble with their number;
// the small green number is how many of them are moving. The selected vehicle is never hidden in a bubble.
function layout(){
  clusterLayer.clearLayers();layoutEvents();
  var z=map.getZoom(),ids=Object.keys(vehicles),cells={},grouping=z<13;
  document.body.classList.toggle('labels',alwaysLabels||z>=14);
  ids.forEach(function(id){var v=vehicles[id];v.cell=null;
    if(grouping&&v.data.vehicle_id!==selectedId){var pt=map.project(v.at,z);v.cell=Math.floor(pt.x/64)+':'+Math.floor(pt.y/64);(cells[v.cell]=cells[v.cell]||[]).push(v)}});
  ids.forEach(function(id){var v=vehicles[id],grouped=v.cell!==null&&cells[v.cell].length>1;
    if(grouped){if(map.hasLayer(v.marker))map.removeLayer(v.marker)}else if(!map.hasLayer(v.marker))v.marker.addTo(map)});
  Object.keys(cells).forEach(function(k){var group=cells[k];if(group.length<2)return;
    var lat=0,lng=0,moving=0;group.forEach(function(v){lat+=v.at[0];lng+=v.at[1];if(v.data.state==='moving')moving++});
    var size=group.length>=10?48:40;
    var bubble=L.marker([lat/group.length,lng/group.length],{keyboard:false,icon:L.divIcon({className:'cluster',html:'<b>'+group.length+'</b>'+(moving?'<i>'+moving+'</i>':''),iconSize:[size,size],iconAnchor:[size/2,size/2]})});
    bubble.bindTooltip(group.length+' '+T.vehicles);
    bubble.on('click',function(){map.fitBounds(L.latLngBounds(group.map(function(v){return v.at})).pad(.4),{maxZoom:16})});
    clusterLayer.addLayer(bubble)});
}
// Fit the view to the vehicles; a page without vehicles (Historical) is fitted to what it shows: the route, the events, the area.
function fitAll(){var pts=Object.keys(vehicles).map(function(id){return vehicles[id].at});
  if(!pts.length){pts=lastTrail.slice();eventItems.forEach(function(e){pts.push([e.latitude,e.longitude])});areaLayer.eachLayer(function(l){if(l.getBounds){var b=l.getBounds();pts.push(b.getSouthWest(),b.getNorthEast())}})}
  if(pts.length)map.fitBounds(L.latLngBounds(pts).pad(.2),{maxZoom:pts.length>1?16:15})}
function drawStops(stops){
  var key=stops.map(function(s){return s.n+':'+s.latitude+','+s.longitude}).join('|');if(key===stopKey)return;stopKey=key;stopLayer.clearLayers();
  stops.forEach(function(s){if(!num(s.latitude)||!num(s.longitude))return;
    stopLayer.addLayer(L.marker([s.latitude,s.longitude],{keyboard:false,zIndexOffset:200,icon:L.divIcon({className:'',html:'<div class="stop'+(s.parked?'':' idle')+'">'+esc(s.n)+'</div>',iconSize:[28,28],iconAnchor:[14,14]})}).bindTooltip(esc(s.label)))});
}
function drawArea(area){
  var key=area&&num(area.latitude)&&num(area.longitude)&&num(area.radius_m)?area.latitude+','+area.longitude+','+area.radius_m:'';if(key===areaKey)return;areaKey=key;areaLayer.clearLayers();
  if(key)areaLayer.addLayer(L.circle([area.latitude,area.longitude],{radius:area.radius_m,color:'#2563eb',weight:2,dashArray:'6 5',fillColor:'#2563eb',fillOpacity:.1,interactive:false}));
}
function drawZones(zones){
  zoneLayer.clearLayers();
  zones.forEach(function(z){if(!num(z.latitude)||!num(z.longitude))return;
    var color=z.mode==='restricted'?'#e65d50':'#20a78f',center=[z.latitude,z.longitude];
    var shape=(z.shape&&z.shape!=='circle'&&Array.isArray(z.polygon_points)&&z.polygon_points.length>=3)?L.polygon(z.polygon_points,{color:color,weight:2,fillOpacity:.08}):L.circle(center,{radius:z.radius_m,color:color,weight:2,fillOpacity:.08});
    zoneLayer.addLayer(shape.bindPopup('<b>'+esc(z.name)+'</b>'+(num(z.speed_limit_kmh)?'<br>'+Math.round(z.speed_limit_kmh)+' km/h':'')));
    zoneLayer.addLayer(L.marker(center,{interactive:false,keyboard:false,icon:L.divIcon({className:'',html:'<span class="zone-name">'+esc(z.name)+'</span>'})}))});
}
// An event is drawn as the mark of its kind (a stop sign for braking, a triangle for acceleration ...; eventMarks.ts). Zoomed out,
// events that would sit on top of each other become one disc split in the colours of their kinds, with their number in the middle.
function markIcon(e){var m=M[e.mark]||M.other,size=e.severe?m.severeSize:m.size;
  return L.divIcon({className:'ev'+(e.faded?' faded':''),html:e.severe?m.severe:m.normal,iconSize:[size,size],iconAnchor:[size/2,size/2],popupAnchor:[0,-size/2]})}
function eventPopup(e){return '<b>'+esc(e.label)+'</b>'+(e.detail?'<br>'+esc(e.detail):'')+'<br>'+esc(fmtDate(e.recorded_at))}
function drawEvents(events){eventItems=events.filter(function(e){return num(e.latitude)&&num(e.longitude)});layoutEvents()}
function layoutEvents(){
  eventLayer.clearLayers();
  var z=map.getZoom(),cells={},order=[];
  eventItems.forEach(function(e){var key='one:'+order.length;
    if(z<15){var pt=map.project([e.latitude,e.longitude],z);key=Math.floor(pt.x/46)+':'+Math.floor(pt.y/46)}
    if(!cells[key]){cells[key]=[];order.push(key)}cells[key].push(e)});
  order.forEach(function(key){var group=cells[key];
    if(group.length===1){var e=group[0];eventLayer.addLayer(L.marker([e.latitude,e.longitude],{keyboard:false,zIndexOffset:300,icon:markIcon(e)}).bindPopup(eventPopup(e)));return}
    var lat=0,lng=0,by={},kinds=[];group.forEach(function(e){lat+=e.latitude;lng+=e.longitude;if(!by[e.mark]){by[e.mark]=0;kinds.push(e.mark)}by[e.mark]++});
    var from=0,parts=kinds.map(function(k){var to=from+by[k]/group.length*100,part=(M[k]||M.other).color+' '+from.toFixed(1)+'% '+to.toFixed(1)+'%';from=to;return part});
    var size=group.length>=10?40:34;
    var bubble=L.marker([lat/group.length,lng/group.length],{keyboard:false,zIndexOffset:300,icon:L.divIcon({className:'',html:'<div class="evb" style="width:'+size+'px;height:'+size+'px;background:conic-gradient('+parts.join(',')+')"><b>'+group.length+'</b></div>',iconSize:[size,size],iconAnchor:[size/2,size/2]})});
    bubble.on('click',function(){map.fitBounds(L.latLngBounds(group.map(function(e){return [e.latitude,e.longitude]})).pad(.5),{maxZoom:17})});
    eventLayer.addLayer(bubble)});
}
// The selected vehicle's trip behind it: a white line with the route on top, coloured by the speed at each stretch, the place the
// trip started and a pin for each event. Redrawn only when the trip or its number of points changes.
function band(kmh){return !num(kmh)||kmh<40?'#38bdf8':kmh<80?'#22a565':kmh<120?'#f59e0b':'#e11d48'}
function drawTrail(trail){
  var pts=trail&&Array.isArray(trail.points)?trail.points.filter(function(p){return num(p[0])&&num(p[1])}):[];
  var key=pts.length?trail.tripId+':'+pts.length+':'+(trail.events||[]).length+':'+(trail.stretches||[]).length:'';
  if(key===trailKey)return;trailKey=key;trailLayer.clearLayers();document.body.classList.toggle('has-trail',pts.length>1);
  lastTrail=pts.map(function(p){return [p[0],p[1]]});
  if(pts.length<2)return;
  trailLayer.addLayer(L.polyline(pts.map(function(p){return [p[0],p[1]]}),{color:'#fff',weight:8,opacity:.9,interactive:false}));
  var run=[[pts[0][0],pts[0][1]]],colour=band(pts[1][2]);
  for(var i=1;i<pts.length;i++){var c=band(pts[i][2]);
    if(c!==colour){trailLayer.addLayer(L.polyline(run,{color:colour,weight:4,opacity:1,interactive:false}));run=[[pts[i-1][0],pts[i-1][1]]];colour=c}
    run.push([pts[i][0],pts[i][1]])}
  trailLayer.addLayer(L.polyline(run,{color:colour,weight:4,opacity:1,interactive:false}));
  trailLayer.addLayer(L.circleMarker([pts[0][0],pts[0][1]],{radius:6,color:'#fff',weight:2,fillColor:'#10283d',fillOpacity:1}).bindTooltip(T.start));
  // Speeding: the piece of road, wide and orange (dark red when excessive) under the route, with its top speed written on it.
  (trail.stretches||[]).forEach(function(st){if(!Array.isArray(st.path)||st.path.length<2)return;var colour=st.severe?'#b91c1c':'#ea580c';
    trailLayer.addLayer(L.polyline(st.path,{color:colour,weight:14,opacity:.5,lineCap:'round'}).bindTooltip(T.speeding+' · '+Math.round(st.top)+' '+T.kmh,{sticky:true}));
    var mid=st.path[Math.floor(st.path.length/2)];
    trailLayer.addLayer(L.marker(mid,{interactive:false,keyboard:false,zIndexOffset:250,icon:L.divIcon({className:'',html:'<span class="spd'+(st.severe?' severe':'')+'">'+Math.round(st.top)+'</span>',iconSize:[30,22],iconAnchor:[15,11]})}))});
  (trail.events||[]).forEach(function(e){if(!num(e.latitude)||!num(e.longitude))return;
    trailLayer.addLayer(L.marker([e.latitude,e.longitude],{keyboard:false,zIndexOffset:350,icon:markIcon(e)}).bindPopup(eventPopup(e)))});
}
function apply(d){
  var before=selectedId,seen={};selectedId=num(d.selectedId)?d.selectedId:null;
  document.body.classList.toggle('no-vehicles',!(d.positions||[]).length);   // a page without vehicles (Historical) has no use for the status legend
  (d.positions||[]).forEach(function(p){
    if(!num(p.latitude)||!num(p.longitude))return;
    var id=p.vehicle_id,to=[p.latitude,p.longitude],v=vehicles[id];seen[id]=true;
    if(!v){
      v=vehicles[id]={data:p,heading:null,at:to,frame:null,cell:null,marker:null};
      v.marker=L.marker(to,{keyboard:false,riseOnHover:true});
      v.marker.on('click',function(){try{parent.postMessage({type:'nq-live-select',id:id},'*')}catch(e){}});
    }else{
      var from=v.at,metres=map.distance(from,to);
      if(metres>6)v.heading=bearing(from,to);   // direction of travel, from where it was at the previous update
      v.data=p;v.at=to;glide(v,from,to,metres);
    }
    v.marker.setIcon(iconFor(v));v.marker.setZIndexOffset(id===selectedId?1000:p.state==='moving'?500:0);v.marker.unbindTooltip();v.marker.bindTooltip(tipFor(p),{direction:'top',offset:[0,-12]});
  });
  Object.keys(vehicles).forEach(function(id){if(seen[id])return;var v=vehicles[id];if(v.frame)cancelAnimationFrame(v.frame);map.removeLayer(v.marker);delete vehicles[id]});
  drawZones(d.zones||[]);drawEvents(d.events||[]);drawTrail(d.trail||null);drawStops(d.stops||[]);drawArea(d.area||null);following=Boolean(d.follow);
  setBase(d.base);alwaysLabels=Boolean(d.labels);picking=Boolean(d.picking);document.body.classList.toggle('picking',picking);
  // The point "nearest vehicles" are measured from.
  var pk=Array.isArray(d.pin)&&num(d.pin[0])&&num(d.pin[1])?d.pin[0]+','+d.pin[1]:'';
  if(pk!==pinKey){pinKey=pk;if(pinMarker){map.removeLayer(pinMarker);pinMarker=null}
    if(pk){pinMarker=L.marker(d.pin,{interactive:true,keyboard:false,zIndexOffset:900,icon:L.divIcon({className:'',html:'<div class="pin"></div>',iconSize:[24,24],iconAnchor:[12,24]})}).bindTooltip(T.pin).addTo(map)}}
  var refit=!fitted||d.fitKey!==fitKey;fitKey=d.fitKey;
  if(refit&&(Object.keys(vehicles).length||lastTrail.length||eventItems.length||areaKey)){fitted=true;if(selectedId===null||!vehicles[selectedId])fitAll()}
  else if(!fitted&&(d.zones||[]).length&&num(d.zones[0].latitude)){map.setView([d.zones[0].latitude,d.zones[0].longitude],12)}
  layout();
  // An event chosen in the page's list: the map goes there once.
  if(d.focus&&d.focus.key!==focusKey&&num(d.focus.latitude)&&num(d.focus.longitude)){focusKey=d.focus.key;map.setView([d.focus.latitude,d.focus.longitude],Math.max(map.getZoom(),16));layout();return}
  if(!d.focus)focusKey='';
  if(selectedId!==null&&vehicles[selectedId]){var chosen=vehicles[selectedId];
    if(selectedId!==before||refit){map.setView(chosen.at,Math.max(map.getZoom(),15));layout()}
    else if(following)map.panTo(chosen.at,{animate:true,duration:1.2});   // follow: the vehicle stays in the middle
  }
}
map.on('zoomend',layout);
// Moving the map by hand ends "follow": the page is told, so its button shows it.
map.on('dragstart',function(){if(following){following=false;try{parent.postMessage({type:'nq-live-follow-off'},'*')}catch(e){}}});
document.getElementById('fit').addEventListener('click',fitAll);
// "Nearest": a click on the map tells the page the point.
map.on('click',function(e){if(picking){try{parent.postMessage({type:'nq-live-point',latitude:e.latlng.lat,longitude:e.latlng.lng},'*')}catch(x){}}});
// The replayed vehicle: a blue arrow of its own, moved by small messages while the rest of the map stays as it is.
function replay(d){
  if(!d||!d.at||!num(d.at[0])||!num(d.at[1])){if(ghost){map.removeLayer(ghost);ghost=null}ghostSeen=false;return}
  var html=num(d.heading)?'<svg width="30" height="30" viewBox="0 0 30 30" style="transform:rotate('+Math.round(d.heading)+'deg)"><path d="M15 3 L24 25 L15 20 L6 25 Z" fill="#2563eb" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>':'<span class="dot"></span>';
  var icon=L.divIcon({className:'ghost',html:html,iconSize:[30,30],iconAnchor:[15,15]});
  if(!ghost){ghost=L.marker(d.at,{interactive:false,keyboard:false,zIndexOffset:2000,icon:icon}).bindTooltip(T.replay).addTo(map)}else{ghost.setLatLng(d.at);ghost.setIcon(icon)}
  if(!ghostSeen){ghostSeen=true;map.setView(d.at,Math.max(map.getZoom(),15))}else if(!map.getBounds().pad(-.15).contains(d.at))map.panTo(d.at,{animate:true,duration:.5});
}
window.addEventListener('message',function(e){if(e.source!==parent)return;var d=e.data;if(d&&d.type==='nq-live')apply(d);else if(d&&d.type==='nq-live-replay')replay(d)});
if(INITIAL)apply(INITIAL);
if(REPLAY)replay(REPLAY);
try{parent.postMessage({type:'nq-live-ready'},'*')}catch(e){}
})();
</script></body></html>`;
}

export default function LiveFleetMap({lang,onSelect,onFollowOff,onPoint,replay=null,...data}:MapProps){
  const frame = useRef<HTMLIFrameElement>(null);
  const ready = useRef(false);
  const select = useRef(onSelect); select.current = onSelect;
  const followOff = useRef(onFollowOff); followOff.current = onFollowOff;
  const point = useRef(onPoint); point.current = onPoint;
  const replayNow = useRef(replay); replayNow.current = replay;
  const html = useMemo(()=>buildLiveMapHtml({lang}),[lang]);
  const {positions,zones,events,selectedVehicleId,showActive,showPassive,showZones,limitEventsToPositions,fitKey,trail,follow,base,labels,picking,pin,focus,hiddenMarks,stops,area} = data;
  const payload = useMemo(()=>liveMapPayload({positions,zones,events,selectedVehicleId,showActive,showPassive,showZones,limitEventsToPositions,fitKey,trail,follow,base,labels,picking,pin,focus,hiddenMarks,stops,area}),
    [positions,zones,events,selectedVehicleId,showActive,showPassive,showZones,limitEventsToPositions,fitKey,trail,follow,base,labels,picking,pin,focus,hiddenMarks,stops,area]);
  const replayMessage = (r:LiveReplayPoint)=>({type:'nq-live-replay',at:r?[r.latitude,r.longitude]:null,heading:r?r.heading:null});
  const latest = useRef(payload); latest.current = payload;
  // A new frame (the language changed) says "ready" again and then gets everything.
  useEffect(()=>{ready.current=false;},[html]);
  useEffect(()=>{
    const onMessage=(e:MessageEvent)=>{
      if(!frame.current||e.source!==frame.current.contentWindow)return;   // only this map's own frame is listened to
      const d=e.data as {type?:string;id?:unknown;latitude?:unknown;longitude?:unknown}|null;
      if(d?.type==='nq-live-ready'){ready.current=true;frame.current.contentWindow?.postMessage(latest.current,'*');if(replayNow.current)frame.current.contentWindow?.postMessage(replayMessage(replayNow.current),'*');}
      else if(d?.type==='nq-live-select'&&typeof d.id==='number')select.current?.(d.id);
      else if(d?.type==='nq-live-follow-off')followOff.current?.();
      else if(d?.type==='nq-live-point'&&typeof d.latitude==='number'&&typeof d.longitude==='number')point.current?.(d.latitude,d.longitude);
    };
    window.addEventListener('message',onMessage);
    return ()=>window.removeEventListener('message',onMessage);
  },[]);
  useEffect(()=>{if(ready.current)frame.current?.contentWindow?.postMessage(payload,'*');},[payload]);
  useEffect(()=>{if(ready.current)frame.current?.contentWindow?.postMessage(replayMessage(replay),'*');},[replay]);
  return <iframe ref={frame} className="nq-lt-map-frame" title={lang==='en'?'Live fleet map':'خريطة الأسطول المباشرة'} srcDoc={html} sandbox="allow-scripts"/>;
}
