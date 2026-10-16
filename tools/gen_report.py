#!/usr/bin/env python3
"""gen_report.py — 生成数学符号覆盖对比报告（Markdown）。

用法: python tools/gen_report.py [字体目录] [目标字库名] > docs/xxx.md
"""
import os
import sys
import zipfile

FONT_DIR = sys.argv[1] if len(sys.argv) > 1 else r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts"
TARGET = sys.argv[2] if len(sys.argv) > 2 else "陈继世6_kvenjoy_1.gfont"

MATH_CP = [
    0x002B, 0x002D, 0x00D7, 0x00F7, 0x003D, 0x2260, 0x00B1, 0x2213, 0x2248, 0x2245, 0x224C,
    0x003C, 0x003E, 0x2264, 0x2265, 0x2261, 0x2262, 0x223C, 0x2243, 0x2249, 0x225C,
    0x2220, 0x22A5, 0x2225, 0x2223, 0x25B3, 0x25CB, 0x00B0, 0x2032, 0x2033,
    0x2200, 0x2203, 0x2205, 0x2208, 0x2209, 0x2229, 0x222A, 0x2234, 0x2235, 0x2286, 0x2211,
    0x220F, 0x222B, 0x222E, 0x221E, 0x221A, 0x221B, 0x2202, 0x2207, 0x221D,
    0x0391, 0x0392, 0x0393, 0x0394, 0x0398, 0x039B, 0x03A0, 0x03A3, 0x03A6, 0x03A8, 0x03A9,
    0x03B1, 0x03B2, 0x03B3, 0x03B4, 0x03B5, 0x03B7, 0x03B8, 0x03BB, 0x03BC, 0x03C0, 0x03C1,
    0x03C3, 0x03C6, 0x03C9,
    0x2190, 0x2191, 0x2192, 0x2193, 0x2194, 0x21D2, 0x21D4,
    0x00B2, 0x00B3, 0x00B9, 0x2070, 0x207F, 0x2080, 0x2081, 0x2082, 0x2083, 0x2099,
    0x00BC, 0x00BD, 0x2153, 0x2154,
]


def cps_of(p):
    try:
        with zipfile.ZipFile(p) as z:
            return {int(n) for n in z.namelist() if n.isdigit()}
    except Exception:  # noqa: BLE001
        return set()


def short(n):
    return n.replace(".gfont", "").split("_kvenjoy")[0].split("_xiongzai")[0]


def main():
    files = sorted(f for f in os.listdir(FONT_DIR) if f.lower().endswith(".gfont"))
    cov = {short(f): cps_of(os.path.join(FONT_DIR, f)) for f in files}
    names = list(cov)
    tgt = short(TARGET) if TARGET in [os.path.basename(f) for f in files] else names[0]
    missing = [cp for cp in MATH_CP if cp not in cov[tgt]]
    no_donor = [cp for cp in missing if not any(cp in c for n, c in cov.items() if n != tgt)]

    print("# 奎享字库数学符号覆盖对比\n")
    print(f"扫描目录：`{FONT_DIR}`（本机安装目录，未上传任何字库文件）\n")
    print(f"判定方法：gfont 的 ZIP 部分每字一个条目，条目名 = 十进制码点（`zipfile.namelist()`）。")
    print(f"符号表共 {len(MATH_CP)} 个码点，覆盖 U+00B1~U+2262、希腊字母、箭头、上下标、分式。")
    print(f"以 **{tgt}** 为目标。\n")

    print("## 各字库覆盖数\n")
    print("| 字库 | 总字符 | 数学符号 |")
    print("|---|---:|---:|")
    for n in sorted(names, key=lambda x: -sum(1 for cp in MATH_CP if cp in cov[x])):
        have = sum(1 for cp in MATH_CP if cp in cov[n])
        print(f"| {n} | {len(cov[n])} | {have}/{len(MATH_CP)} |")

    print(f"\n## 逐符号矩阵（✓ 有 / · 无）\n")
    print("| 符号 | 码点 | " + " | ".join(names) + " |")
    print("|---|---|" + "---|" * len(names))
    for cp in MATH_CP:
        row = " | ".join("✓" if cp in cov[n] else "·" for n in names)
        mark = " **缺**" if cp in missing else ""
        print(f"| {chr(cp)}{mark} | U+{cp:04X} | {row} |")

    print(f"\n## {tgt} 缺失清单\n")
    print(f"缺失 {len(missing)} / {len(MATH_CP)}：")
    print(" ".join(f"{chr(cp)}" for cp in missing) + "\n")
    print("### 可按来源补齐的\n")
    print("| 符号 | 码点 | 可提供笔画的字库 |")
    print("|---|---|---|")
    for cp in missing:
        d = [n for n, c in cov.items() if n != tgt and cp in c]
        if d:
            print(f"| {chr(cp)} | U+{cp:04X} | {', '.join(d)} |")
    print("\n### 全部字库都没有的（共 %d 个）\n" % len(no_donor))
    print(" ".join(f"{chr(cp)} (U+{cp:04X})" for cp in no_donor))


if __name__ == "__main__":
    main()
