#!/usr/bin/env python3
"""block_inventory.py — 查 17 个无来源符号有没有「同形/可拼装」的替代码点在现存字库里。

两类目标：
  A 直接需要的 17 个
  B 可当拼装零件的形近码点（Ø ⊂ ⊃ ∈ ≈ 根号 数字 等）
"""
import io
import os
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")

NEEDED = [(0x2213, "∓ 减加号"), (0x223C, "∼ 波浪"), (0x2200, "∀ 全称量词"), (0x2203, "∃ 存在量词"),
          (0x2205, "∅ 空集"), (0x2209, "∉ 不属于"), (0x2286, "⊆ 子集等于"), (0x221B, "∛ 立方根"),
          (0x2202, "∂ 偏导"), (0x2207, "∇ 倒三角"), (0x2070, "⁰ 上标0"), (0x207F, "ⁿ 上标n"),
          (0x2080, "₀"), (0x2081, "₁"), (0x2082, "₂"), (0x2083, "₃"), (0x2099, "ₙ")]

PARTS = [(0x00D8, "Ø 带斜线O"), (0x2300, "⌀ 直径"), (0x2298, "⊘ 带斜线圈"), (0x2282, "⊂"),
         (0x2283, "⊃"), (0x2287, "⊇"), (0x220B, "∋"), (0x2208, "∈"), (0x002F, "/"),
         (0x00AC, "¬"), (0x007E, "~"), (0x2248, "≈"), (0x223F, "∿"), (0x02DC, "˜"),
         (0x301C, "〜"), (0x00B1, "±"), (0x2212, "−"), (0x002B, "+"), (0x221A, "√"),
         (0x220F, "∏"), (0x25B3, "△"), (0x25BD, "▽"), (0x25B4, "▴"), (0x25B5, "▵"),
         (0x0036, "6"), (0x0039, "9"), (0x0045, "E"), (0x0065, "e"), (0x006E, "n"),
         (0x0030, "0"), (0x0031, "1"), (0x0032, "2"), (0x0033, "3"), (0x2084, "₄"),
         (0x2085, "₅"), (0x2089, "₉"), (0x2074, "⁴"), (0x2079, "⁹"), (0x2223, "∣"),
         (0x2225, "∥"), (0x2216, "∖"), (0x005C, "\\"), (0x2016, "‖"), (0x2228, "∨"), (0x2227, "∧")]


def load(path):
    d = open(path, "rb").read()
    z = zipfile.ZipFile(io.BytesIO(d[d.find(b"PK\x03\x04"):]))
    return {int(n) for n in z.namelist() if n.isdigit()}


def main():
    files = sorted(f for f in os.listdir(FONT_DIR) if f.lower().endswith(".gfont"))
    cov = {f: load(os.path.join(FONT_DIR, f)) for f in files}
    short = {f: f.split("_kvenjoy")[0].split("_xiongzai")[0] for f in files}

    print("=== A 直接需要的 17 个：哪些字库有（预期全空）===")
    for cp, label in NEEDED:
        hit = [short[f] for f, c in cov.items() if cp in c]
        print(f"  U+{cp:04X} {label}: {', '.join(hit) if hit else '—— 无'}")

    print("\n=== B 可当零件的形近码点 ===")
    print(f"{'码点':<10}{'字符':<6}字库")
    for cp, label in PARTS:
        hit = [short[f] for f, c in cov.items() if cp in c]
        print(f"U+{cp:04X}  {label:<10} {', '.join(hit) if hit else '—— 无'}")

    print("\n=== 符号大全（350 字）全表 ===")
    sym = [f for f in files if f.startswith("符号大全")]
    if sym:
        cps = sorted(cov[sym[0]])
        line = []
        for cp in cps:
            line.append(f"{chr(cp) if 0x20 < cp < 0x3000 else f'[{cp:04X}]'}")
        print("".join(line))
        print(f"码点: {' '.join(f'U+{cp:04X}' for cp in cps)}")


if __name__ == "__main__":
    main()
