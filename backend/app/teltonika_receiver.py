"""Nuqati Teltonika TCP receiver, Codec 8 and 8E (FMC920 pilot).
Run separately: python -m app.teltonika_receiver. No HTTP/FASTAPI exposed.
"""
import asyncio, ipaddress, json, logging, os, struct
from datetime import datetime, timezone, timedelta
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .db import SessionLocal
from . import heartbeat, tracker_inputs, tracker_protocols, tracker_trips

log=logging.getLogger('nuqati.teltonika')
MAX_FRAME=128*1024
# DB calls always run outside the asyncio networking loop.
_DB_CONCURRENCY=asyncio.Semaphore(max(1,int(os.getenv('TELTONIKA_MAX_DB_CONCURRENCY','16'))))


def remote_is_allowed(peer) -> bool:
    """Optional secondary CIDR allowlist; primary protection is host bind/VPN/firewall.

    Teltonika Codec 8/8E IMEI handshake has no cryptographic device secret.
    """
    ranges=os.environ.get('TELTONIKA_ALLOWED_CIDRS','').strip()
    if not ranges:
        return True  # Compose binds to localhost unless explicitly configured.
    try:
        remote=ipaddress.ip_address(peer[0])
        return any(remote in ipaddress.ip_network(cidr.strip(),strict=False)
                   for cidr in ranges.split(',') if cidr.strip())
    except (ValueError, TypeError, IndexError):
        return False


def known_device(imei:str,vendor:str='teltonika') -> bool:
    with SessionLocal() as db:
        return bool(db.execute(text("SELECT 1 FROM telematics_devices WHERE imei=:i AND vendor=:v AND enabled=TRUE"),{'i':imei,'v':vendor}).first())


async def db_work(func,*args):
    async with _DB_CONCURRENCY:
        return await asyncio.to_thread(func,*args)


def crc16_ibm(data:bytes)->int:
    crc=0
    for b in data:
        crc^=b
        for _ in range(8):
            crc=(crc>>1)^0xA001 if crc&1 else crc>>1
    return crc&0xffff

class Reader:
    def __init__(self,b:bytes):self.b=b;self.p=0
    def read(self,n):
        if n<0 or self.p+n>len(self.b):raise ValueError('Truncated AVL packet')
        x=self.b[self.p:self.p+n];self.p+=n;return x
    def num(self,n,signed=False):return int.from_bytes(self.read(n),'big',signed=signed)

def parse_avl(payload:bytes):
    r=Reader(payload);codec=r.num(1)
    if codec not in (0x08,0x8e):raise ValueError('Unsupported codec')
    count=r.num(1)
    if count>100:raise ValueError('Too many AVL records')
    out=[];wide=codec==0x8e;id_len=2 if wide else 1
    for _ in range(count):
        timestamp_ms=r.num(8);priority=r.num(1)
        longitude=r.num(4,True)/1e7;latitude=r.num(4,True)/1e7
        altitude=r.num(2,True);angle=r.num(2);satellites=r.num(1);speed=r.num(2)
        event_id=r.num(id_len);total=r.num(id_len)
        io={};io_count=0
        for size in (1,2,4,8):
            n=r.num(id_len);io_count+=n
            if n>200:raise ValueError('Excessive IO elements')
            for __ in range(n):io[r.num(id_len)]=r.num(size)
        if wide:
            nx=r.num(2);io_count+=nx
            if nx>200:raise ValueError('Excessive variable IO elements')
            for __ in range(nx):
                key=r.num(2);length=r.num(2)
                if length>4096:raise ValueError('Oversized IO value')
                io[key]=r.read(length).hex()
        if io_count!=total:raise ValueError('IO count mismatch')
        if not (-90<=latitude<=90 and -180<=longitude<=180):raise ValueError('Invalid GPS coordinates')
        when=datetime.fromtimestamp(timestamp_ms/1000,timezone.utc)
        if when>datetime.now(timezone.utc)+timedelta(days=1):raise ValueError('Future timestamp')
        out.append(dict(recorded_at=when,latitude=latitude,longitude=longitude,speed_kmh=speed,
                 heading=angle,satellites=satellites,altitude_m=altitude,
                 ignition=bool(io[239]) if 239 in io and isinstance(io[239],int) else None,
                 raw_io=json.dumps({'event_id':event_id,'priority':priority,'io':io},separators=(',',':'))))
    if r.num(1)!=count or r.p!=len(payload):raise ValueError('AVL record count/length mismatch')
    return out

