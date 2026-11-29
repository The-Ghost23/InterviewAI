"""Decode and normalize one bounded resume image without retaining metadata or files."""
import base64
import io
import json
import resource
import sys
import warnings


def cap(kind, desired):
    _, hard = resource.getrlimit(kind)
    bound = desired if hard == resource.RLIM_INFINITY else min(desired, hard)
    resource.setrlimit(kind, (bound, bound))

cap(resource.RLIMIT_CPU, 5)
if sys.platform.startswith('linux'):
    cap(resource.RLIMIT_DATA, 192 * 1024 * 1024)
    cap(resource.RLIMIT_AS, 256 * 1024 * 1024)
from PIL import Image, ImageOps
Image.MAX_IMAGE_PIXELS = 16_000_000
warnings.simplefilter('error', Image.DecompressionBombWarning)


def prepare():
    content = sys.stdin.buffer.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        return {'error': 'Images must be 2 MB or smaller.'}
    try:
        with Image.open(io.BytesIO(content)) as image:
            formats = {'PNG': 'image/png', 'JPEG': 'image/jpeg', 'WEBP': 'image/webp'}
            mime = formats.get(image.format)
            if not mime or getattr(image, 'n_frames', 1) != 1:
                return {'error': 'Use a single PNG, JPEG or WebP image. Animated files are unsupported.'}
            if image.width * image.height > 16_000_000:
                return {'error': 'Use an image up to 16 megapixels, or paste text.'}
            image.thumbnail((2400, 2400))
            image = ImageOps.exif_transpose(image)
            rgba = image.convert('RGBA')
            clean = Image.new('RGB', rgba.size, 'white')
            clean.paste(rgba, mask=rgba.getchannel('A'))
            output = io.BytesIO()
            clean.save(output, format='JPEG', quality=90)
            if output.tell() > 2 * 1024 * 1024:
                return {'error': 'The image is too detailed to process. Crop it to the resume text or paste text.'}
            return {'data': base64.b64encode(output.getvalue()).decode('ascii'), 'mime_type': 'image/jpeg', 'source_mime': mime}
    except Exception:
        return {'error': 'This image could not be read. Use a clear PNG, JPEG or WebP, or paste text.'}

if __name__ == '__main__':
    print(json.dumps(prepare()))
