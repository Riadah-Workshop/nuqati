"""How large a request the API reads (app/body_limits.py), and the proxy's same rule (web/Caddyfile)."""
import asyncio
from pathlib import Path

from app import body_limits as b

ROOT = Path(__file__).resolve().parents[1]


def run(path, body=b'', headers=None, chunks=None):
    """Send one request through the middleware to a small app that reads the whole body; return (status, what the app saw)."""
    seen = {'body': b'', 'called': False}

    async def app(scope, receive, send):
        seen['called'] = True
        while True:
            message = await receive()
            seen['body'] += message.get('body', b'')
            if not message.get('more_body'):
                break
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await send({'type': 'http.response.body', 'body': b'ok'})

    parts = chunks if chunks is not None else [body]
    queue = [{'type': 'http.request', 'body': part, 'more_body': i < len(parts) - 1} for i, part in enumerate(parts)]
    sent = []

    async def receive():
        return queue.pop(0) if queue else {'type': 'http.disconnect'}

    async def send(message):
        sent.append(message)

    scope = {'type': 'http', 'path': path, 'headers': headers if headers is not None else [(b'content-length', str(len(body)).encode())]}
    asyncio.run(b.BodyLimitMiddleware(app)(scope, receive, send))
    return sent[0]['status'], seen


def test_the_limits_by_path():
    assert b.limit_for('/api/v1/auth/login') == 64 * 1024 and b.limit_for('/api/v1/auth/driver-phone-login') == 64 * 1024
    assert b.limit_for('/api/v1/handover/driver/receive') == 32 * 1024 * 1024
    assert b.limit_for('/api/v1/mobile/gps') == b.limit_for('/api/v1/vehicles/1/photo') == 8 * 1024 * 1024


def test_a_request_within_the_limit_goes_through_untouched():
    status, seen = run('/api/v1/auth/login', b'{"email":"a@b.c","password":"x"}')
    assert status == 200 and seen['body'] == b'{"email":"a@b.c","password":"x"}'


def test_a_declared_large_body_is_refused_before_the_app_sees_anything():
    status, seen = run('/api/v1/auth/login', headers=[(b'content-length', str(64 * 1024 + 1).encode())])
    assert status == 413 and seen['called'] is False
    assert run('/api/v1/mobile/gps', headers=[(b'content-length', b'nine')])[0] == 400
    # a handover with 20 large photos is allowed; the same size elsewhere is not
    assert run('/api/v1/handover/driver/receive', headers=[(b'content-length', str(27_000_000).encode())], chunks=[b'x'])[0] == 200
    assert run('/api/v1/vehicles/1/photo', headers=[(b'content-length', str(27_000_000).encode())])[0] == 413


def test_a_body_without_a_length_is_counted_as_it_streams_in():
    chunk = b'x' * 40_000
    status, seen = run('/api/v1/auth/login', headers=[], chunks=[chunk, chunk])
    assert status == 413 and len(seen['body']) <= 64 * 1024
    assert run('/api/v1/auth/login', headers=[], chunks=[chunk])[0] == 200


def test_the_proxy_has_the_same_rule_and_the_api_uses_the_middleware():
    caddy = (ROOT / 'web' / 'Caddyfile').read_text(encoding='utf-8')
    assert 'request_body @auth {\n            max_size 64KB' in caddy and 'request_body @handover {\n            max_size 32MB' in caddy
    assert 'not path /api/v1/auth/* /api/v1/handover/*' in caddy and 'request_body @other {\n            max_size 8MB' in caddy
    assert 'app.add_middleware(BodyLimitMiddleware)' in (ROOT / 'backend' / 'app' / 'api_app.py').read_text(encoding='utf-8')
    # the largest legitimate requests fit: 20 handover photos, 3 attachments
    assert 20 * 1_300_000 < 32 * 1024 * 1024 and 3 * 1_300_000 < 8 * 1024 * 1024
