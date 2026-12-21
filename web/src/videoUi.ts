// Video Gallery and Live Video (21 December 2026): the plain wording and arithmetic of the two pages, kept apart from the screen so
// it is tested on its own (web/tests/video.test.ts). No imports on purpose. The server: backend/app/features/vehicle_videos.py; the
// numbers here (15 days, 10 to 180 seconds, 5 minutes live) are shown as the server sends them, these are only the fallbacks.
export type Lang = 'en'|'ar';
export type Camera = 'road'|'cabin';
export type CameraVehicle = {vehicle_id:number;plate_number:string;make_model?:string|null;vendor:string;model:string;cameras:Camera[];
  last_seen_at:string|null;online:boolean;record_source:'tracker'|'dashcam'|'phone';privacy:boolean};
export type CameraList = {storage_ready:boolean;keep_days:number;request_seconds:[number,number];request_back_days:number;live_max_seconds:number;vehicles:CameraVehicle[]};
export type Video = {id:number;vehicle_id:number;camera:Camera;kind:'event'|'requested';event_type:string|null;started_at:string;ended_at:string;seconds:number;
  status:'requested'|'sent'|'ready'|'failed';failure:string|null;requested_at:string|null;requested_by_name:string|null;received_at:string|null;
  delete_after:string|null;size_bytes:number|null};
export type LiveSession = {id:number;vehicle_id:number;camera:Camera;status:'requested'|'live'|'ended';end_reason:string|null;codecs:string|null;
  seconds_left:number|null;stream_path:string|null};

export const CAMERAS:Camera[] = ['road','cabin'];
export const KEEP_DAYS = 15;
export const REQUEST_LENGTHS = [10,30,60,120,180];

const pick = (lang:Lang,en:string,ar:string)=>lang==='en'?en:ar;

export function cameraLabel(camera:string,lang:Lang):string{
  return camera==='cabin'?pick(lang,'Cabin camera','كاميرا المقصورة'):pick(lang,'Road camera','كاميرا الطريق');
}

const EVENTS:Record<string,[string,string]> = {
  harsh_braking:['Harsh braking','فرملة حادة'], harsh_acceleration:['Harsh acceleration','تسارع حاد'], harsh_cornering:['Harsh cornering','انعطاف حاد'],
  speeding:['Speeding','تجاوز السرعة'], collision:['Possible collision','اصطدام محتمل'], sos:['SOS button','زر الاستغاثة'],
  fatigue:['Driver fatigue','إرهاق السائق'], distraction:['Driver distraction','تشتت السائق'], phone_use:['Phone use','استخدام الهاتف'],
  smoking:['Smoking','تدخين'], seatbelt:['No seat belt','بدون حزام الأمان'], forward_collision:['Forward collision warning','تحذير اصطدام أمامي'],
  lane_departure:['Lane departure','الخروج عن المسار'], tailgating:['Following too closely','مسافة أمان قصيرة'], camera_covered:['Camera covered','الكاميرا محجوبة'],
  vibration:['Vibration while parked','اهتزاز أثناء الوقوف'],
};

/** What a video is: the event the camera saw, or a time a manager asked for. An event name the page does not know is shown as sent. */
export function videoTitle(video:{kind:string;event_type:string|null},lang:Lang):string{
  if(video.kind==='requested')return pick(lang,'Asked by time','طلب بالوقت');
  const known=EVENTS[video.event_type||''];
  if(known)return pick(lang,known[0],known[1]);
  const raw=(video.event_type||'').replaceAll('_',' ').trim();
  return raw&&raw!=='event'?raw.replace(/^./,c=>c.toUpperCase()):pick(lang,'Event','حدث');
}

const FAILURES:Record<string,[string,string]> = {
  no_answer:['The camera did not answer within a day','لم تستجب الكاميرا خلال يوم'],
  not_recorded:['The camera has no recording of that time','لا يوجد تسجيل لهذا الوقت في الكاميرا'],
};

