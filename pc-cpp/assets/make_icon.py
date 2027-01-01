"""Generate a crisp multi-size military radar/crosshair Windows .ico for NeboZaporizhzhia.exe."""
import math
import struct
import zlib
from pathlib import Path


def make_png(size: int) -> bytes:
    w = h = size
    cx = cy = (size - 1) * 0.5
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            dx, dy = (x - cx) / (size * 0.5), (y - cy) / (size * 0.5)
            r = math.hypot(dx, dy)
            # Dark tactical chamfered badge background
            if max(abs(dx), abs(dy)) > 0.94 or (abs(dx) + abs(dy)) > 1.56:
                row.extend((0, 0, 0, 0))
                continue
            cr, cg, cb, ca = 8, 13, 22, 255
            # Amber border
            if max(abs(dx), abs(dy)) > 0.84 or (abs(dx) + abs(dy)) > 1.44:
                cr, cg, cb = 245, 158, 11
            else:
                # Radar concentric rings + cyan radar sweep glow
                if abs(r - 0.66) < 0.045 or abs(r - 0.36) < 0.04:
                    cr, cg, cb = 56, 189, 248
                # Crosshair ticks
                if (abs(dx) < 0.045 and 0.18 < abs(dy) < 0.78) or (abs(dy) < 0.045 and 0.18 < abs(dx) < 0.78):
                    cr, cg, cb = 251, 191, 36
                # Center glowing lock dot
                if r < 0.11:
                    cr, cg, cb = 254, 240, 138
            row.extend((cr, cg, cb, ca))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def main() -> None:
    sizes = [16, 32, 48, 64, 128, 256]
    pngs = [make_png(s) for s in sizes]
    out = bytearray(struct.pack("<HHH", 0, 1, len(sizes)))
    offset = 6 + 16 * len(sizes)
    for s, p in zip(sizes, pngs):
        b = 0 if s >= 256 else s
        out.extend(struct.pack("<BBBBHHII", b, b, 0, 0, 1, 32, len(p), offset))
        offset += len(p)
    for p in pngs:
        out.extend(p)
    target = Path(__file__).resolve().parent / "app.ico"
    target.write_bytes(out)
    print(f"Wrote {target} ({len(out)} bytes, {len(sizes)} sizes)")


if __name__ == "__main__":
    main()
