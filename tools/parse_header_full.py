#!/usr/bin/env python3
"""parse_header_full.py — 完整解析明文容器头，看它到底装了什么（预览？逐字数据？）
用法: python tools/parse_header_full.py [字形.gfont]
"""
import os
import struct
import sys

FONT_DIR = os.environ.get("KFONT_DIR", r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts")
DEFAULT = "HANZI_kvenjoy_minis.gfont"


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    p = name if os.path.isabs(name) else os.path.join(FONT_DIR, name)
    data = open(p, "rb").read()
    zoff = data.find(b"PK\x03\x04")
    head = data[8:zoff]
    print(f"{os.path.basename(p)}: 文件 {len(data)}B, ZIP@{zoff}, 明文头 {len(head)}B")
    assert head[:5] == b"enjoy", "非明文头"
    pos = 5
    (nstr,) = struct.unpack_from(">I", head, pos)
    pos += 4
    print(f"字符串数 = {nstr}")
    for i in range(nstr):
        (ln,) = struct.unpack_from(">H", head, pos)
        pos += 2
        print(f"  [{i}] len={ln} {head[pos:pos+ln]!r}")
        pos += ln
    (xref,) = struct.unpack_from(">H", head, pos)
    pos += 2
    print(f"X = {xref}")
    (a,) = struct.unpack_from(">H", head, pos)
    pos += 2
    (nchar,) = struct.unpack_from(">H", head, pos)
    pos += 2
    (b,) = struct.unpack_from(">H", head, pos)
    pos += 2
    print(f"padding={a}  字符数={nchar}  padding={b}")
    (nprev,) = struct.unpack_from(">I", head, pos)
    pos += 4
    print(f"预览记录数 = {nprev}")
    for i in range(nprev):
        cp, = struct.unpack_from(">H", head, pos)
        nfl, = struct.unpack_from(">I", head, pos + 2)
        pts_off = pos + 6
        nflag_off = pts_off + nfl * 4
        nflag, = struct.unpack_from(">I", head, nflag_off)
        pos = nflag_off + 4 + nflag
        if i < 4 or i == nprev - 1:
            print(f"  #{i}: U+{cp:04X} {chr(cp)} 浮点={nfl} 标志={nflag}")
    print(f"预览区结束于 {pos}，头部总长 {len(head)}，剩余 {len(head) - pos} 字节")
    rest = head[pos:]
    if rest:
        print(f"剩余前 64 字节: {rest[:64].hex(' ')}")
        print(f"剩余是否全零: {set(rest) == {0}}")
    # 检查剩余里是否含可辨识结构（疑似逐字表）
    print(f"\n头部里 'PK' 出现次数: {head.count(b'PK')}")


if __name__ == "__main__":
    main()
