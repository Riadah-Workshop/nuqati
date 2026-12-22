"""The wire formats of the trackers that are not Teltonika (22 December 2026, the owner: Ruptela's small trackers and the
Meitrack T711L first). Teltonika's Codec 8 stays in app/teltonika_receiver.py.

Each decoder turns what the tracker sent into the same points the receiver saves for every make (recorded_at, latitude,
longitude, speed_kmh, heading, satellites, altitude_m, raw_io); what the numbered values mean is in app/tracker_params.py.
Pure functions, no network and no database: backend/test_tracker_protocols.py.

RUPTELA (binary; "Ruptela protocol" document, records by command 1 and extended records by command 68)
    packet   length(2) IMEI(8) command(1) payload CRC16(2)          length counts IMEI, command and payload
    payload  records-left(1) count(1) records
    record   time(4, Unix) time-extension(1) [record-extension(1), command 68 only] priority(1) longitude(4) latitude(4)
             altitude(2, x10 m) angle(2, x100 deg) satellites(1) speed(2, km/h) HDOP(1, x10) event id(1; 2 in command 68)
             then four groups (values of 1, 2, 4, 8 bytes): count(1), then id(1; 2 in command 68) and value, count times
    CRC16    CRC-CCITT "Kermit" (reflected 0x8408, start 0) over IMEI, command and payload, sent high byte first
    answer   0002 64 01 13BC to records; 0002 73 01 CB25 to an identification packet (command 15)
    Without a fix the tracker repeats its last position and sends satellites 0, which the rest of the system reads as "no fix".

MEITRACK (text; "MEITRACK GPRS Protocol", automatic event report AAA)
    $$<flag><length>,<IMEI>,AAA,<event>,<lat>,<lon>,<yymmddHHMMSS UTC>,<A|V>,<satellites>,<GSM 0-31>,<speed km/h>,<heading>,
    <HDOP>,<altitude m>,<odometer m>,<run time s>,<MCC|MNC|LAC|CI>,<I/O status, 4 hex>,<AD1|AD2|AD3|battery|power, hex>,...*<XX>\\r\\n
    length   the characters from the first comma to the end of the line; XX: the sum of every byte up to and including '*',
             low 8 bits, as two hex digits
    I/O      bits 0-7 are outputs 1-8, bits 8-15 are inputs 1-8
    The tracker expects no answer to an AAA report. The compressed binary report (CCE) is not read: the tracker must send AAA.
"""
from __future__ import annotations

import json
import struct
from datetime import datetime, timedelta, timezone

MAX_RECORDS = 60
RUPTELA_MAX_LENGTH = 2048
MEITRACK_MAX_LINE = 2048

# The numbers under which a Meitrack report's fields are stored (it has names, not numbers, on the wire): tracker_params.py
MEITRACK_INPUT_BASE = 0          # inputs 1-8 are stored as 1-8
MEITRACK_OUTPUT_BASE = 10        # outputs 1-8 as 11-18
MEITRACK_AD1, MEITRACK_AD2, MEITRACK_AD3, MEITRACK_BATTERY, MEITRACK_POWER = 21, 22, 23, 24, 25
MEITRACK_GSM, MEITRACK_HDOP, MEITRACK_ODOMETER, MEITRACK_RUNTIME, MEITRACK_EVENT = 30, 31, 32, 33, 34


class ProtocolError(ValueError):
    """What arrived is not a packet of this protocol, or is damaged."""


def _point(when: datetime, latitude: float, longitude: float, speed: float, heading: float, satellites: int, altitude: float,
           event_id: int, io: dict[int, int]) -> dict:
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ProtocolError('Invalid GPS coordinates')
    if when > datetime.now(timezone.utc) + timedelta(days=1):
        raise ProtocolError('Future timestamp')
    return dict(recorded_at=when, latitude=latitude, longitude=longitude, speed_kmh=speed, heading=int(round(heading)) % 360,
                satellites=satellites, altitude_m=int(round(altitude)), ignition=None,
                raw_io=json.dumps({'event_id': event_id, 'priority': 0, 'io': {str(k): v for k, v in io.items()}}, separators=(',', ':')))


