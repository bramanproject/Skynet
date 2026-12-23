"""Exact visual lookup on synthetic RGBA screenshots. No browser actions."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    pixels: bytes = field(repr=False)

    def __post_init__(self):
        if (type(self.width) is not int or type(self.height) is not int
                or not 1 <= self.width <= 4096 or not 1 <= self.height <= 4096
                or self.width * self.height > 8_388_608
                or type(self.pixels) is not bytes
                or len(self.pixels) != 4 * self.width * self.height):
            raise ValueError("Invalid RGBA frame")

    def crop(self, x, y, width, height):
        if (any(type(n) is not int for n in (x, y, width, height))
                or not 0 <= x < x + width <= self.width
                or not 0 <= y < y + height <= self.height):
            raise ValueError("Invalid reference rectangle")
        stride = self.width * 4
        start = y * stride + x * 4
        return Frame(width, height, b"".join(
            self.pixels[i:i + width * 4] for i in range(start, start + height * stride, stride)))


def locate(frame, reference):
    """Return one (x, y, width, height) in screenshot pixels, otherwise None.

    Exact match at the original scale. Stop on ambiguous or excessive
    candidates. A visual match does not establish identity or permission.
    """
    w, h = reference.width, reference.height
    if not 3 <= w <= 512 or not 3 <= h <= 256:
        raise ValueError("Expected a small control")
    if w > frame.width or h > frame.height:
        return None
    rows = [reference.pixels[i:i + 4*w] for i in range(0, len(reference.pixels), 4*w)]

    # Prefer a detailed scanline over a border shared by many controls.
    changes = [sum(row[i:i+4] != row[i-4:i] for i in range(4, len(row), 4))
               for row in rows]
    if max(changes) < 2:
        return None
    anchor = changes.index(max(changes))
    stride = 4 * frame.width
    position = anchor * stride
    stop = (frame.height - h + anchor + 1) * stride
    match = None
    for _ in range(4096):
        hit = frame.pixels.find(rows[anchor], position, stop)
        if hit < 0:
            return match
        position = hit + 1
        y, offset = divmod(hit, stride)
        if offset % 4 or offset + 4*w > stride:
            continue
        top = hit - anchor * stride
        if all(frame.pixels[top + i*stride:top + i*stride + 4*w] == row
               for i, row in enumerate(rows)):
            if match is not None:
                return None
            match = (offset // 4, y - anchor, w, h)
    return None
