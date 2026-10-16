#!/usr/bin/env python3
"""verify_build.py — 校验补全后的字库：ZIP 完整性、头部字节一致性、覆盖变化、抽样子形。"""
import hashlib
import io
import os
import struct
import sys
import zipfile

FONT_DIR = r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts"
SRC = os.path.join(FONT_DIR, "陈继世6_kvenjoy_1.gfont")
CHECK = [0x00D7, 0x00F7, 0x221A, 0x03C0, 0x00B0, 0x03B8, 0x222B, 0x00B2, 0x25B3, 0x2220, 0x00BD, 0x2211, 0x2460, 0x2605]


def open_font(p):
    d = open(p, "rb").read()
    off = d.find(b"PK\x03\x04")
    return d, off, zipfile.ZipFile(io.BytesIO(d[off:]))


def metrics(raw):
    if raw is None or len(raw) < 10:
        return None
    cnt = struct.unpack_from(">H", raw, 4)[0]
    fl = struct.unpack_from(f">{cnt}f", raw, 6)
    xs, ys = fl[0::2], fl[1::2]
    return (len(xs), max(xs) - min(xs), max(ys) - min(ys),
            (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2)


def main():
    src_d, src_off, _ = open_font(SRC)
    print(f"源: {os.path.basename(SRC)} {len(src_d)}B ZIP@{src_off}")
    print(f"源头部 sha256: {hashlib.sha256(src_d[:src_off]).hexdigest()[:16]}\n")

    for path in sys.argv[1:]:
        d, off, z = open_font(path)
        bad = z.testzip()
        names = [n for n in z.namelist() if n.isdigit()]
        hdr_same = d[:src_off] == src_d[:src_off] if off == src_off else False
        print(f"### {os.path.basename(path)}")
        print(f"  {len(d)}B ZIP@{off} 条目 {len(names)}  testzip={'OK' if bad is None else bad}")
        print(f"  头部与源一致(ZIP 起点前 {off}B): {hdr_same}  sha256={hashlib.sha256(d[:off]).hexdigest()[:16]}")
        if not hdr_same:
            print(f"  明文头? {d[8:13] == b'enjoy'}")
        print("  抽样:")
        for cp in CHECK:
            m = metrics(z.read(str(cp)) if str(cp) in z.namelist() else None)
            if m is None:
                print(f"    U+{cp:04X} {chr(cp) if cp > 0x20 else ''}: 缺")
            else:
                print(f"    U+{cp:04X} {chr(cp)}: 点={m[0]} 宽={m[1]:.0f} 高={m[2]:.0f} 中心=({m[3]:.0f},{m[4]:.0f})")
        print()


if __name__ == "__main__":
    main()
