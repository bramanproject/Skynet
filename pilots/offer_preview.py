"""Preview our generated demonstration cover. No imported images or document URLs."""
from io import BytesIO
from threading import Lock
from .offer_deck import verify_offer


# PDFium calls are serialized inside our local worker.
_RENDER = Lock()


def check_widths(widths):
    if (type(widths) is not tuple or not 1 <= len(widths) <= 3
            or any(type(w) is not int or w not in (960, 1280, 1920) for w in widths)
            or len(set(widths)) != len(widths)):
        raise ValueError("Invalid cover dimensions")


def covers(pdf, terms, widths):
    """Export at native 16:9 from our exact vector draft, never a supplied artwork."""
    check_widths(widths)
    verify_offer(pdf, **terms)
    from PIL import Image
    import pypdfium2 as pdfium

    result = {}
    with _RENDER, pdfium.PdfDocument(pdf) as doc:
        page = doc[0]
        try:
            for width in widths:
                height = width * 9 // 16
                bitmap = page.render(scale=width / 960)
                try:
                    with bitmap.to_pil() as image:
                        out = BytesIO()
                        image.save(out, format="PNG")
                        with Image.open(BytesIO(out.getvalue())) as check:
                            if (check.format != "PNG" or check.mode != "RGB"
                                    or check.size != (width, height) or "transparency" in check.info
                                    or check.tobytes() != image.tobytes()):
                                raise ValueError("Invalid preview export")
                        result[f"cover-{width}x{height}.png"] = out.getvalue()
                finally:
                    bitmap.close()
        finally:
            page.close()
    return result
