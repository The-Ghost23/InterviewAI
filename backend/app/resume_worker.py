"""Isolated parser with OS CPU/memory limits. Receives PDF bytes through stdin."""
import io
import json
import logging
import resource
import sys
# Enforce limits before importing/parsing untrusted document content.
def cap(kind, desired):
    _, hard = resource.getrlimit(kind)
    bound = desired if hard == resource.RLIM_INFINITY else min(desired, hard)
    resource.setrlimit(kind, (bound, bound))

cap(resource.RLIMIT_CPU, 5)
# macOS can reject DATA limits on Apple Silicon. Linux production enforces both.
if sys.platform.startswith('linux'):
    cap(resource.RLIMIT_DATA, 192 * 1024 * 1024)
    cap(resource.RLIMIT_AS, 256 * 1024 * 1024)
from pypdf import PdfReader
logging.disable(logging.CRITICAL)


def extract():
    content = sys.stdin.buffer.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        return {'error': 'PDFs must be 2 MB or smaller.'}
    try:
        reader = PdfReader(io.BytesIO(content), strict=True)
        if reader.is_encrypted:
            return {'error': 'Password-protected PDFs are unsupported. Paste resume text instead.'}
        if len(reader.pages) > 3:
            return {'error': 'Use a resume of up to 3 pages, or paste relevant text.'}
        parts = []
        for page in reader.pages:
            parts.append(page.extract_text() or '')
            if sum(map(len, parts)) > 20000:
                break
        text = '\n'.join(parts).replace('\x00', '').strip()
        if not text:
            return {'error': 'No readable text found. Scanned PDFs need OCR; paste your resume text instead.'}
        return {'text': text[:4000], 'truncated': len(text) > 4000, 'pages': len(reader.pages)}
    except Exception:
        return {'error': 'This PDF could not be read. Paste resume text instead.'}

if __name__ == '__main__':
    print(json.dumps(extract()))
