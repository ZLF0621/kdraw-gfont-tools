#!/usr/bin/env python3
"""scale_probe.py — 拟合两个字库之间共有汉字的坐标缩放关系。

用途：验证「渲染尺寸 ∝ 数据范围 / X」假设，从而反推未知字库的 X。
用法: python tools/scale_probe.py <A.gfont> <B.gfont>
输出: s = A 的字形尺寸 / B 的字形尺寸（中位数）
"""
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
    off = d.find(b"PK\x03\x04")
    z = zipfile.ZipFile(io.BytesIO(d[off:]))
    out = {}
    for n in z.namelist():
        if not n.isdigit():
            continue
        cp = int(n)
        if not CJK(cp):
            continue
        raw = z.read(n)
        if len(raw) < 10:
            continue
        cnt = struct.unpack_from(">H", raw, 4)[0]
        if cnt < 8:
            continue
        fl = struct.unpack_from(f">{cnt}f", raw, 6)
        xs, ys = fl[0::2], fl[1::2]
        out[cp] = (max(xs) - min(xs), max(ys) - min(ys),
                   (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2)
    return out


def main():
    a, b = sys.argv[1], sys.argv[2]
    pa = a if os.path.isabs(a) else os.path.join(FONT_DIR, a)
    pb = b if os.path.isabs(b) else os.path.join(FONT_DIR, b)
    A, B = load(pa), load(pb)
    shared = [cp for cp in A if cp in B]
    sw = statistics.median(A[cp][0] / B[cp][0] for cp in shared if B[cp][0] > 1)
    sh = statistics.median(A[cp][1] / B[cp][1] for cp in shared if B[cp][1] > 1)
    # 用面积开方做综合尺度
    sa = statistics.median(((A[cp][0] * A[cp][1]) / (B[cp][0] * B[cp][1])) ** 0.5
                           for cp in shared if B[cp][0] > 1 and B[cp][1] > 1)
    dx = statistics.median(A[cp][2] - sa * B[cp][2] for cp in shared)
    dy = statistics.median(A[cp][3] - sa * B[cp][3] for cp in shared)
    print(f"A = {os.path.basename(pa)} ({len(A)} 汉字)")
    print(f"B = {os.path.basename(pb)} ({len(B)} 汉字)")
    print(f"共有汉字 {len(shared)}")
    print(f"宽比中位 {sw:.4f}  高比中位 {sh:.4f}  综合尺度 s = {sa:.4f}")
    print(f"平移 ox={dx:.1f} oy={dy:.1f}")
    print(f"→ A 的字形数据整体是 B 的 {sa:.4f} 倍")


if __name__ == "__main__":
    main()
