#!/usr/bin/env python3
"""build_hanzi_font_full.py — 从 hanzi-writer 数据生成奎享雕刻 gfont 字库

用法:
    python3 build_hanzi_font_full.py <all.json> <base.gfont> <out.gfont> [字体名] [X值]

参数:
    all.json   hanzi-writer-data 的 data/all.json（9574 字标准笔顺）
    base.gfont 任意旧版加密 gfont（提供标点/符号回退数据，如楷体/宋体）
    out.gfont  输出路径
    字体名     默认 "HANZI"
    X值        缩放参考值，默认 650（与内置字体一致的校准值，数据不同需实测）

生成结果: 明文 "enjoy" 头部 + ZIP（每字一个条目，文件名=Unicode十进制码点）
"""
import struct, zipfile, json, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hw2gfont import encode_gfont_char, hw_to_gfont, decode_gfont_char

# 预览记录: 30 个难字（与官方字体一致的预览字符集）
PREVIEW_CP = [0x7E9B, 0x9B23, 0x897B, 0x7228, 0x6206, 0x9F37, 0x9E9F, 0x8DB1, 0x8629, 0x6525,
              0x7F35, 0x8E90, 0x7934, 0x6512, 0x908B, 0x9955, 0x652E, 0x52F0, 0x91B5, 0x736C,
              0x883C, 0x9995, 0x61FF, 0x8638, 0x705E, 0x9573, 0x87F9, 0x946B, 0x9E9D, 0x85E4]


def build(hw_path, base_path, out_path, font_name='HANZI', x_ref=650):
    hw = json.load(open(hw_path, encoding='utf-8'))
    base_zip = zipfile.ZipFile(base_path)

    # ===== ZIP: hanzi-writer ∪ 基底字集 =====
    all_cps = {ord(ch) for ch in hw} | {int(n) for n in base_zip.namelist()}
    tmp_zip = out_path + '.tmp.zip'
    with zipfile.ZipFile(tmp_zip, 'w', zipfile.ZIP_DEFLATED) as zout:
        for cp in sorted(all_cps):
            ch = chr(cp)
            if ch in hw:
                zout.writestr(str(cp), encode_gfont_char(cp, hw_to_gfont(hw[ch]['medians'])))
            else:
                zout.writestr(str(cp), base_zip.read(str(cp)))
    zip_data = open(tmp_zip, 'rb').read()

    # ===== 预览记录 =====
    records = b''
    for cp in PREVIEW_CP:
        ch = chr(cp)
        if ch in hw:
            segs = hw_to_gfont(hw[ch]['medians'])
        else:
            raw = base_zip.read(str(cp))
            count = struct.unpack('>H', raw[4:6])[0]
            floats = struct.unpack(f'>{count}f', raw[6:6 + count * 4])
            pts = [(floats[i], floats[i + 1]) for i in range(0, count, 2)]
            n = struct.unpack('>I', raw[6 + count * 4:10 + count * 4])[0]
            flags = raw[10 + count * 4:10 + count * 4 + n]
            segs, cur = [], []
            for p, f in zip(pts, flags):
                if f == 0 and cur:
                    segs.append(cur)
                    cur = []
                cur.append(p)
            if cur:
                segs.append(cur)
        fl = [v for s in segs for p in s for v in p]
        flg = []
        for s in segs:
            flg.append(0)
            flg += [1] * (len(s) - 1)
        records += (struct.pack('>H', cp) + struct.pack('>I', len(fl))
                    + struct.pack(f'>{len(fl)}f', *fl)
                    + struct.pack('>I', len(flg)) + bytes(flg))

    # ===== 明文头部 =====
    name = font_name.encode('utf-8')
    author = b'minis'
    desc = '标准笔顺楷体'.encode('utf-8')
    hdr = b'enjoy' + struct.pack('>I', 4)
    hdr += struct.pack('>H', len(name)) + name
    hdr += struct.pack('>H', len(author)) + author
    hdr += struct.pack('>H', len(desc)) + desc
    hdr += struct.pack('>H', 0)
    hdr += struct.pack('>H', x_ref) + struct.pack('>H', 0)
    hdr += struct.pack('>H', len(all_cps)) + struct.pack('>H', 0)
    hdr += struct.pack('>I', len(PREVIEW_CP))
    hdr += records

    # ===== 文件头（借用明文官方字库）+ 组装 =====
    file_hdr = bytes.fromhex('0000000300076b76')
    with open(out_path, 'wb') as f:
        f.write(file_hdr + hdr + zip_data)
    print(f"生成 {out_path}: {len(all_cps)} 字符, X={x_ref}, 名字={font_name}, {os.path.getsize(out_path)}B")


if __name__ == '__main__':
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    build(sys.argv[1], sys.argv[2], sys.argv[3],
          sys.argv[4] if len(sys.argv) > 4 else 'HANZI',
          int(sys.argv[5]) if len(sys.argv) > 5 else 650)
