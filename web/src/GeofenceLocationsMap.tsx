import {useEffect,useRef} from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {zoneColour} from './geofenceZonesUi';
import {dragRectangle,insertAfter,midpoints,movePoint,radiusFrom,radiusHandle,rectangleCorners,removePoint} from './geofenceEditUi';

type Point=[number,number];
type Zone={id:string;name:string;latitude:number;longitude:number;radius_m:number;mode:string;kind?:string|null;shape?:'circle'|'rectangle'|'polygon';polygon_points?:number[][]|null};
type Shape='circle'|'rectangle'|'polygon';
// December 2026: the drawn shape is edited on the map. A circle has a centre to drag and a handle on its edge to drag for the radius;
// a rectangle or polygon has corners to drag, a "+" between two corners adds one, a right-click (long press) on a corner removes it.
// While a zone is being edited (hiddenId) its saved outline is not drawn, only the shape being changed.
type Props={zones:Zone[];focusedId:string|null;latitude:number|null;longitude:number|null;radius:number;language:'en'|'ar';onSelect:(lat:number,lng:number)=>void;onZoneClick:(id:string)=>void;draftShape?:Shape;draftPoints?:Point[];onDraftPoint?:(lat:number,lng:number)=>void;
 onRadius?:(metres:number)=>void;onDraftPoints?:(points:Point[])=>void;hiddenId?:string|null};
