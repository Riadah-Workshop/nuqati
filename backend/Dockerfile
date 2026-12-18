FROM python:3.12-slim
WORKDIR /app
# Tesseract reads the number and the expiry day on a scanned licence, Iqama or registration (app/features/document_scan.py),
# in Arabic and English. --no-install-recommends keeps the image small.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
# ... and Tesseract's most accurate Arabic-script model (tessdata_best, Apache-2.0), pinned to one commit and checked by its sha256:
# the packaged model misreads Arabic-Indic digits, so a Hijri expiry printed in them was missed (December 2026).
RUN python -c "import hashlib, os, urllib.request; \
url = 'https://github.com/tesseract-ocr/tessdata_best/raw/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/script/Arabic.traineddata'; \
data = urllib.request.urlopen(url, timeout=120).read(); \
assert hashlib.sha256(data).hexdigest() == 'a80454f72df35c6f52550551dd69b8521ea6a62d834396d1c7dce4c35493902e', 'tessdata_best Arabic changed'; \
os.makedirs('/opt/tessdata-best/script', exist_ok=True); \
open('/opt/tessdata-best/script/Arabic.traineddata', 'wb').write(data)"
COPY backend/requirements.txt ./requirements.txt
# requirements.txt is generated from requirements.in with exact versions and checksums; pip refuses anything else.
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY backend/app ./app
RUN useradd --create-home --uid 10001 nuqati
USER nuqati
EXPOSE 8000
# Pending database migrations (python -m app.migrate) are applied before the API starts; a failed migration stops the
# container instead of starting the API on a half-changed schema. NUQATI_RUN_MIGRATIONS=0 skips this (the database is then
# managed by hand): since Phase 3.4 the application no longer creates tables itself.
# --timeout-keep-alive 75: the API keeps an idle connection longer than the proxy in front of it does (web/Caddyfile: 30 s), so the
# proxy never sends a request on a connection the API has just closed (uvicorn's own default is 5 s; that race answered a few
# requests with an error under load, December 2026).
CMD ["sh", "-c", "if [ \"${NUQATI_RUN_MIGRATIONS:-1}\" = 1 ]; then python -m app.migrate || exit 1; fi; exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --timeout-keep-alive 75"]
