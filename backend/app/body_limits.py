"""How large a request the API reads. Without a limit, a few very large bodies sent to an open route (sign-in) could fill the
server's memory. The proxy (web/Caddyfile, request_body) refuses them first; this is the same rule inside the API, for any
path that does not go through that proxy. Pure ASGI, so a body over the limit is refused while it streams in, never held whole.

    /api/v1/auth/*       64 KB   sign-in, refresh, password reset: a few short fields
    /api/v1/handover/*   32 MB   receiving or returning a vehicle: up to 20 photos of 950 KB, sent as text
    everything else       8 MB   the largest other request is 3 attachments of 950 KB
"""
LIMITS = (('/api/v1/auth/', 64 * 1024), ('/api/v1/handover/', 32 * 1024 * 1024))
DEFAULT_LIMIT = 8 * 1024 * 1024


def limit_for(path: str) -> int:
    for prefix, limit in LIMITS:
        if path.startswith(prefix):
            return limit
    return DEFAULT_LIMIT


class BodyTooLarge(Exception):
    pass


class BodyLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get('type') != 'http':
            return await self.app(scope, receive, send)
        limit = limit_for(scope.get('path', ''))
        for name, value in scope.get('headers') or []:
            if name == b'content-length':
                try:
                    declared = int(value)
                except ValueError:
                    return await _refuse(send, 400, b'{"detail":"Content-Length is not a number"}')
                if declared > limit:
                    return await _refuse(send, 413, b'{"detail":"The request is too large"}')
        seen = 0
        started = False

        async def counting_receive():
            nonlocal seen
            message = await receive()
            if message.get('type') == 'http.request':
                seen += len(message.get('body', b''))
                if seen > limit:
                    raise BodyTooLarge()
            return message

        async def watching_send(message):
            nonlocal started
            if message.get('type') == 'http.response.start':
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, watching_send)
        except BodyTooLarge:
            if not started:
                await _refuse(send, 413, b'{"detail":"The request is too large"}')


async def _refuse(send, status: int, body: bytes):
    await send({'type': 'http.response.start', 'status': status,
                'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(body)).encode()), (b'connection', b'close')]})
    await send({'type': 'http.response.body', 'body': body})
