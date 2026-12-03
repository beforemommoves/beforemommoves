"""Draw the site's icons from the header logo (indigo tile, white doorway, gold doorknob and step).

Writes into site/: favicon.svg, favicon.ico, apple-touch-icon.png, icon-192.png, icon-512.png and
site.webmanifest. Pure standard library: shapes are drawn with anti-aliased distance fields.
Run once after changing the logo: python3 make_icons.py  (the outputs are committed).
"""
import json, math, struct, zlib
from pathlib import Path

OUT = Path(__file__).parent / "site"
INDIGO, WHITE, GOLD = (0x4B, 0x53, 0xC4), (0xFF, 0xFF, 0xFF), (0xF0, 0xA8, 0x30)
SW = 1.3  # half the logo's 2.6 stroke width, in its 32-unit grid

LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="#4b53c4"/>'
            '<path d="M10 25V14.5a6 6 0 0 1 12 0V25" fill="none" stroke="#fff" stroke-width="2.6"/>'
            '<circle cx="19" cy="19.5" r="1.4" fill="#f0a830"/>'
            '<path d="M6 25h20" stroke="#f0a830" stroke-width="2.6" stroke-linecap="round"/></svg>\n')


def door(u, v):
    """Distance from (u, v) to the doorway's centre line, in logo units."""
    d = 99.0
    if 14.5 <= v <= 25:
        d = min(abs(u - 10), abs(u - 22))
    if v <= 14.5:
        d = min(d, abs(math.hypot(u - 16, v - 14.5) - 6))
    else:  # end points of the arch, so the joins stay crisp
        d = min(d, math.hypot(u - 10, v - 14.5), math.hypot(u - 22, v - 14.5))
    return d


def step(u, v):
    x = min(max(u, 6), 26)
    return math.hypot(u - x, v - 25)


def render(px, scale=0.78):
    """Full-bleed square icon (the OS rounds the corners). The mark is shrunk to `scale` so it sits
    inside the safe zone of masked/rounded icons."""
    unit = 32 / px / scale            # logo units per pixel
    cx, cy = 16, 16.75                # visual centre of the mark
    rows = []
    for j in range(px):
        row = bytearray([0])
        v = cy + (j + 0.5 - px / 2) * unit
        for i in range(px):
            u = cx + (i + 0.5 - px / 2) * unit
            col = INDIGO
            for dist, r, c in ((door(u, v), SW, WHITE), (math.hypot(u - 19, v - 19.5), 1.4, GOLD), (step(u, v), SW, GOLD)):
                a = min(max(0.5 - (dist - r) / unit, 0.0), 1.0)
                if a:
                    col = tuple(round(c[k] * a + col[k] * (1 - a)) for k in range(3))
            row += bytes(col)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", px, px, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico(png, px):
    """A .ico holding one PNG image (supported by every current browser)."""
    return struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", px, px, 0, 0, 1, 32, len(png), 22) + png


if __name__ == "__main__":
    (OUT / "favicon.svg").write_text(LOGO_SVG)
    (OUT / "favicon.ico").write_bytes(ico(render(32, scale=0.95), 32))
    (OUT / "apple-touch-icon.png").write_bytes(render(180))
    for n in (192, 512):
        (OUT / f"icon-{n}.png").write_bytes(render(n))
    # Android crops maskable icons to circles and other shapes: keep the mark inside the central safe circle.
    (OUT / "icon-maskable-512.png").write_bytes(render(512, scale=0.6))
    (OUT / "site.webmanifest").write_text(json.dumps({
        "id": "/", "name": "Before Mom Moves", "short_name": "Before Mom Moves",
        "description": "Every U.S. nursing home's Medicare inspection record, before your first visit.",
        "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#f6f5fb", "theme_color": "#4b53c4",
        "icons": [{"src": f"/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": "any"} for n in (192, 512)]
        + [{"src": "/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }, indent=1) + "\n")
    print("icons written to", OUT)
