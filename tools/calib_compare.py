#!/usr/bin/env python3
"""calib_compare.py — 对比两种缩放标定：用共有汉字 vs 用共有符号。"""
import io
import os
import statistics
import struct
import sys
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
CJK = lambda cp: 0x4E00 <= cp <= 0x9FFF  # noqa: E731


def load(p):
    d = open(p, "rb").read()
    z = zipfile.ZipFile(io.BytesIO(d[d.find(b"PK\x03\x04"):]))
    out = {}
    for n in z.namelist():
        if not n.isdigit():
            continue
        cp = int(n)
        raw = z.read(n)
        if len(raw) < 10:
            continue
        cnt = struct.unpack_from(">H", raw, 4)[0]
        if cnt < 8:
            continue
        fl = struct.unpack_from(f">{cnt}f", raw, 6)
        xs, ys = fl[0::2], fl[1::2]
        out[cp] = (max(xs) - min(xs), max(ys) - min(ys))
    return out


def ratio(A, B, sel):
    return statistics.median(((A[cp][0] * A[cp][1]) / (B[cp][0] * B[cp][1])) ** 0.5
                             for cp in sel if B[cp][0] > 1 and B[cp][1] > 1)


def main():
    A = load(os.path.join(FONT_DIR, "陈继世6_kvenjoy_1.gfont"))
    B = load(os.path.join(FONT_DIR, "如果梦万国库_kvenjoy_如果梦.gfont"))
    shared = [cp for cp in A if cp in B]
    hanzi = [cp for cp in shared if CJK(cp)]
    sym = [cp for cp in shared if not CJK(cp)]
    print(f"共有 {len(shared)}: 汉字 {len(hanzi)}, 符号 {len(sym)}")
    print(f"按汉字标定 s = {ratio(A, B, hanzi):.4f}")
    print(f"按符号标定 s = {ratio(A, B, sym):.4f}")
    print("\n共有符号逐个尺寸比（陈继世/如果梦万国库）:")
    for cp in sorted(sym):
        r = math_sqrt((A[cp][0] * A[cp][1]) / max(B[cp][0] * B[cp][1], 1))
        print(f"  U+{cp:04X} {chr(cp) if cp > 0x20 else '.'}: 陈 {A[cp][0]:.0f}x{A[cp][1]:.0f}  "
              f"如果梦 {B[cp][0]:.0f}x{B[cp][1]:.0f}  比 {r:.3f}")


def math_sqrt(x):
    return x ** 0.5


if __name__ == "__main__":
    main()
