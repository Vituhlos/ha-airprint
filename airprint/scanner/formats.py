"""Bounded, in-memory image export for the experimental scanner.

No filenames, temporary documents, EXIF retention or network access.
Pillow is supplied by the add-on image. Multi-page PDF is an export of
explicitly acquired pages, not an automatic document feeder.
"""
from io import BytesIO

JPEG = "image/jpeg"
PNG = "image/png"
PDF = "application/pdf"
FORMATS = (JPEG, PNG, PDF)
MAX_PAGES = 20
MAX_PIXELS = 40_000_000
MAX_BYTES = 32 * 1024 * 1024


class ExportError(ValueError):
    pass


class LimitedBuffer(BytesIO):
    def write(self, data):
        if self.tell() + len(data) > MAX_BYTES:
            raise ExportError("Output exceeds byte limit")
        return super().write(data)


def export_pages(pages, content_type, *, dpi=300):
    """Export a bounded list of JPEG pages, stripping source metadata."""
    from PIL import Image, UnidentifiedImageError

    if content_type not in FORMATS or type(dpi) is not int or dpi not in (150,300,600):
        raise ExportError("Unsupported export format or resolution")
    if not isinstance(pages, (list, tuple)) or not 1 <= len(pages) <= MAX_PAGES:
        raise ExportError("Invalid page count")
    if content_type != PDF and len(pages) != 1:
        raise ExportError("Only PDF supports multiple pages")
    if any(not isinstance(page, bytes) for page in pages) or sum(map(len,pages)) > MAX_BYTES:
        raise ExportError("Input exceeds byte limit")
    images = []
    pixels = 0
    try:
        for page in pages:
            if not page.startswith(bytes.fromhex("ffd8")) or not page.endswith(bytes.fromhex("ffd9")):
                raise ExportError("Invalid JPEG framing")
            with Image.open(BytesIO(page), formats=["JPEG"]) as image:
                pixels += image.width * image.height
                if pixels > MAX_PIXELS or image.mode not in ("RGB","L"):
                    raise ExportError("Unsupported image size or mode")
                image.load()
                clean = image.copy()
                clean.info.clear()
                images.append(clean)
        with LimitedBuffer() as out:
            if content_type == JPEG:
                images[0].save(out,format="JPEG",quality=90,dpi=(dpi,dpi))
            elif content_type == PNG:
                images[0].save(out,format="PNG",dpi=(dpi,dpi))
            else:
                images[0].save(out,format="PDF",save_all=True,append_images=images[1:],
                               resolution=dpi,title="PBAS scan",author="",creator="PBAS AirPrint")
            return out.getvalue()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ExportError("Invalid or unsupported image") from exc
    finally:
        for image in images:
            image.close()
