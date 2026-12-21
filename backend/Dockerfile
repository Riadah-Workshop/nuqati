FROM python:3.12-slim
WORKDIR /app
# Tesseract reads the number and the expiry day on a scanned licence, Iqama or registration (app/features/document_scan.py),
# in Arabic and English. --no-install-recommends keeps the image small.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
# ... and Tesseract's most accurate Arabic-script model, which reads Arabic-Indic digits (a Hijri expiry): pinned, checked by its
# sha256 and tried six times (backend/docker/fetch_tessdata_best.py).
COPY backend/docker/fetch_tessdata_best.py /tmp/fetch_tessdata_best.py
RUN python /tmp/fetch_tessdata_best.py && rm /tmp/fetch_tessdata_best.py
COPY backend/requirements.txt ./requirements.txt
# requirements.txt is generated from requirements.in with exact versions and checksums; pip refuses anything else.
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY backend/app ./app
# Dashcam videos are kept on a volume mounted here (compose.yml: nuqati_videos; app/dashcam_videos.py). The folder exists in the
# image and belongs to the API's user, so a new volume starts writable for it.
RUN useradd --create-home --uid 10001 nuqati && mkdir -p /data/videos && chown nuqati:nuqati /data/videos
USER nuqati
EXPOSE 8000
# Pending database migrations (python -m app.migrate) are applied before the API starts; a failed migration stops the
# container instead of starting the API on a half-changed schema. NUQATI_RUN_MIGRATIONS=0 skips this (the database is then
# managed by hand): since Phase 3.4 the application no longer creates tables itself.
# --timeout-keep-alive 75: the API keeps an idle connection longer than the proxy in front of it does (web/Caddyfile: 30 s), so the
# proxy never sends a request on a connection the API has just closed (uvicorn's own default is 5 s; that race answered a few
# requests with an error under load, December 2026).
CMD ["sh", "-c", "if [ \"${NUQATI_RUN_MIGRATIONS:-1}\" = 1 ]; then python -m app.migrate || exit 1; fi; exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --timeout-keep-alive 75"]
