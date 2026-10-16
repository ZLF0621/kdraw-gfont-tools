#!/usr/bin/env python3
"""dump_header.py — 打印 gfont 文件头/容器头，找出缩放参考值 X。

用法: python tools/dump_header.py <文件名...>   (默认几个代表字库)
"""
import os
import struct
import sys

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
DEFAULT = ["陈继世6_kvenjoy_1.gfont", "如果梦万国库_kvenjoy_如果梦.gfont",
           "楷体_kvenjoy_1.gfont", "符号大全_kvenjoy_奎享科技.gfont",
           "HANZI_kvenjoy_minis.gfont", "方正兰亭超细黑体_kvenjoy_奎享科技.gfont",
           "blood8真迹_kvenjoy_blood8.gfont", "宋体_kvenjoy_cqhd.gfont"]


def parse(path):
    data = open(path, "rb").read()
    zoff = data.find(b"PK\x03\x04")
    print(f"\n### {os.path.basename(path)}  大小={len(data)}B  ZIP偏移={zoff}")
    print(f"  前 8 字节: {data[:8].hex(' ')}")
    head = data[8:zoff] if zoff > 0 else data[8:400]
    print(f"  容器头前 32 字节: {head[:32].hex(' ')}")
    print(f"  容器头长度: {len(head)}  以 'enjoy' 开头: {head[:5] == b'enjoy'}")
    if head[:5] != b"enjoy":
        print("  → 非明文头部（旧版加密）")
        return
    p = 5
    (nstr,) = struct.unpack_from(">I", head, p)
    p += 4
    strs = []
    for _ in range(nstr):
        (ln,) = struct.unpack_from(">H", head, p)
        p += 2
        strs.append(head[p:p + ln].decode("utf-8", "replace"))
        p += ln
    (xref,) = struct.unpack_from(">H", head, p)
    p += 2
    (pad1,) = struct.unpack_from(">H", head, p)
    p += 2
    (nchar,) = struct.unpack_from(">H", head, p)
    p += 2
    (pad2,) = struct.unpack_from(">H", head, p)
    p += 2
    (nprev,) = struct.unpack_from(">I", head, p)
    p += 4
    print(f"  字符串: {strs}")
    print(f"  缩放参考值 X = {xref}   字符数字段 = {nchar}   预览记录数 = {nprev}  (padding={pad1},{pad2})")


def main():
    names = sys.argv[1:] or DEFAULT
    for n in names:
        p = n if os.path.isabs(n) else os.path.join(FONT_DIR, n)
        try:
            parse(p)
        except Exception as e:  # noqa: BLE001
            print(f"\n### {n}: 解析失败 {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
