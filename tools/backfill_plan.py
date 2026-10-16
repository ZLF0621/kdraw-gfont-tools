#!/usr/bin/env python3
"""backfill_plan.py — 给定目标字库，列出它缺的数学符号以及可由哪些字库补齐。

用法:
    python tools/backfill_plan.py <目标.gfont 或目录里的文件名> [字体目录]
"""
import os
import sys
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
TARGET = sys.argv[1] if len(sys.argv) > 1 else "陈继世6_kvenjoy_1.gfont"

MATH_CP = [
    # 四则 / 关系
    0x002B, 0x002D, 0x00D7, 0x00F7, 0x003D, 0x2260, 0x00B1, 0x2213, 0x2248, 0x2245, 0x224C,
    0x003C, 0x003E, 0x2264, 0x2265, 0x2261, 0x2262, 0x223C, 0x2243, 0x2249, 0x225C,
    # 几何
    0x2220, 0x22A5, 0x2225, 0x2223, 0x25B3, 0x25CB, 0x00B0, 0x2032, 0x2033,
    # 集合 / 逻辑 / 运算
    0x2200, 0x2203, 0x2205, 0x2208, 0x2209, 0x2229, 0x222A, 0x2234, 0x2235, 0x2286, 0x2211,
    0x220F, 0x222B, 0x222E, 0x221E, 0x221A, 0x221B, 0x2202, 0x2207, 0x221D,
    # 希腊
    0x0391, 0x0392, 0x0393, 0x0394, 0x0398, 0x039B, 0x03A0, 0x03A3, 0x03A6, 0x03A8, 0x03A9,
    0x03B1, 0x03B2, 0x03B3, 0x03B4, 0x03B5, 0x03B7, 0x03B8, 0x03BB, 0x03BC, 0x03C0, 0x03C1,
    0x03C3, 0x03C6, 0x03C9,
    # 箭头
    0x2190, 0x2191, 0x2192, 0x2193, 0x2194, 0x21D2, 0x21D4,
    # 上下标 / 分式
    0x00B2, 0x00B3, 0x00B9, 0x2070, 0x207F, 0x2080, 0x2081, 0x2082, 0x2083, 0x2099,
    0x00BC, 0x00BD, 0x2153, 0x2154,
]


def cps_of(path):
    try:
        with zipfile.ZipFile(path) as z:
            return {int(n) for n in z.namelist() if n.isdigit()}
    except Exception:  # noqa: BLE001
        return set()


def short(name):
    return name.split("_kvenjoy")[0].split("_xiongzai")[0]


def main():
    files = sorted(f for f in os.listdir(FONT_DIR) if f.lower().endswith(".gfont"))
    cov = {f: cps_of(os.path.join(FONT_DIR, f)) for f in files}
    if TARGET not in cov:
        print(f"目标不在目录里: {TARGET}\n可用: {files}")
        return
    tgt = cov[TARGET]

    missing = [cp for cp in MATH_CP if cp not in tgt]
    print(f"目标字库: {TARGET}  (共 {len(tgt)} 字符, 数学符号 {len(MATH_CP) - len(missing)}/{len(MATH_CP)})")
    print(f"缺失 {len(missing)} 个\n")

    print("=== 缺失符号 → 可提供笔画的字库 ===")
    no_donor = []
    for cp in missing:
        donors = [short(f) for f, c in cov.items() if f != TARGET and cp in c]
        if donors:
            print(f"U+{cp:04X} {chr(cp)}  ←  {', '.join(donors)}")
        else:
            no_donor.append(cp)
            print(f"U+{cp:04X} {chr(cp)}  ←  (无任何字库含此符号)")

    print(f"\n=== 小结 ===")
    print(f"缺失 {len(missing)} 个, 其中 {len(missing) - len(no_donor)} 个可从现存字库补齐, {len(no_donor)} 个无来源")
    if no_donor:
        print("无来源: " + " ".join(f"{chr(cp)}(U+{cp:04X})" for cp in no_donor))


if __name__ == "__main__":
    main()
