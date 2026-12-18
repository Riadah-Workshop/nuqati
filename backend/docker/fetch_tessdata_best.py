"""Downloads Tesseract's most accurate Arabic-script model (tessdata_best script/Arabic, Apache-2.0) into the API image
(backend/Dockerfile). Pinned to one commit and checked by its sha256; tried six times, because a GitHub hiccup once failed a
build (19 December 2026). The packaged Arabic model misreads Arabic-Indic digits, so a Hijri expiry printed in them was missed."""
import hashlib
import os
import sys
import time
import urllib.request

URL = 'https://github.com/tesseract-ocr/tessdata_best/raw/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/script/Arabic.traineddata'
SHA256 = 'a80454f72df35c6f52550551dd69b8521ea6a62d834396d1c7dce4c35493902e'
TARGET = '/opt/tessdata-best/script/Arabic.traineddata'


def main(attempts: int = 6) -> int:
    for attempt in range(1, attempts + 1):
        try:
            data = urllib.request.urlopen(URL, timeout=60).read()
        except Exception as error:  # network: try again
            print(f'tessdata_best: attempt {attempt} failed: {error}', flush=True)
            time.sleep(5 * attempt)
            continue
        if hashlib.sha256(data).hexdigest() != SHA256:
            print('tessdata_best: the file changed (sha256 differs)', file=sys.stderr)
            return 1
        os.makedirs(os.path.dirname(TARGET), exist_ok=True)
        with open(TARGET, 'wb') as out:
            out.write(data)
        return 0
    print('tessdata_best: could not be downloaded', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
