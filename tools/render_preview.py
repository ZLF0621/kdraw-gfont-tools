#!/usr/bin/env python3
"""render_preview.py — 把 gfont 里的若干字渲染成 SVG（等比例，共用同一 em 框，便于比大小）。

用法: python tools/render_preview.py <字体.gfont> <输出.svg> [--cols 8] cp [cp ...]
"""
import io
import os
import struct
import sys
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
K = 0.5          # gfont 单位 → px
FRAME = 450      # em 框宽度（gfont 单位）
CELL = FRAME * K
LABEL = 22


def load(path):
    d = open(path, "rb").read()
    z = zipfile.ZipFile(io.BytesIO(d[d.find(b"PK\x03\x04"):]))
    out = {}
    for n in z.namelist():
        if not n.isdigit():
            continue
        raw = z.read(n)
        if len(raw) < 10:
            continue
        cnt = struct.unpack_from(">H", raw, 4)[0]
        fl = struct.unpack_from(f">{cnt}f", raw, 6)
        nflag = struct.unpack_from(">I", raw, 6 + cnt * 4)[0]
        flags = raw[10 + cnt * 4:10 + cnt * 4 + nflag]
        pts = [(fl[i], fl[i + 1]) for i in range(0, cnt, 2)]
        segs, cur = [], []
        for p, f in zip(pts, flags):
            if f == 0 and cur:
                segs.append(cur)
                cur = []
            cur.append(p)
        if cur:
            segs.append(cur)
        out[int(n)] = segs
    return out


def cell_svg(cps, idx, ox, oy):
    cp = cps[idx]
    segs = GLYPHS.get(cp)
    parts = []
    # em 框 + 基线
    parts.append(f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{CELL:.1f}" height="{CELL:.1f}" '
                 f'fill="none" stroke="#dddddd" stroke-width="1"/>')
    parts.append(f'<line x1="{ox:.1f}" y1="{oy + CELL:.1f}" x2="{ox + CELL:.1f}" y2="{oy + CELL:.1f}" '
                 f'stroke="#bbbbbb" stroke-width="1" stroke-dasharray="4 4"/>')
    for stroke_group, color, width in ((REF_SEGS, "#c8c8c8", 1.6), (segs, "#111111", 2.4)):
        if not stroke_group:
            continue
        for s in stroke_group:
            pts = " ".join(f"{ox + (x + FRAME / 2) * K:.1f},{oy + (y + FRAME) * K:.1f}" for x, y in s)
            parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" '
                         f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')
    txt = chr(cp) if 0x20 < cp < 0x3000 else ""
    parts.append(f'<text x="{ox + CELL / 2:.0f}" y="{oy + CELL + 16:.0f}" font-size="12" '
                 f'fill="#666666" text-anchor="middle">{txt} U+{cp:04X}</text>')
    return "".join(parts)


def main():
    global GLYPHS, REF_SEGS
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    path, out = sys.argv[1], sys.argv[2]
    cols = 8
    if "--cols" in sys.argv:
        cols = int(sys.argv[sys.argv.index("--cols") + 1])
    ref_cp = None
    if "--ref" in sys.argv:
        ref_cp = int(sys.argv[sys.argv.index("--ref") + 1], 0)
    skip = set()
    for flag in ("--cols", "--ref"):
        if flag in sys.argv:
            skip.add(sys.argv.index(flag) + 1)
    cps = []
    for i, a in enumerate(sys.argv[3:], start=3):
        if i in skip or a in ("--cols", "--ref"):
            continue
        if a.isdigit():
            cps.append(int(a))
        elif a.lower().startswith("0x"):
            cps.append(int(a, 16))
    p = path if os.path.isabs(path) else os.path.join(FONT_DIR, path)
    GLYPHS = load(p)
    REF_SEGS = GLYPHS.get(ref_cp) if ref_cp else None
    rows = (len(cps) + cols - 1) // cols
    w = cols * CELL + 20
    h = rows * (CELL + LABEL) + 20
    body = []
    for i, cp in enumerate(cps):
        r, c = divmod(i, cols)
        body.append(cell_svg(cps, i, 10 + c * CELL, 10 + r * (CELL + LABEL)))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
           f'viewBox="0 0 {w:.0f} {h:.0f}"><rect width="100%" height="100%" fill="white"/>'
           + "".join(body) + "</svg>")
    open(out, "w", encoding="utf-8").write(svg)
    print(f"{out}  {len(cps)} 格  {os.path.basename(p)}")
    miss = [cp for cp in cps if cp not in GLYPHS]
    if miss:
        print("缺: " + " ".join(f"U+{cp:04X}" for cp in miss))


GLYPHS = {}
REF_SEGS = None
if __name__ == "__main__":
    main()
