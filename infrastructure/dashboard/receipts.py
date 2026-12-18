"""Recognize one bounded grayscale receipt without storing the source."""

import os
import subprocess
from threading import Lock

_LOCK = Lock()


def _scan(payload):
    if payload.startswith(b"%PDF-"):
        if not _LOCK.acquire(blocking=False):
            raise OSError("scanner busy")
        try:
            result = subprocess.run(
                ["sh", "-c", "ulimit -v 262144 && exec pdftotext -layout -enc UTF-8 -f 1 -l 5 - -"],
                input=payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, user=65534, group=65534,
                extra_groups=[], timeout=10, check=True, env={"PATH": os.defpath},
            )
            text = result.stdout.decode("utf8")[:30000].strip()
            if not text:
                raise ValueError
            return {"text": text}
        except subprocess.SubprocessError as error:
            raise OSError("PDF failed") from error
        finally:
            _LOCK.release()
    width = int.from_bytes(payload[:2], "big")
    height = int.from_bytes(payload[2:4], "big")
    if not (32 <= width <= 3000 and 32 <= height <= 4500
            and width * height == len(payload) - 4 <= 3600000):
        raise ValueError
    if not _LOCK.acquire(blocking=False):
        raise OSError("scanner busy")
    try:
        # Construct a single PGM, never pass arbitrary filenames or documents to OCR.
        raster = f"P5\n{width} {height}\n255\n".encode() + payload[4:]
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "ces", "--psm", "6", "--dpi", "300"],
            input=raster, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=30, check=True, env={"PATH": os.defpath, "OMP_THREAD_LIMIT": "1"},
        )
        return {"text": result.stdout.decode("utf8")[:30000]}
    except subprocess.SubprocessError as error:
        raise OSError("OCR failed") from error
    finally:
        _LOCK.release()