/** The state of a video in words, and whether it can be played. */
export function videoState(video:{status:string;failure:string|null},online:boolean,lang:Lang):{text:string;tone:'ok'|'wait'|'bad';playable:boolean}{
  if(video.status==='ready')return {text:pick(lang,'Ready','جاهز'),tone:'ok',playable:true};
  if(video.status==='failed'){const why=FAILURES[video.failure||''];
    return {text:why?pick(lang,why[0],why[1]):pick(lang,'The camera could not send it','تعذر على الكاميرا إرساله'),tone:'bad',playable:false};}
  if(video.status==='sent')return {text:pick(lang,'The camera is sending it','الكاميرا ترسله الآن'),tone:'wait',playable:false};
  return {text:online?pick(lang,'Waiting for the camera','بانتظار الكاميرا'):pick(lang,'Waiting: the camera is not connected now','بالانتظار: الكاميرا غير متصلة الآن'),tone:'wait',playable:false};
}

/** Whole days until a stored video is deleted (0 = today). */
export function daysLeft(deleteAfter:string|null,now:number):number|null{
  const at=deleteAfter?Date.parse(deleteAfter):NaN;
  return Number.isFinite(at)?Math.max(0,Math.floor((at-now)/86400000)):null;
}

export function deletedIn(deleteAfter:string|null,now:number,lang:Lang):string{
  const days=daysLeft(deleteAfter,now);
  if(days===null)return '';
  if(days===0)return pick(lang,'Deleted today','يُحذف اليوم');
  return pick(lang,`Deleted in ${days} ${days===1?'day':'days'}`,`يُحذف بعد ${days} يوم`);
}

export function sizeText(bytes:number|null):string{
  if(!bytes||bytes<0)return '';
  return bytes>=1048576?`${(bytes/1048576).toFixed(1)} MB`:`${Math.max(1,Math.round(bytes/1024))} KB`;
}

export function lengthText(seconds:number,lang:Lang):string{
  const m=Math.floor(seconds/60), s=seconds%60;
  if(m===0)return pick(lang,`${s} s`,`${s} ث`);
  return s===0?pick(lang,`${m} min`,`${m} د`):pick(lang,`${m} min ${s} s`,`${m} د ${s} ث`);
}

/** A Riyadh day and time of day ("2026-12-21", "14:35") as the instant the server is asked for, or null when they are not a time. */
export function riyadhInstant(day:string,time:string):string|null{
  if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!/^\d{2}:\d{2}(:\d{2})?$/.test(time))return null;
  const at=Date.parse(`${day}T${time.length===5?time+':00':time}+03:00`);
  return Number.isFinite(at)?new Date(at).toISOString():null;
}

/** Why a request cannot be sent, or '' when it can. The server checks the same things again. */
export function requestProblem(input:{vehicleId:string;cameras:string[];day:string;time:string;seconds:number},limits:{request_seconds:[number,number];request_back_days:number},now:number,lang:Lang):string{
  if(!input.vehicleId)return pick(lang,'Choose a vehicle.','اختر مركبة.');
  if(input.cameras.length===0)return pick(lang,'Choose the road camera, the cabin camera or both.','اختر كاميرا الطريق أو كاميرا المقصورة أو كلتيهما.');
  const start=riyadhInstant(input.day,input.time);
  if(!start)return pick(lang,'Choose the day and the time.','اختر اليوم والوقت.');
  const [least,most]=limits.request_seconds;
  if(!(input.seconds>=least&&input.seconds<=most))return pick(lang,`Ask for ${least} to ${most} seconds at a time.`,`اطلب من ${least} إلى ${most} ثانية في المرة.`);
  const from=Date.parse(start);
  if(from+input.seconds*1000>now)return pick(lang,'That time has not passed yet.','هذا الوقت لم يمضِ بعد.');
  if(from<now-limits.request_back_days*86400000)return pick(lang,`The camera does not keep recordings older than ${limits.request_back_days} days.`,`لا تحتفظ الكاميرا بتسجيلات أقدم من ${limits.request_back_days} يوماً.`);
  return '';
}

