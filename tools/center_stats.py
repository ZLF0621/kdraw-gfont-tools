#!/usr/bin/env python3
"""center_stats.py — 统计字库的字形水平居中习惯（决定上下标该往右偏多少）。"""
import io
import os
import statistics
import struct
import sys
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")


def load(p):
    d = open(p, "rb").read()
    z = zipfile.ZipFile(io.BytesIO(d[d.find(b"PK\x03\x04"):]))
    out = {}
    for n in z.namelist():
        if not n.isdigit():
            continue
        raw = z.read(n)
        if len(raw) < 10:
            continue
        cnt = struct.unpack_from(">H", raw, 4)[0]
        if cnt < 4:
            continue
        fl = struct.unpack_from(f">{cnt}f", raw, 6)
        xs, ys = fl[0::2], fl[1::2]
        out[int(n)] = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
                       max(xs) - min(xs), max(ys) - min(ys))
    return out


def main():
    for name in sys.argv[1:]:
        p = name if os.path.isabs(name) else os.path.join(FONT_DIR, name)
        g = load(p)
        hanzi = [v for cp, v in g.items() if 0x4E00 <= cp <= 0x9FFF]
        digits = [v for cp, v in g.items() if 0x30 <= cp <= 0x39]
        print(f"\n### {os.path.basename(p)}  ({len(g)} 字)")
        for label, sel in (("全部", list(g.values())), ("汉字", hanzi), ("数字", digits)):
            if not sel:
                continue
            cxs = [v[0] for v in sel]
            cys = [v[1] for v in sel]
            ws = [v[2] for v in sel]
            print(f"  {label}: 中心x 中位 {statistics.median(cxs):.0f} (均值 {statistics.mean(cxs):.0f})"
                  f" | 中心y 中位 {statistics.median(cys):.0f} | 宽度中位 {statistics.median(ws):.0f}")
        for cp in (0x30, 0x31, 0x00B0, 0x00B2, 0x002B):
            if cp in g:
                v = g[cp]
                print(f"    U+{cp:04X}: 中心({v[0]:.0f},{v[1]:.0f}) 宽{v[2]:.0f} 高{v[3]:.0f}")


if __name__ == "__main__":
    main()
