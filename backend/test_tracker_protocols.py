"""The wire formats of Ruptela and Meitrack trackers (app/tracker_protocols.py), and the two listeners of the receiver over a real
socket (the database stood in for). The Ruptela packets are built here field by field as the Ruptela protocol document lays them
out; the checksums are checked against the packets printed in that document."""
import asyncio
import json
import struct
from datetime import datetime, timezone

import pytest

from app import tracker_params as tp
from app import tracker_protocols as px

IMEI = '863071018192903'        # the device of the Ruptela document's examples: 0x000310F561749007
T = int(datetime(2026, 12, 22, 10, 40, tzinfo=timezone.utc).timestamp())


def test_ruptela_checksum_is_the_documents():
    # packets printed in the Ruptela protocol document, CRC16 included
    assert px.crc16_kermit(bytes.fromhex('6401')) == 0x13BC          # 0002 64 01 13BC: records acknowledged
    assert px.crc16_kermit(bytes.fromhex('7301')) == 0xCB25          # 0002 73 01 CB25: identification acknowledged
    assert px.crc16_kermit(bytes.fromhex('67')) == 0x17B9            # 0001 67 17B9
    assert px.crc16_kermit(bytes.fromhex('000310F56174900710')) == 0xBD93   # 0009 000310F561749007 10 BD93, from a device
    assert px.ruptela_answer(1) == bytes.fromhex('0002640113BC') == px.ruptela_answer(68)
    assert px.ruptela_answer(15) == bytes.fromhex('00027301CB25') and px.ruptela_answer(16) is None


def ruptela_record(seconds, *, extended, lon=50.1971, lat=26.2172, altitude=12.3, angle=180.1, sats=9, speed=57, extension=0, part=0,
                   event=7, io1=None, io2=None, io4=None, io8=None):
    ids = '>H' if extended else '>B'
    out = struct.pack('>IB', seconds, extension) + (bytes([part]) if extended else b'') + bytes([0])
    out += struct.pack('>iihHBHB', round(lon * 1e7), round(lat * 1e7), round(altitude * 10), round(angle * 100), sats, speed, 12)
    out += struct.pack(ids, event)
    for size, values in (('B', io1), ('H', io2), ('I', io4), ('Q', io8)):
        values = values or {}
        out += bytes([len(values)]) + b''.join(struct.pack(ids, key) + struct.pack('>' + size, value) for key, value in values.items())
    return out


def ruptela_packet(command, records, *, left=0, imei=IMEI):
    body = int(imei).to_bytes(8, 'big') + bytes([command, left, len(records)]) + b''.join(records)
    return body, px.crc16_kermit(body)


def framed(body, crc):
    return struct.pack('>H', len(body)) + body + struct.pack('>H', crc)


@pytest.mark.parametrize('command', [1, 68])
def test_ruptela_records_are_read(command):
    extended = command == 68
    t = T
    body, crc = ruptela_packet(command, [
        ruptela_record(t, extended=extended, io1={2: 1, 3: 0, 5: 1, 173: 1}, io2={29: 14860, 30: 4080, 27: 21}, io4={65: 1234567}, io8={34: 2 ** 40}),
        ruptela_record(t + 30, extended=extended, lon=-73.9949834, lat=40.7517058, sats=0, speed=0, extension=3, io1={2: 0}),
    ], left=1)
    packet = px.ruptela_packet(body, crc)
    assert packet['imei'] == IMEI and packet['command'] == command and packet['records_left'] is True and len(packet['points']) == 2
    first, second = packet['points']
    assert first['recorded_at'] == datetime(2026, 12, 22, 10, 40, tzinfo=timezone.utc)
    assert abs(first['latitude'] - 26.2172) < 1e-7 and abs(first['longitude'] - 50.1971) < 1e-7
    assert (first['speed_kmh'], first['heading'], first['satellites'], first['altitude_m']) == (57.0, 180, 9, 12)
    io = tp.io_of(first['raw_io'])
    assert io == {2: 1, 3: 0, 5: 1, 173: 1, 29: 14860, 30: 4080, 27: 21, 65: 1234567, 34: 2 ** 40}
    assert json.loads(first['raw_io'])['event_id'] == 7
    assert abs(second['longitude'] + 73.9949834) < 1e-7 and second['satellites'] == 0, 'west is negative; no fix is satellites 0'
    assert second['recorded_at'] == datetime(2026, 12, 22, 10, 40, 30, 3000, tzinfo=timezone.utc), 'the time extension keeps records of one second apart'
    # what the numbers mean
    assert tp.inputs_of('ruptela', io) == {1: True, 2: False, 4: True} and tp.power_mv('ruptela', io) == 14860
    assert tp.ignition_of('ruptela', io, 'auto') is True, 'no ignition signal of its own in this record: the first input'
    assert tp.ignition_of('ruptela', {**io, 409: 0}, 'auto') is False, 'the tracker says: its own signal'
    named = {p['key']: p['text'] for p in tp.describe('ruptela', io)}
    assert named['29'] == '14.86 V' and named['30'] == '4.08 V' and named['65'] == '1234.567 km' and named['2'] == 'on'