/** The first and last instant of a range of Riyadh days, or null when the range is not one to ask for. */
export function dayRange(from:string,to:string,maxDays=92):{start:string;end:string}|null{
  const a=Date.parse(`${from}T00:00:00+03:00`), b=Date.parse(`${to}T23:59:59+03:00`);
  if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a||b-a>maxDays*86400000)return null;
  return {start:new Date(a).toISOString(),end:new Date(b).toISOString()};
}

/** The videos of one moment side by side: road and cabin of the same event or request are one card. */
export function grouped(videos:Video[]):Video[][]{
  const groups=new Map<string,Video[]>();
  for(const video of videos){
    const key=`${video.vehicle_id}|${video.kind}|${video.event_type||''}|${video.started_at}|${video.ended_at}`;
    groups.set(key,[...(groups.get(key)||[]),video]);
  }
  return [...groups.values()].map(group=>group.sort((a,b)=>CAMERAS.indexOf(a.camera)-CAMERAS.indexOf(b.camera)));
}

export function counts(videos:Video[]):{ready:number;waiting:number;failed:number}{
  return {ready:videos.filter(v=>v.status==='ready').length,waiting:videos.filter(v=>v.status==='requested'||v.status==='sent').length,
    failed:videos.filter(v=>v.status==='failed').length};
}

export function sourceText(source:string,lang:Lang):string{
  if(source==='tracker')return pick(lang,'Trips and mileage: from the tracker. The camera gives video only.','الرحلات والمسافة: من جهاز التتبع. الكاميرا للفيديو فقط.');
  if(source==='dashcam')return pick(lang,'Trips and mileage: from this dashcam.','الرحلات والمسافة: من هذه الكاميرا.');
  return pick(lang,'Trips and mileage: from the driver\u2019s phone until the camera reports.','الرحلات والمسافة: من هاتف السائق إلى أن ترسل الكاميرا.');
}

const ENDS:Record<string,[string,string]> = {
  stopped:['Live video stopped.','تم إيقاف البث المباشر.'],
  time_limit:['The viewing time is over. Start again to continue.','انتهت مدة المشاهدة. ابدأ من جديد للمتابعة.'],
  not_watched:['Live video ended because the page was closed.','انتهى البث لأن الصفحة أُغلقت.'],
  no_answer:['The camera did not answer. It may be switched off, out of coverage, or not connected to Nuqati yet.','لم تستجب الكاميرا. قد تكون مطفأة أو خارج التغطية أو غير متصلة بنقاطي بعد.'],
  camera_ended:['The camera stopped sending.','توقفت الكاميرا عن الإرسال.'],
  replaced:['Another viewing replaced this one.','حلّت مشاهدة أخرى محل هذه.'],
};

export function liveEndText(reason:string|null,lang:Lang):string{
  const known=ENDS[reason||''];
  return known?pick(lang,known[0],known[1]):pick(lang,'Live video ended.','انتهى البث المباشر.');
}

/** What the browser's player is asked to play: the stream is a fragmented MP4 with the codecs the camera service reported. */
export function liveMime(codecs:string|null):string{
  const clean=(codecs||'').split(',').map(c=>c.trim()).filter(c=>/^[A-Za-z0-9.]+$/.test(c));
  return `video/mp4; codecs="${(clean.length?clean:['avc1.42e01e']).join(', ')}"`;
}

export function clock(seconds:number):string{
  const s=Math.max(0,Math.round(seconds));
  return `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`;
}

/** Where the player should be: close to the newest picture. Returns the time to jump to, or null to leave it. */
export function liveSeek(current:number,bufferedStart:number,bufferedEnd:number):number|null{
  if(current<bufferedStart)return bufferedStart;
  if(bufferedEnd-current>6)return Math.max(bufferedStart,bufferedEnd-1.5);
  return null;
}