def persist(imei,points,vendor='teltonika'):
    with SessionLocal() as db:
        device=db.execute(text('SELECT id,company_id,vehicle_id,vendor,ignition_source,panic_input,panic_on FROM telematics_devices WHERE imei=:imei AND vendor=:vendor AND enabled=TRUE'),{'imei':imei,'vendor':vendor}).mappings().first()
        if not device:return False
        # Whether the engine is on in each record, by the device's setting (the tracker's own signal, a chosen input, the voltage).
        tracker_inputs.ignition_for_points(device,points)
        new_times=[];new_points=[]
        for point in points:
            # PostgreSQL idempotency: tracker retry must not duplicate data.
            saved=db.execute(text('''INSERT INTO telematics_points(device_id,company_id,vehicle_id,recorded_at,latitude,longitude,
              speed_kmh,heading,satellites,altitude_m,ignition,accuracy_source,raw_io)
              VALUES (:device_id,:company_id,:vehicle_id,:recorded_at,:latitude,:longitude,
              :speed_kmh,:heading,:satellites,:altitude_m,:ignition,:source,:raw_io)
              ON CONFLICT (device_id,recorded_at,latitude,longitude) DO NOTHING RETURNING recorded_at'''),
              {**point,'device_id':device['id'],'company_id':device['company_id'],'vehicle_id':device['vehicle_id'],'source':f'{vendor}_avl'}).first()
            if saved:new_times.append(saved[0]);new_points.append(point)
        db.execute(text('UPDATE telematics_devices SET last_seen_at=CURRENT_TIMESTAMP WHERE id=:id'),{'id':device['id']})
        db.commit()
        # The vehicle's own trips (ignition on to ignition off). The points are already saved: a failure here is logged and the
        # tracker is still answered, and the next batch or "Make trips again" in the dashboard catches up.
        if new_points:
            # the panic button wired to the tracker: one press, one SOS alert
            try:
                raised=tracker_inputs.panic_alerts(db,device,new_points)
                if raised:log.warning('Panic button pressed IMEI suffix=%s alerts=%s',imei[-4:],raised)
            except Exception:
                db.rollback();log.exception('Panic button could not be checked IMEI suffix=%s',imei[-4:])
        if new_times:
            try:tracker_trips.apply_new_points(db,device['id'],min(new_times))
            except Exception:
                db.rollback();log.exception('Tracker trips could not be updated IMEI suffix=%s',imei[-4:])
    return True

def close_silent_trips():
    with SessionLocal() as db:
        return tracker_trips.close_silent_trips(db)

async def receive(reader,writer):
    imei='unknown'
    peer=writer.get_extra_info('peername')
    address=str(peer[0]) if isinstance(peer,(tuple,list)) and peer else 'unknown'
    try:
        if not remote_is_allowed(peer):
            # the address is logged so the owner can learn the SIM's network and put it in TELTONIKA_ALLOWED_CIDRS
            log.warning('Rejected tracker connection from non-allowlisted network address=%s',address)
            return
        length=struct.unpack('>H',await asyncio.wait_for(reader.readexactly(2),30))[0]
        if length!=15:writer.write(b'\x00');await writer.drain();return
        imei=(await asyncio.wait_for(reader.readexactly(length),30)).decode('ascii')
        if not imei.isdigit():writer.write(b'\x00');await writer.drain();return
        accepted=await db_work(known_device,imei)
        writer.write(b'\x01' if accepted else b'\x00');await writer.drain()
        if not accepted:
            log.warning('Refused tracker with an IMEI that is not registered IMEI suffix=%s address=%s',imei[-4:],address)
            return
        log.info('Tracker connected IMEI suffix=%s address=%s',imei[-4:],address)
        while True:
            header=await asyncio.wait_for(reader.readexactly(8),180)
            if header[:4]!=b'\x00'*4:raise ValueError('Invalid preamble')
            size=int.from_bytes(header[4:],'big')
            if size<3 or size>MAX_FRAME:raise ValueError('Invalid packet length')
            payload=await asyncio.wait_for(reader.readexactly(size),60)
            crc_bytes=await asyncio.wait_for(reader.readexactly(4),30)
            if int.from_bytes(crc_bytes,'big')!=crc16_ibm(payload):
                log.warning('CRC failure IMEI suffix=%s',imei[-4:]);break
            points=parse_avl(payload)
            if not await db_work(persist,imei,points):break
            writer.write(struct.pack('>I',len(points)));await writer.drain()
    except (asyncio.IncompleteReadError,asyncio.TimeoutError,ConnectionResetError,BrokenPipeError):pass
    except Exception:
        log.exception('Tracker packet rejected IMEI suffix=%s',imei[-4:])
    finally:
        writer.close()
        try:await writer.wait_closed()
        except Exception:pass

def _address(writer):
    peer=writer.get_extra_info('peername')
    return peer,(str(peer[0]) if isinstance(peer,(tuple,list)) and peer else 'unknown')

async def _close(writer):
    writer.close()
    try:await writer.wait_closed()
    except Exception:pass

