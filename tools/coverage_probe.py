#!/usr/bin/env python3
"""coverage_probe.py — 统计各 gfont 字库的字符覆盖，重点对比数学符号。

用法:
    python tools/coverage_probe.py [字体目录]

默认扫描 C:\\Program Files (x86)\\kdraw(x64)\\gcodeFonts
"""
import os
import sys
import zipfile

FONT_DIR = sys.argv[1] if len(sys.argv) > 1 else r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts"

# 数学符号分组（码点, 显示名）
GROUPS = {
    "四则/等号": [0x002B, 0x002D, 0x00D7, 0x00F7, 0x003D, 0x2260, 0x00B1, 0x2213],
    "不等号": [0x003C, 0x003E, 0x2264, 0x2265, 0x2265, 0x2264, 0x2248, 0x2245, 0x2249],
    "几何": [0x2220, 0x22A5, 0x2225, 0x25B3, 0x25CB, 0x00B0, 0x2032, 0x2033, 0x2245, 0x224C],
    "集合/逻辑": [0x2208, 0x2209, 0x222A, 0x2229, 0x2234, 0x2235, 0x2200, 0x2203, 0x2205, 0x2286],
    "大运算符": [0x2211, 0x220F, 0x222B, 0x222E, 0x221E, 0x221A, 0x221B, 0x2202, 0x2207, 0x221D],
    "希腊字母": [0x03B1, 0x03B2, 0x03B3, 0x03B8, 0x03C0, 0x03BB, 0x03BC, 0x03C3, 0x03C6, 0x03C9,
                 0x0394, 0x03A9, 0x03B7, 0x03C1, 0x03B5],
    "箭头": [0x2192, 0x2190, 0x2191, 0x2193, 0x21D2, 0x21D4, 0x2194],
    "上下标": [0x00B2, 0x00B3, 0x00B9, 0x2070, 0x207F, 0x2081, 0x2082, 0x2083, 0x2080, 0x2099],
    "分式/其他": [0x00BD, 0x00BC, 0x2153, 0x2223, 0x2225, 0x223C, 0x2243, 0x225C, 0x2261, 0x2262],
}

ALL_MATH = sorted({cp for cps in GROUPS.values() for cp in cps})


def load_entries(path):
    """返回 (码点集合, 说明)。失败给 (None, 原因)。"""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"
    cps = set()
    bad = []
    for n in names:
        try:
            cps.add(int(n))
        except ValueError:
            bad.append(n)
    note = f"{len(cps)} 字符"
    if bad:
        note += f", {len(bad)} 个非数字条目(例: {bad[:3]})"
    return cps, note


def main():
    files = sorted(f for f in os.listdir(FONT_DIR) if f.lower().endswith(".gfont"))
    data = {}
    print(f"目录: {FONT_DIR}\n")
    for f in files:
        cps, note = load_entries(os.path.join(FONT_DIR, f))
        data[f] = cps
        flag = "可读" if cps is not None else "失败"
        print(f"[{flag}] {f} — {note}")

    readable = {f: c for f, c in data.items() if c}
    if not readable:
        return

    print("\n=== 数学符号覆盖（✓ 有 / · 无）===")
    header = "符号".ljust(6) + "码点".ljust(8) + "".join(f[:6].ljust(7) for f in readable)
    print(header)
    for gname, cps in GROUPS.items():
        print(f"\n-- {gname} --")
        for cp in sorted(set(cps)):
            row = f"{chr(cp)}".ljust(6) + f"U+{cp:04X}".ljust(8)
            row += "".join(("✓" if cp in c else "·").ljust(7) for c in readable.values())
            print(row)

    print("\n=== 汇总 ===")
    for f, c in readable.items():
        have = sum(1 for cp in ALL_MATH if cp in c)
        print(f"{f}: {have}/{len(ALL_MATH)} 数学符号, 共 {len(c)} 字符")


if __name__ == "__main__":
    main()