# ---- Ruptela ---------------------------------------------------------------------------------------------------------------
def crc16_kermit(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc & 0xFFFF


def ruptela_answer(command: int, ok: bool = True) -> bytes | None:
    """The server's answer to a packet of this command, or None when the tracker expects none from us."""
    answer = {1: 0x64, 68: 0x64, 15: 0x73}.get(command)
    if answer is None:
        return None
    body = bytes([answer, 1 if ok else 0])
    return struct.pack('>H', len(body)) + body + struct.pack('>H', crc16_kermit(body))


def ruptela_packet(body: bytes, crc: int) -> dict:
    """One packet without its length field: IMEI, command and payload, and the CRC16 that followed it.

    Returns {'imei': '15 digits', 'command': n, 'records_left': bool, 'points': [...]}; points is empty for a command that
    carries no records. Raises ProtocolError for a damaged packet.
    """
    if len(body) < 9:
        raise ProtocolError('Packet too short')
    if crc16_kermit(body) != crc:
        raise ProtocolError('CRC mismatch')
    imei = f"{int.from_bytes(body[:8], 'big'):015d}"
    if len(imei) != 15:
        raise ProtocolError('Invalid IMEI')
    command = body[8]
    if command not in (1, 68):
        return {'imei': imei, 'command': command, 'records_left': False, 'points': []}
    extended = command == 68
    id_size = 2 if extended else 1
    position = 9

    def take(size: int, signed: bool = False) -> int:
        nonlocal position
        if position + size > len(body):
            raise ProtocolError('Truncated record')
        value = int.from_bytes(body[position:position + size], 'big', signed=signed)
        position += size
        return value

    records_left, count = take(1), take(1)
    if count > MAX_RECORDS:
        raise ProtocolError('Too many records')
    points: list[dict] = []
    parts: list[tuple] = []      # (time, extension, part index) of the point each part belongs to
    for _ in range(count):
        seconds, extension = take(4), take(1)
        part = take(1) if extended else 0
        take(1)                                                    # priority
        longitude, latitude = take(4, True) / 1e7, take(4, True) / 1e7
        altitude, angle, satellites, speed = take(2, True) / 10, take(2) / 100, take(1), take(2)
        take(1)                                                    # HDOP
        event_id = take(id_size)
        io: dict[int, int] = {}
        for value_size in (1, 2, 4, 8):
            for __ in range(take(1)):
                key = take(id_size)
                io[key] = take(value_size)
        index = part & 0x0F
        if index > 0 and parts and parts[-1][:2] == (seconds, extension) and parts[-1][2] == index - 1:
            # a record too long for one piece arrives in several, each with the same time: one point with all their values
            merged = json.loads(points[-1]['raw_io'])
            merged['io'].update({str(k): v for k, v in io.items()})
            points[-1]['raw_io'] = json.dumps(merged, separators=(',', ':'))
            parts[-1] = (seconds, extension, index)
            continue
        when = datetime.fromtimestamp(seconds, timezone.utc) + timedelta(milliseconds=extension)
        points.append(_point(when, latitude, longitude, float(speed), angle, satellites, altitude, event_id, io))
        parts.append((seconds, extension, index))
    if position != len(body):
        raise ProtocolError('Record count/length mismatch')
    return {'imei': imei, 'command': command, 'records_left': bool(records_left), 'points': points}


# ---- Meitrack --------------------------------------------------------------------------------------------------------------
def meitrack_checksum(text_up_to_star: bytes) -> str:
    return f'{sum(text_up_to_star) & 0xFF:02X}'


def _hex(text: str) -> int | None:
    try:
        return int(text, 16) if text else None
    except ValueError:
        return None


def meitrack_line(line: bytes) -> dict:
    """One line as the tracker sent it ($$...*XX, with or without the line end).

    Returns {'imei': ..., 'command': 'AAA', 'checksum_ok': bool, 'points': [point]}; points is empty for a line that is not a
    position report.
    Raises ProtocolError for a damaged line, and for the compressed binary report (CCE), which is not read.
    """
    line = line.rstrip(b'\r\n')
    if len(line) > MEITRACK_MAX_LINE or not line.startswith(b'$$') or line.count(b'*') < 1:
        raise ProtocolError('Not a Meitrack line')
    star = line.rindex(b'*')
    # A line whose checksum does not match is still read (TCP already protects the line) and marked, so the receiver can say so
    # in its log: refusing every report over a checksum rule would lose a tracker's whole data.
    checksum_ok = meitrack_checksum(line[:star + 1]) == line[star + 1:star + 3].decode('ascii', 'replace').upper()
    try:
        fields = line[:star].decode('ascii').split(',')
    except UnicodeDecodeError:
        raise ProtocolError('The compressed report (CCE) is not read: set the tracker to send AAA reports') from None
    if len(fields) < 3 or not (fields[1].isdigit() and len(fields[1]) == 15):
        raise ProtocolError('Invalid IMEI')
    imei, command = fields[1], fields[2]
    if command in ('CCE', 'CCC'):
        raise ProtocolError('The compressed report (CCE) is not read: set the tracker to send AAA reports')
    if command != 'AAA':
        return {'imei': imei, 'command': command, 'checksum_ok': checksum_ok, 'points': []}
    if len(fields) < 19:
        raise ProtocolError('AAA report too short')
    try:
        event = int(fields[3])
        latitude, longitude = float(fields[4]), float(fields[5])
        when = datetime.strptime(fields[6], '%y%m%d%H%M%S').replace(tzinfo=timezone.utc)
        valid = fields[7] == 'A'
        satellites, gsm = int(fields[8] or 0), int(fields[9] or 0)
        speed, heading = float(fields[10] or 0), float(fields[11] or 0)
        hdop, altitude = float(fields[12] or 0), float(fields[13] or 0)
        odometer, runtime = int(fields[14] or 0), int(fields[15] or 0)
    except ValueError:
        raise ProtocolError('Unreadable AAA report') from None
    io: dict[int, int] = {MEITRACK_EVENT: event, MEITRACK_GSM: gsm, MEITRACK_HDOP: int(round(hdop * 10)), MEITRACK_ODOMETER: odometer,
                          MEITRACK_RUNTIME: runtime}
    status = _hex(fields[17])
    if status is not None:
        for n in range(8):
            io[MEITRACK_OUTPUT_BASE + n + 1] = (status >> n) & 1
            io[MEITRACK_INPUT_BASE + n + 1] = (status >> (8 + n)) & 1
    analog = fields[18].split('|')
    for key, n in ((MEITRACK_AD1, 0), (MEITRACK_AD2, 1), (MEITRACK_AD3, 2), (MEITRACK_BATTERY, 3), (MEITRACK_POWER, 4)):
        value = _hex(analog[n]) if n < len(analog) else None
        if value is not None:
            io[key] = value
    # 'V': the position is not valid; satellites 0 makes the rest of the system read it as "no fix"
    return {'imei': imei, 'command': command, 'checksum_ok': checksum_ok,
            'points': [_point(when, latitude, longitude, speed, heading, satellites if valid else 0, altitude, event, io)]}