async def receive_ruptela(reader,writer):
    """Ruptela (Eco5, Plug5, Pro5 ...): every packet carries the IMEI; records are answered so the tracker deletes them."""
    imei='unknown';peer,address=_address(writer);announced=False
    try:
        if not remote_is_allowed(peer):
            log.warning('Rejected tracker connection from non-allowlisted network address=%s',address);return
        while True:
            length=struct.unpack('>H',await asyncio.wait_for(reader.readexactly(2),180))[0]
            if length<9 or length>tracker_protocols.RUPTELA_MAX_LENGTH:raise ValueError('Invalid packet length')
            body=await asyncio.wait_for(reader.readexactly(length),60)
            crc=struct.unpack('>H',await asyncio.wait_for(reader.readexactly(2),30))[0]
            packet=tracker_protocols.ruptela_packet(body,crc);imei=packet['imei']
            if not announced:
                if not await db_work(known_device,imei,'ruptela'):
                    log.warning('Refused tracker with an IMEI that is not registered IMEI suffix=%s address=%s make=ruptela',imei[-4:],address);return
                log.info('Tracker connected IMEI suffix=%s address=%s make=ruptela',imei[-4:],address);announced=True
            if packet['points'] and not await db_work(persist,imei,packet['points'],'ruptela'):break
            answer=tracker_protocols.ruptela_answer(packet['command'])
            if answer:writer.write(answer);await writer.drain()
    except (asyncio.IncompleteReadError,asyncio.TimeoutError,ConnectionResetError,BrokenPipeError):pass
    except Exception:
        log.exception('Tracker packet rejected IMEI suffix=%s make=ruptela',imei[-4:])
    finally:await _close(writer)

async def receive_meitrack(reader,writer):
    """Meitrack (T711L): one text line per report, the IMEI in every line; the tracker expects no answer to a report."""
    imei='unknown';peer,address=_address(writer);announced=False;warned=False
    try:
        if not remote_is_allowed(peer):
            log.warning('Rejected tracker connection from non-allowlisted network address=%s',address);return
        while True:
            line=await asyncio.wait_for(reader.readuntil(b'\n'),300)
            if not line.strip():continue
            report=tracker_protocols.meitrack_line(line);imei=report['imei']
            if not announced:
                if not await db_work(known_device,imei,'meitrack'):
                    log.warning('Refused tracker with an IMEI that is not registered IMEI suffix=%s address=%s make=meitrack',imei[-4:],address);return
                log.info('Tracker connected IMEI suffix=%s address=%s make=meitrack',imei[-4:],address);announced=True
            if not report['checksum_ok'] and not warned:
                log.warning('Meitrack line with a checksum that does not match was read anyway IMEI suffix=%s',imei[-4:]);warned=True
            if report['points'] and not await db_work(persist,imei,report['points'],'meitrack'):break
    except (asyncio.IncompleteReadError,asyncio.LimitOverrunError,asyncio.TimeoutError,ConnectionResetError,BrokenPipeError):pass
    except Exception:
        log.exception('Tracker packet rejected IMEI suffix=%s make=meitrack',imei[-4:])
    finally:await _close(writer)

HEARTBEAT_SECONDS=15

async def keep_heartbeat():
    # Runs on the event loop that serves the trackers: if the loop is blocked, the beats stop and the
    # container healthcheck (compose.yml, 90 s limit) and the optional watchdog notice.
    while True:
        heartbeat.beat('teltonika')
        await asyncio.sleep(HEARTBEAT_SECONDS)

SILENT_TRIP_CHECK_SECONDS=120

async def keep_trips_closed():
    # A trip whose tracker went quiet (power cut, no coverage) is ended at its last point; nothing else would end it until the
    # tracker's next record.
    while True:
        await asyncio.sleep(SILENT_TRIP_CHECK_SECONDS)
        try:
            ended=await db_work(close_silent_trips)
            if ended:log.info('Ended %s trip(s) whose tracker went quiet',ended)
        except Exception:
            log.exception('Quiet trackers could not be checked')

async def main():
    logging.basicConfig(level=os.getenv('LOG_LEVEL','INFO'))
    bind_host=os.environ.get('TELTONIKA_BIND_HOST','127.0.0.1')
    if bind_host not in ('127.0.0.1','::1','localhost') and not os.environ.get('TELTONIKA_ALLOWED_CIDRS','').strip():
        raise RuntimeError('Public Teltonika TCP receiver requires TELTONIKA_ALLOWED_CIDRS or private VPN/APN')
    port=int(os.getenv('TELTONIKA_PORT','5027'))
    server=await asyncio.start_server(receive,'0.0.0.0',port,limit=MAX_FRAME+1024)
    if not os.environ.get('TELTONIKA_ALLOWED_CIDRS'):
        log.warning('TELTONIKA_ALLOWED_CIDRS is unset: restrict host publishing to loopback/VPN only')
    log.info('Teltonika receiver listening on %s; allowed networks: %s',port,os.environ.get('TELTONIKA_ALLOWED_CIDRS','').strip() or 'any (loopback publishing only)')
    # The other makes, each on its own port (0 switches one off). The same allow-list and the same IMEI registration apply.
    others=[]
    for make,handler,variable,default in (('Ruptela',receive_ruptela,'RUPTELA_PORT','5028'),('Meitrack',receive_meitrack,'MEITRACK_PORT','5029')):
        other_port=int(os.getenv(variable,default) or 0)
        if other_port:
            others.append(await asyncio.start_server(handler,'0.0.0.0',other_port,limit=4096))
            log.info('%s receiver listening on %s',make,other_port)
    heartbeat.beat('teltonika')
    beat_task=asyncio.create_task(keep_heartbeat())
    trips_task=asyncio.create_task(keep_trips_closed())
    heartbeat.start_watchdog('teltonika')
    async with server:await server.serve_forever()

if __name__=='__main__':asyncio.run(main())
