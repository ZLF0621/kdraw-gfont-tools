#!/usr/bin/env python3
"""sanity_check.py — 抽查若干码点的笔画数据是否真实可用（有坐标、有笔段）。"""
import struct
import sys
import zipfile

FONT_DIR = r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts"
CHECK = [0x002B, 0x00D7, 0x00F7, 0x221A, 0x03C0, 0x00B0, 0x03B8, 0x222B, 0x00B2, 0x25B3, 0x2220]
FONTS = ["陈继世6_kvenjoy_1.gfont", "如果梦万国库_kvenjoy_如果梦.gfont",
         "楷体_kvenjoy_1.gfont", "符号大全_kvenjoy_奎享科技.gfont"]


def describe(raw):
    if len(raw) < 10:
        return "条目过短"
    cp, z, cnt = struct.unpack(">HHH", raw[:6])
    floats = struct.unpack(f">{cnt}f", raw[6:6 + cnt * 4])
    nflag_off = 6 + cnt * 4
    n = struct.unpack(">I", raw[nflag_off:nflag_off + 4])[0]
    flags = raw[nflag_off + 4:nflag_off + 4 + n]
    xs = floats[0::2]
    ys = floats[1::2]
    segs = 1 + sum(1 for f in flags if f == 0x00) - 1 if flags else 0
    return (f"码点={cp} 点数={cnt // 2} 笔段={sum(1 for f in flags if f == 0)} "
            f"字数={n} x[{min(xs):.0f},{max(xs):.0f}] y[{min(ys):.0f},{max(ys):.0f}]")


def main():
    for fn in FONTS:
        print(f"\n### {fn}")
        with zipfile.ZipFile(f"{FONT_DIR}\\{fn}") as z:
            names = set(z.namelist())
            for cp in CHECK:
                if str(cp) not in names:
                    print(f"  U+{cp:04X} {chr(cp)}: 无条目")
                    continue
                print(f"  U+{cp:04X} {chr(cp)}: {describe(z.read(str(cp)))}")


if __name__ == "__main__":
    sys.exit(main())
