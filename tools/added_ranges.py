#!/usr/bin/env python3
"""added_ranges.py — 统计「目标缺失的非汉字码点」都落在哪些 Unicode 区段。"""
import io
import os
import sys
import zipfile

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")

BLOCKS = [
    (0x0000, 0x007F, "基本拉丁"),
    (0x0080, 0x00FF, "拉丁补充"),
    (0x0100, 0x024F, "拉丁扩展"),
    (0x0250, 0x02FF, "国际音标/修饰"),
    (0x0300, 0x036F, "组合变音"),
    (0x0370, 0x03FF, "希腊"),
    (0x0400, 0x04FF, "西里尔"),
    (0x0500, 0x05FF, "希伯来"),
    (0x0600, 0x06FF, "阿拉伯"),
    (0x0900, 0x097F, "天城文"),
    (0x0E00, 0x0E7F, "泰文"),
    (0x1E00, 0x1EFF, "拉丁扩展附加"),
    (0x2000, 0x206F, "通用标点"),
    (0x2070, 0x209F, "上下标"),
    (0x20A0, 0x20CF, "货币符号"),
    (0x2100, 0x214F, "字母式符号"),
    (0x2150, 0x218F, "数字形式"),
    (0x2190, 0x21FF, "箭头"),
    (0x2200, 0x22FF, "数学运算符"),
    (0x2300, 0x23FF, "杂项技术"),
    (0x2400, 0x243F, "控制图形"),
    (0x2460, 0x24FF, "带圈字母数字"),
    (0x2500, 0x257F, "制表符"),
    (0x2580, 0x259F, "方块元素"),
    (0x25A0, 0x25FF, "几何图形"),
    (0x2600, 0x26FF, "杂项符号"),
    (0x2700, 0x27BF, "装饰符号"),
    (0x27C0, 0x27EF, "数学运算符补充A"),
    (0x27F0, 0x27FF, "补充箭头A"),
    (0x2800, 0x28FF, "盲文"),
    (0x2900, 0x297F, "补充箭头B"),
    (0x2980, 0x29FF, "数学运算符补充B"),
    (0x2A00, 0x2AFF, "数学运算符补充C"),
    (0x2B00, 0x2BFF, "其他符号与箭头"),
    (0x2E80, 0x2EFF, "部首"),
    (0x2F00, 0x2FDF, "康熙部首"),
    (0x3000, 0x303F, "中日韩符号标点"),
    (0x3040, 0x30FF, "日文假名"),
    (0x3100, 0x312F, "注音"),
    (0x3130, 0x318F, "韩文兼容"),
    (0x31C0, 0x31EF, "笔画"),
    (0x3200, 0x32FF, "带圈中日韩"),
    (0x3300, 0x33FF, "中日韩兼容"),
    (0xFE10, 0xFE1F, "竖排标点"),
    (0xFE30, 0xFE4F, "中日韩兼容形式"),
    (0xFE50, 0xFE6F, "小写变体"),
    (0xFF00, 0xFFEF, "半角全角"),
    (0xD800, 0xDFFF, "代理项(异常)"),
    (0xE000, 0xF8FF, "私用区"),
    (0xF900, 0xFAFF, "中日韩兼容汉字"),
    (0x1F300, 0x1F5FF, "杂项符号与图形(emoji)"),
    (0x1F600, 0x1F64F, "表情"),
    (0x20000, 0x2A6DF, "扩展B汉字"),
]


def zip_offset(data):
    i = data.find(b"PK\x03\x04")
    return i


def load(path):
    d = open(path, "rb").read()
    z = zipfile.ZipFile(io.BytesIO(d[zip_offset(d):]))
    return {int(n) for n in z.namelist() if n.isdigit()}


def main():
    t = load(os.path.join(FONT_DIR, "陈继世6_kvenjoy_1.gfont"))
    dn = load(os.path.join(FONT_DIR, "如果梦万国库_kvenjoy_如果梦.gfont"))
    added = sorted(cp for cp in dn if cp not in t and not (0x3400 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF or cp >= 0x20000))
    print(f"捐赠侧非汉字新增候选: {len(added)}")
    used = set()
    for lo, hi, name in BLOCKS:
        sel = [cp for cp in added if lo <= cp <= hi]
        if sel:
            used.update(sel)
            print(f"  U+{lo:04X}-U+{hi:04X} {name}: {len(sel)}  例: " +
                  " ".join(f"{chr(cp) if cp not in range(0xD800,0xE000) else f'[{cp:04X}]'}" for cp in sel[:12]))
    rest = [cp for cp in added if cp not in used]
    if rest:
        print(f"  未归类: {len(rest)} 例: " + " ".join(f"U+{cp:04X}" for cp in rest[:20]))


if __name__ == "__main__":
    main()