const handleIcon=(kind:'centre'|'edge'|'corner'|'add')=>L.divIcon({className:'nq-geo-handle is-'+kind,html:kind==='add'?'+':'',iconSize:kind==='add'?[16,16]:[14,14]});
export default function GeofenceLocationsMap({zones,focusedId,latitude,longitude,radius,language,onSelect,onZoneClick,draftShape='circle',draftPoints=[],onDraftPoint,onRadius,onDraftPoints,hiddenId=null}:Props){
 const host=useRef<HTMLDivElement>(null),map=useRef<L.Map|null>(null),layer=useRef<L.LayerGroup|null>(null),fitted=useRef(false);
 const onSelectRef=useRef(onSelect),zoneRef=useRef(onZoneClick),draftRef=useRef(onDraftPoint),shapeRef=useRef(draftShape);
 onSelectRef.current=onSelect;zoneRef.current=onZoneClick;draftRef.current=onDraftPoint;shapeRef.current=draftShape;
 const radiusRef=useRef(onRadius),pointsRef=useRef(onDraftPoints);radiusRef.current=onRadius;pointsRef.current=onDraftPoints;
 useEffect(()=>{if(!host.current)return;const instance=L.map(host.current,{scrollWheelZoom:true}).setView([26.42,50.09],10);map.current=instance;
 L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap contributors'}).addTo(instance);
 layer.current=L.layerGroup().addTo(instance);
 instance.on('click',(e:L.LeafletMouseEvent)=>{
  if(shapeRef.current==='circle')onSelectRef.current(e.latlng.lat,e.latlng.lng);
  else draftRef.current?.(e.latlng.lat,e.latlng.lng);
 });
 const timeout=window.setTimeout(()=>instance.invalidateSize(),180);
 return()=>{window.clearTimeout(timeout);instance.remove();map.current=null;layer.current=null};},[]);
 useEffect(()=>{const m=map.current,l=layer.current;if(!m||!l)return;l.clearLayers();const bounds:L.LatLngExpression[]=[];
 for(const z of zones){if(z.id===hiddenId)continue;const color=zoneColour(z);/* the colour is the zone's type; a restricted zone has a broken outline */const dashArray=z.mode==='restricted'?'8 5':undefined;const center:L.LatLngExpression=[z.latitude,z.longitude];
  const polygon=(z.shape&&z.shape!=='circle'&&z.polygon_points&&z.polygon_points.length>=3)?z.polygon_points as Point[]:null;
  const shape=polygon?L.polygon(polygon,{color,dashArray,weight:z.id===focusedId?4:2,fillOpacity:.13}):L.circle(center,{radius:z.radius_m,color,dashArray,weight:z.id===focusedId?4:2,fillOpacity:.13});
  shape.addTo(l).on('click',(e:L.LeafletMouseEvent)=>{L.DomEvent.stopPropagation(e);zoneRef.current(z.id)});
  const label=L.marker(center,{icon:L.divIcon({className:'nuqati-zone-label',html:'<span></span>',iconSize:[0,0]})}).addTo(l);
  const el=document.createElement('span');el.className='nuqati-zone-label-text';el.textContent=z.name;
  (label.getElement()?.firstElementChild as HTMLElement|null)?.replaceWith(el);
  label.on('click',(e:L.LeafletMouseEvent)=>{L.DomEvent.stopPropagation(e);zoneRef.current(z.id)});
  if(polygon)bounds.push(...polygon);else bounds.push(center);
 }
 const editable=!!onRadius||!!onDraftPoints;
 const hasDraft=(draftShape==='circle'&&latitude!==null&&longitude!==null)||(draftShape!=='circle'&&draftPoints.length>0);
 if(draftShape==='circle'&&latitude!==null&&longitude!==null){
  const centre:Point=[latitude,longitude];
  const circle=L.circle(centre,{radius,color:'#b4e95b',weight:2,fillOpacity:.16,dashArray:'5 4'}).addTo(l);bounds.push(centre);
  if(editable){
   const edge=L.marker(radiusHandle(centre,radius),{draggable:true,icon:handleIcon('edge'),title:language==='en'?'Drag to resize':'اسحب لتغيير الحجم'}).addTo(l);
   const mid=L.marker(centre,{draggable:true,icon:handleIcon('centre'),title:language==='en'?'Drag to move':'اسحب للنقل'}).addTo(l);
   // while dragging only the drawing moves; the form gets the new values when the handle is let go
   mid.on('drag',()=>{const p=mid.getLatLng();circle.setLatLng(p);edge.setLatLng(radiusHandle([p.lat,p.lng],circle.getRadius()));});
   mid.on('dragend',()=>{const p=mid.getLatLng();onSelectRef.current(Number(p.lat.toFixed(6)),Number(p.lng.toFixed(6)));});
   edge.on('drag',()=>{const p=edge.getLatLng();circle.setRadius(radiusFrom(centre,[p.lat,p.lng]));});
   edge.on('dragend',()=>{const p=edge.getLatLng();radiusRef.current?.(radiusFrom(centre,[p.lat,p.lng]));});
  }
 }
 if(draftShape!=='circle'){
  const points=draftShape==='rectangle'?rectangleCorners(draftPoints):draftPoints;
  const outline=points.length>=3?L.polygon(points,{color:'#b4e95b',weight:2,fillOpacity:.14,dashArray:'5 4'}).addTo(l):points.length>=2?L.polyline(points,{color:'#b4e95b',weight:2,dashArray:'5 4'}).addTo(l):null;
  points.forEach((point,index)=>{
   bounds.push(point);
   if(!editable){L.circleMarker(point,{radius:5,color:'#b4e95b',fillOpacity:1}).addTo(l).bindTooltip(String(index+1));return;}
   const corner=L.marker(point,{draggable:true,icon:handleIcon('corner'),title:language==='en'?'Drag to change · right-click to remove':'اسحب للتغيير · زر أيمن للحذف'}).addTo(l);
   corner.on('drag',()=>{if(!outline)return;const p=corner.getLatLng();const to:Point=[p.lat,p.lng];
    const next=draftShape==='rectangle'?rectangleCorners(dragRectangle(draftPoints,index,to)):movePoint(points,index,to);(outline as L.Polyline).setLatLngs(next);});
   corner.on('dragend',()=>{const p=corner.getLatLng();const to:Point=[Number(p.lat.toFixed(6)),Number(p.lng.toFixed(6))];
    pointsRef.current?.(draftShape==='rectangle'&&draftPoints.length>=2?dragRectangle(draftPoints,index,to):movePoint(draftPoints,index,to));});
   if(draftShape==='polygon')corner.on('contextmenu',(e:L.LeafletMouseEvent)=>{L.DomEvent.stopPropagation(e);pointsRef.current?.(removePoint(draftPoints,index));});
  });
  if(editable&&draftShape==='polygon')midpoints(draftPoints).forEach((point,index)=>{
   L.marker(point,{icon:handleIcon('add'),title:language==='en'?'Add a corner here':'أضف زاوية هنا'}).addTo(l)
    .on('click',(e:L.LeafletMouseEvent)=>{L.DomEvent.stopPropagation(e);pointsRef.current?.(insertAfter(draftPoints,index,point));});
  });
 }
 const active=zones.find(z=>z.id===focusedId);
 if(active)m.flyTo([active.latitude,active.longitude],Math.max(11,Math.min(16,Math.round(15-Math.log2(Math.max(100,active.radius_m)/200)))));
 else if(bounds.length && !(hasDraft&&fitted.current))m.fitBounds(L.latLngBounds(bounds).pad(.3),{maxZoom:15});
 fitted.current=hasDraft;   // once a shape is being drawn or changed the map stays where the user put it
 },[zones,focusedId,latitude,longitude,radius,draftShape,draftPoints,hiddenId,!!onRadius,!!onDraftPoints]);
 const editing=(!!onRadius||!!onDraftPoints)&&hasDraftNow(draftShape,latitude,draftPoints);
 const hint=editing?(draftShape==='circle'?(language==='en'?'Drag the centre to move it, the edge dot to resize':'اسحب المركز للنقل، ونقطة الحافة لتغيير الحجم'):
  draftShape==='rectangle'?(language==='en'?'Drag a corner to resize':'اسحب زاوية لتغيير الحجم'):(language==='en'?'Drag a corner · + adds one · right-click removes one':'اسحب زاوية · + يضيف زاوية · الزر الأيمن يحذفها')):
  draftShape==='circle'?(language==='en'?'Click to choose a circle center':'اضغط لتحديد مركز الدائرة'):
  draftShape==='rectangle'?(language==='en'?'Click two opposite rectangle corners':'اضغط على زاويتين متقابلتين للمستطيل'):
  (language==='en'?'Click at least 3 polygon vertices in order':'اضغط على ثلاث زوايا على الأقل للمضلع بالترتيب');
 return <div className="nuqati-geo-map-container"><div ref={host} className="nuqati-geo-leaflet" role="application" aria-label={language==='en'?'Geofence map':'خريطة المناطق الجغرافية'}/><div className="nuqati-geo-map-hint">{hint}</div></div>;
}
function hasDraftNow(shape:Shape,latitude:number|null,points:Point[]):boolean{return shape==='circle'?latitude!==null:shape==='rectangle'?points.length>=2:points.length>=3;}
