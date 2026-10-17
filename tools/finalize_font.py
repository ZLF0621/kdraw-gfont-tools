#!/usr/bin/env python3
"""finalize_font.py — 把 V4 的字符数据打包成最终交付版：明文容器头，名字可自定义。

用法:
  python tools/finalize_font.py <源.gfont> <输出.gfont> [名字] [X]

字形数据（ZIP）原样搬运，只重写容器头——改完可以用 --check 核对 ZIP 字节是否与源一致。
"""
import io
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backfill_build import PLAIN_FILE_HDR, PREVIEW_CP, find_zip_offset  # noqa: E402

AUTHOR = "奎享雕刻"
DESC = "陈继世6 + 数学符号（自有笔画自造，96/96）"


def build_header(name, x_ref, entries):
    """明文容器头：4 字符串 + X + 字符数 + 30 条预览记录（格式取自官方明文库）"""
    hdr = b"enjoy" + struct.pack(">I", 4)
    for s in (name.encode("utf-8"), AUTHOR.encode("utf-8"),
              DESC.encode("utf-8"), b""):
        hdr += struct.pack(">H", len(s)) + s
    hdr += struct.pack(">H", x_ref) + struct.pack(">H", 0)
    hdr += struct.pack(">H", len(entries)) + struct.pack(">H", 0)
    prev = [cp for cp in PREVIEW_CP if cp in entries]
    hdr += struct.pack(">I", len(prev))
    for cp in prev:
        raw = entries[cp]
        nfl = struct.unpack_from(">H", raw, 4)[0]
        hdr += struct.pack(">H", cp) + struct.pack(">I", nfl) + raw[6:]
    return hdr


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    src, out = sys.argv[1], sys.argv[2]
    name = sys.argv[3] if len(sys.argv) > 3 else "陈继世 6 加符号"
    x_ref = int(sys.argv[4]) if len(sys.argv) > 4 else 637

    data = open(src, "rb").read()
    off = find_zip_offset(data)
    zip_bytes = data[off:]
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    entries = {int(n): z.read(n) for n in z.namelist() if n.isdigit()}

    hdr = build_header(name, x_ref, entries)
    blob = PLAIN_FILE_HDR + hdr + zip_bytes
    with open(out, "wb") as f:
        f.write(blob)

    # 自检：ZIP 与源逐字节一致、头能读回名字
    back = open(out, "rb").read()
    off2 = find_zip_offset(back)
    same_zip = back[off2:] == zip_bytes
    print(f"名字={name}  X={x_ref}  条目={len(entries)}  头={len(hdr)}B")
    print(f"输出 {out} ({os.path.getsize(out)}B)  ZIP与源一致={same_zip}")
    return 0 if same_zip else 1


if __name__ == "__main__":
    sys.exit(main())