def test_ruptela_long_record_in_several_pieces_is_one_point():
    t = T
    body, crc = ruptela_packet(68, [
        ruptela_record(t, extended=True, part=0x20, io1={2: 1}),
        ruptela_record(t, extended=True, part=0x21, io2={29: 13900}),
        ruptela_record(t, extended=True, part=0x22, io4={65: 5}),
        ruptela_record(t + 60, extended=True, io1={2: 0}),
    ])
    points = px.ruptela_packet(body, crc)['points']
    assert len(points) == 2 and tp.io_of(points[0]['raw_io']) == {2: 1, 29: 13900, 65: 5} and tp.io_of(points[1]['raw_io']) == {2: 0}


def test_ruptela_damaged_and_other_packets():
    body, crc = ruptela_packet(1, [ruptela_record(T, extended=False)])
    with pytest.raises(px.ProtocolError, match='CRC'):
        px.ruptela_packet(body, crc ^ 1)
    for broken in (body[:-3], body + b'\x00'):
        with pytest.raises(px.ProtocolError):
            px.ruptela_packet(broken, px.crc16_kermit(broken))
    far, far_crc = ruptela_packet(1, [ruptela_record(T, extended=False, lat=95.0)])
    with pytest.raises(px.ProtocolError, match='coordinates'):
        px.ruptela_packet(far, far_crc)
    with pytest.raises(px.ProtocolError):
        px.ruptela_packet(b'\x00' * 5, 0)
    hello = bytes.fromhex('000310F56174900710')         # a packet without records, from the document
    assert px.ruptela_packet(hello, 0xBD93) == {'imei': IMEI, 'command': 16, 'records_left': False, 'points': []}


def meitrack(fields, flag='A'):
    """A line built as the Meitrack GPRS protocol lays it out: $$<flag><length>,<fields>*<checksum>\\r\\n."""
    body = ',' + ','.join(fields) + '*'
    head = f'$${flag}{len(body) + 4}'          # the length counts from the first comma to the end of the line (checksum, CR, LF)
    text = (head + body).encode()
    return text + px.meitrack_checksum(text).encode() + b'\r\n'


AAA = ['862170013556541', 'AAA', '35', '26.217200', '50.197100', '261222104000', 'A', '10', '21', '57', '275', '1.2', '14', '5783799', '7403612',
       '420|1|F6E0|3933', '0500', '000B|0009||019D|0566', '']


def test_meitrack_line_length_is_the_documents():
    # the sample line of the Meitrack protocol family declares 138 for a line of this shape: from the first comma to the line end
    sample = b"$$A138,862170013556541,AAA,35,7.092076,79.960473,140412111808,A,10,9,57,275,1,14,5783799,7403612,413|1|F6E0|3933,0000,000B|0009||02D8|0122,*EE\r\n"
    assert len(sample) - sample.index(b',') == 138
    assert int(meitrack(AAA)[3:6]) == len(meitrack(AAA)) - meitrack(AAA).index(b',')


def test_meitrack_report_is_read():
    report = px.meitrack_line(meitrack(AAA))
    assert report['imei'] == '862170013556541' and report['command'] == 'AAA' and report['checksum_ok'] is True
    point = report['points'][0]
    assert point['recorded_at'] == datetime(2026, 12, 22, 10, 40, tzinfo=timezone.utc)
    assert (point['latitude'], point['longitude'], point['speed_kmh'], point['heading'], point['satellites'], point['altitude_m']) == (26.2172, 50.1971, 57.0, 275, 10, 14)
    io = tp.io_of(point['raw_io'])
    # I/O 0x0500: inputs 1 and 3 on (bits 8 and 10), no output on
    assert tp.inputs_of('meitrack', io) == {1: True, 2: False, 3: True, 4: False, 5: False, 6: False, 7: False, 8: False}
    assert not any(tp.outputs_of('meitrack', io).values())
    assert tp.ignition_of('meitrack', io, 'auto') is True, 'the T711L has its ACC wire on input 1: the first input'
    assert tp.panic_number('meitrack', 'auto', 'auto') == 2
    assert tp.power_mv('meitrack', io) == 13820, '0x0566 = 1382 hundredths of a volt'
    named = {p['key']: p['text'] for p in tp.describe('meitrack', io)}
    assert named['25'] == '13.82 V' and named['24'] == '4.13 V' and named['30'] == '21 / 31' and named['32'] == '5783.799 km'
    assert named['34'] == 'Time interval' and named['31'] == '1.2' and named['1'] == 'on' and named['2'] == 'off'
    assert tp.power_says_on(tp.power_mv('meitrack', io)) is True


