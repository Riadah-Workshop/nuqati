"""My documents (the owner, 16 December 2026): saving a photo or an expiry day said "Method Not Allowed", because the app's call()
sent its PUT as a GET. Every method the app uses through call() must really be sent as that method."""
import re
from pathlib import Path

MAIN = (Path(__file__).resolve().parent.parent / 'driver_app' / 'main.dart').read_text(encoding='utf-8')


def test_call_sends_a_put_as_a_put():
    assert "method=='PUT'?nuqatiHttpPut(uri,headers:headers,body:jsonEncode(body??{})" in MAIN
    used = set(re.findall(r"\bcall\([^;]*?method:'([A-Z]+)'", MAIN))
    assert used <= {'POST', 'PUT'}, f'call() does not send {used - {"POST", "PUT"}}'
    assert "await call('/api/v1/mobile/documents/${item.kind}',method:'PUT',body:<String,dynamic>{'expires_on':found['expires_on']" in MAIN
