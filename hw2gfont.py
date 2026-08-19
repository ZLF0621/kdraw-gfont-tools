#!/usr/bin/env python3
"""hanzi-writer medians (y-up, 0..1024) -> kdraw gfont 坐标转换
经 300 字最小二乘校准（对比楷体.gfont）：
  gx = 0.4715*(hx-512) + 1.8
  gy = -0.4587*(hy-512) - 213.5    (gfont y 轴朝下，需翻转)
"""
import struct

SX, SY = 0.4715, 0.4587
CX, CY = 512.0, 512.0
XOFF, YOFF = 1.8, -213.5


def hw_to_gfont(segments, sx=SX, sy=SY, cx=CX, cy=CY, xoff=XOFF, yoff=YOFF):
    """segments: list of point-lists（每段=一笔）；返回转换后的段"""
    out = []
    for seg in segments:
        out.append([((x - cx) * sx + xoff, -(y - cy) * sy + yoff) for x, y in seg])
    return out


def encode_gfont_char(cp, segments):
    """编码单个字符为 gfont ZIP 条目:
    [u16 BE 码点][u16 0][u16 BE 浮点个数][float32 BE x,y...][u32 BE 点数N][N字节标志]
    标志: 每段首点 0x00（抬笔起点），其余 0x01
    """
    fl, flags = [], []
    for si, seg in enumerate(segments):
        for pi, (x, y) in enumerate(seg):
            fl += [float(x), float(y)]
            flags.append(0x00 if pi == 0 else 0x01)
    return (struct.pack('>HHH', cp, 0, len(fl))
            + struct.pack(f'>{len(fl)}f', *fl)
            + struct.pack('>I', len(flags))
            + bytes(flags))


def decode_gfont_char(raw):
    """解析 gfont 单字条目为坐标点列表"""
    count = struct.unpack('>H', raw[4:6])[0]
    floats = struct.unpack(f'>{count}f', raw[6:6 + count * 4])
    return [(floats[i], floats[i + 1]) for i in range(0, count, 2)]