def test_meitrack_without_a_fix_and_other_lines():
    no_fix = list(AAA)
    no_fix[6] = 'V'
    assert px.meitrack_line(meitrack(no_fix))['points'][0]['satellites'] == 0
    wrong = meitrack(AAA)[:-4] + b'00\r\n'
    assert px.meitrack_line(wrong)['checksum_ok'] is False and len(px.meitrack_line(wrong)['points']) == 1, 'read, and marked'
    assert px.meitrack_line(meitrack(['862170013556541', 'A10', 'OK'])) == {'imei': '862170013556541', 'command': 'A10', 'checksum_ok': True, 'points': []}
    for broken in (b'hello\r\n', b'$$A20,123,AAA*00\r\n', meitrack(AAA[:10]), meitrack(['862170013556541', 'CCE', 'x'])):
        with pytest.raises(px.ProtocolError):
            px.meitrack_line(broken)
    future = list(AAA)
    future[5] = '680101000000'
    with pytest.raises(px.ProtocolError, match='Future'):
        px.meitrack_line(meitrack(future))


# ---- the listeners, over a real socket -------------------------------------------------------------------------------------
def serve(handler, talk, monkeypatch, known=(IMEI, '862170013556541')):
    from app import teltonika_receiver as receiver
    saved = []

    async def no_database(func, *args):
        if func is receiver.known_device:
            return args[0] in known
        saved.append((args[0], args[2], [tp.io_of(p['raw_io']) for p in args[1]]))
        return True
    monkeypatch.setattr(receiver, 'db_work', no_database)
    monkeypatch.delenv('TELTONIKA_ALLOWED_CIDRS', raising=False)

    async def run():
        server = await asyncio.start_server(handler, '127.0.0.1', 0, limit=4096)
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        try:
            return await talk(reader, writer)
        finally:
            writer.close()
            server.close()
            await server.wait_closed()
    return asyncio.run(run()), saved


def test_the_ruptela_listener_saves_records_and_answers_each_packet(monkeypatch):
    from app import teltonika_receiver as receiver
    first = ruptela_packet(68, [ruptela_record(T, extended=True, io1={2: 1}), ruptela_record(T + 30, extended=True, io1={2: 1})])
    hello = (bytes.fromhex('000310F5617490070F') , px.crc16_kermit(bytes.fromhex('000310F5617490070F')))
    second = ruptela_packet(1, [ruptela_record(T + 60, extended=False, io1={2: 0})])

    async def talk(reader, writer):
        answers = []
        writer.write(framed(*first)[:20])                 # a packet that arrives in two pieces
        await writer.drain()
        await asyncio.sleep(0.05)
        writer.write(framed(*first)[20:] + framed(*hello))
        await writer.drain()
        answers.append(await asyncio.wait_for(reader.readexactly(6), 5))
        answers.append(await asyncio.wait_for(reader.readexactly(6), 5))
        writer.write(framed(*second))
        await writer.drain()
        answers.append(await asyncio.wait_for(reader.readexactly(6), 5))
        return answers

    answers, saved = serve(receiver.receive_ruptela, talk, monkeypatch)
    assert [a.hex().upper() for a in answers] == ['0002640113BC', '00027301CB25', '0002640113BC']
    assert saved == [(IMEI, 'ruptela', [{2: 1}, {2: 1}]), (IMEI, 'ruptela', [{2: 0}])]


def test_the_ruptela_listener_refuses_an_unknown_tracker_and_a_damaged_packet(monkeypatch):
    from app import teltonika_receiver as receiver
    packet = ruptela_packet(1, [ruptela_record(T, extended=False)], imei='860000000000001')

    async def stranger(reader, writer):
        writer.write(framed(*packet))
        await writer.drain()
        return await asyncio.wait_for(reader.read(), 5)
    answer, saved = serve(receiver.receive_ruptela, stranger, monkeypatch)
    assert answer == b'' and saved == [], 'closed without an answer: the tracker keeps its records'

    good = ruptela_packet(1, [ruptela_record(T, extended=False)])

    async def damaged(reader, writer):
        writer.write(framed(good[0], good[1] ^ 0x0101))
        await writer.drain()
        return await asyncio.wait_for(reader.read(), 5)
    answer, saved = serve(receiver.receive_ruptela, damaged, monkeypatch)
    assert answer == b'' and saved == []


def test_the_meitrack_listener_saves_each_report(monkeypatch):
    from app import teltonika_receiver as receiver
    moved = list(AAA)
    moved[5] = '261222104030'
    moved[16] = '0100'

    async def talk(reader, writer):
        writer.write(meitrack(AAA) + meitrack(['862170013556541', 'A10', 'OK']) + meitrack(moved)[:40])
        await writer.drain()
        await asyncio.sleep(0.05)
        writer.write(meitrack(moved)[40:])
        await writer.drain()
        await asyncio.sleep(0.2)
        return None

    _, saved = serve(receiver.receive_meitrack, talk, monkeypatch)
    assert [(imei, make, len(points)) for imei, make, points in saved] == [('862170013556541', 'meitrack', 1)] * 2
    assert tp.inputs_of('meitrack', saved[0][2][0])[3] is True and tp.inputs_of('meitrack', saved[1][2][0])[3] is False

    async def stranger(reader, writer):
        writer.write(meitrack(AAA))
        await writer.drain()
        return await asyncio.wait_for(reader.read(), 5)
    answer, saved = serve(receiver.receive_meitrack, stranger, monkeypatch, known=())
    assert answer == b'' and saved == []
