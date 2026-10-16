#!/usr/bin/env python3
"""render_sample.py — 把一行行文字按字格步进排版成 SVG 样张（用字库真实笔画）。

用法:
  python tools/render_sample.py <字体.gfont> <输出.svg> [--advance 500] [--scale 0.16]
       --line "已知 √2 ≈ 1.414" --line "θ = 45°" ...

每个字按 advance 步进摆放（对应软件里的字宽 × 字间距），缺字画红框。
"""
import io
import os
import struct
import sys
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")


def load(path):
    d = open(path, "rb").read()
    idx = d.find(b"PK\x03\x04")
    z = zipfile.ZipFile(io.BytesIO(d[idx:]))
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


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        return 1
    path, out = args[0], args[1]
    advance, scale = 500.0, 0.16
    lines = []
    i = 2
    while i < len(args):
        if args[i] == "--advance":
            advance = float(args[i + 1]); i += 2
        elif args[i] == "--scale":
            scale = float(args[i + 1]); i += 2
        elif args[i] == "--line":
            lines.append(args[i + 1]); i += 2
        else:
            lines.append(args[i]); i += 1

    p = path if os.path.isabs(path) else os.path.join(FONT_DIR, path)
    G = load(p)
    line_h = 620
    pad = 40
    maxlen = max(len(s) for s in lines)
    y_top = -450.0          # 每行字格上沿（gfont 单位）
    W = pad * 2 + maxlen * advance * scale
    H = pad * 2 + len(lines) * line_h * scale
    body = [f'<rect width="100%" height="100%" fill="white"/>']
    missing_total = []

    for li, text in enumerate(lines):
        base_y = pad + li * line_h * scale - y_top * scale
        # 字格竖线 + 基线
        for k in range(len(text) + 1):
            x = pad + (k * advance) * scale
            body.append(f'<line x1="{x:.1f}" y1="{base_y - 450 * scale:.1f}" '
                        f'x2="{x:.1f}" y2="{base_y + 60 * scale:.1f}" stroke="#eeeeee" stroke-width="1"/>')
        body.append(f'<line x1="{pad:.1f}" y1="{base_y:.1f}" x2="{W - pad:.1f}" y2="{base_y:.1f}" '
                    f'stroke="#f0c0c0" stroke-width="1" stroke-dasharray="6 4"/>')
        for ci, ch in enumerate(text):
            cp = ord(ch)
            ox = pad + (ci * advance) * scale
            segs = G.get(cp)
            if not segs:
                if cp != 0x20:
                    missing_total.append(ch)
                    body.append(f'<rect x="{ox + 20 * scale:.1f}" y="{base_y - 420 * scale:.1f}" '
                                f'width="{advance * 0.6 * scale:.1f}" height="{430 * scale:.1f}" '
                                f'fill="none" stroke="#dd2222" stroke-width="1.6"/>')
                    body.append(f'<text x="{ox + 24 * scale:.1f}" y="{base_y - 380 * scale:.1f}" '
                                f'font-size="{max(10, 34 * scale):.0f}" fill="#dd2222">缺</text>')
                continue
            for s in segs:
                pts = " ".join(f"{ox + x * scale:.1f},{base_y + y * scale:.1f}" for x, y in s)
                body.append(f'<polyline points="{pts}" fill="none" stroke="#111111" '
                            f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>')

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" '
           f'viewBox="0 0 {W:.0f} {H:.0f}">' + "".join(body) + "</svg>")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, "w", encoding="utf-8").write(svg)
    print(f"{out}  {len(lines)} 行  字格步进 {advance:.0f}")
    if missing_total:
        uniq = []
        for ch in missing_total:
            if ch not in uniq:
                uniq.append(ch)
        print(f"缺字 {len(missing_total)} 处: {''.join(uniq)}")


if __name__ == "__main__":
    main()
