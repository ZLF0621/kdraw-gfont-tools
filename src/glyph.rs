//! 单字条目（ZIP 内文件名 = Unicode 十进制码点）的编解码。

use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Glyph {
    pub cp: u32,
    pub points: Vec<[f32; 2]>,
    pub flags: Vec<u8>,
}

impl Glyph {
    /// 按 0x00 切段，每段是一条实际笔画。
    pub fn segments(&self) -> Vec<Vec<[f32; 2]>> {
        let mut segs = Vec::new();
        let mut cur: Vec<[f32; 2]> = Vec::new();
        for (p, f) in self.points.iter().zip(self.flags.iter()) {
            if *f == 0 && !cur.is_empty() {
                segs.push(std::mem::take(&mut cur));
            }
            cur.push(*p);
        }
        if !cur.is_empty() {
            segs.push(cur);
        }
        segs
    }

    pub fn bbox(&self) -> Option<(f32, f32, f32, f32)> {
        if self.points.is_empty() {
            return None;
        }
        let mut min_x = f32::INFINITY;
        let mut max_x = f32::NEG_INFINITY;
        let mut min_y = f32::INFINITY;
        let mut max_y = f32::NEG_INFINITY;
        for p in &self.points {
            min_x = min_x.min(p[0]);
            max_x = max_x.max(p[0]);
            min_y = min_y.min(p[1]);
            max_y = max_y.max(p[1]);
        }
        Some((max_x - min_x, max_y - min_y, (min_x + max_x) / 2.0, (min_y + max_y) / 2.0))
    }
}

/// 解析单字条目：
/// `[u16 码点][u16 0][u16 浮点个数 C][C × f32 BE][u32 点数 N][N 字节标志]`
pub fn decode_glyph(raw: &[u8]) -> Option<Glyph> {
    if raw.len() < 10 {
        return None;
    }
    let cp = u16::from_be_bytes([raw[0], raw[1]]) as u32;
    let count = u16::from_be_bytes([raw[4], raw[5]]) as usize;
    if count % 2 != 0 || 6 + count * 4 + 4 > raw.len() {
        return None;
    }
    let mut points = Vec::with_capacity(count / 2);
    let mut off = 6;
    for _ in 0..count / 2 {
        let x = f32::from_be_bytes(raw[off..off + 4].try_into().ok()?);
        let y = f32::from_be_bytes(raw[off + 4..off + 8].try_into().ok()?);
        points.push([x, y]);
        off += 8;
    }
    let n = u32::from_be_bytes(raw[off..off + 4].try_into().ok()?) as usize;
    off += 4;
    if off + n > raw.len() || n != count / 2 {
        return None;
    }
    Some(Glyph { cp, points, flags: raw[off..off + n].to_vec() })
}

/// ZIP 条目名：v3+ 是十进制码点；非 BMP 字符按 Java 习惯拆成 `高代理_低代理`。
pub fn entry_name(cp: u32) -> String {
    if cp <= 0xFFFF {
        cp.to_string()
    } else {
        let mut buf = [0u16; 2];
        let units: Vec<u16> = char::from_u32(cp)
            .map(|c| c.encode_utf16(&mut buf).to_vec())
            .unwrap_or_default();
        units.iter().map(|u| u.to_string()).collect::<Vec<_>>().join("_")
    }
}

/// 解析 ZIP 条目名（十进制码点，或 `高_低` UTF-16 代理对）为 Unicode 标量。
pub fn parse_entry_name(name: &str) -> Option<u32> {
    if name.is_empty() {
        return None;
    }
    if name.chars().all(|c| c.is_ascii_digit()) {
        return name.parse::<u32>().ok();
    }
    let parts: Vec<&str> = name.split('_').collect();
    if parts.len() >= 2 && parts.iter().all(|p| !p.is_empty() && p.chars().all(|c| c.is_ascii_digit())) {
        let units: Vec<u16> = parts.iter().filter_map(|p| p.parse::<u16>().ok()).collect();
        if units.len() == parts.len() {
            let s: String = char::decode_utf16(units.iter().copied()).filter_map(|r| r.ok()).collect();
            let mut chars = s.chars();
            let c = chars.next()?;
            if chars.next().is_none() {
                return Some(c as u32);
            }
            // 某些实现可能直接写完整十进制码点；兜底再解析一次。
            return name.parse::<u32>().ok();
        }
    }
    let mut chars = name.chars();
    let c = chars.next()?;
    if chars.next().is_none() { Some(c as u32) } else { None }
}

/// 版本感知的单字解码：
/// - v1–v7：`[u16 码点][u16 0][u16 浮点个数][f32...][u32 点数][flags]`
/// - v8：`[u16 名长]["码点"][u32 浮点个数][f32...][u32 点数][flags]`（可重复多个笔画块）
/// - v9：在 v8 基础上、名字后多一个 float 质量值。
pub fn decode_glyph_version(raw: &[u8], version: u32, cp_hint: Option<u32>) -> Option<Glyph> {
    if version < 8 {
        return decode_glyph(raw);
    }
    if raw.len() < 2 {
        return None;
    }
    let mut pos = 0usize;
    let nlen = u16::from_be_bytes([raw[0], raw[1]]) as usize;
    pos += 2;
    if pos + nlen > raw.len() {
        return None;
    }
    let name = String::from_utf8_lossy(&raw[pos..pos + nlen]).into_owned();
    pos += nlen;
    let cp = cp_hint.or_else(|| parse_entry_name(&name))?;
    if version >= 9 {
        if pos + 4 > raw.len() {
            return None;
        }
        pos += 4;
    }
    let mut points = Vec::new();
    let mut flags = Vec::new();
    while pos + 4 <= raw.len() {
        let flen = u32::from_be_bytes(raw[pos..pos + 4].try_into().ok()?) as usize;
        pos += 4;
        if flen % 2 != 0 || pos + flen * 4 + 4 > raw.len() {
            return None;
        }
        let npts = flen / 2;
        for _ in 0..npts {
            let x = f32::from_be_bytes(raw[pos..pos + 4].try_into().ok()?);
            let y = f32::from_be_bytes(raw[pos + 4..pos + 8].try_into().ok()?);
            points.push([x, y]);
            pos += 8;
        }
        let n = u32::from_be_bytes(raw[pos..pos + 4].try_into().ok()?) as usize;
        pos += 4;
        if n != npts || pos + n > raw.len() {
            return None;
        }
        flags.extend_from_slice(&raw[pos..pos + n]);
        pos += n;
        // 预览/单字条目通常只有一个块；若还有尾部数据继续按同样格式读。
    }
    if points.is_empty() {
        return None;
    }
    Some(Glyph { cp, points, flags })
}

/// Java DataOutputStream.writeUTF 使用的 modified UTF-8（非 BMP 字符拆成两个 3 字节代理）。
fn modified_utf8(s: &str) -> Vec<u8> {
    let mut out = Vec::new();
    for u in s.encode_utf16() {
        if (0x0001..=0x007F).contains(&u) {
            out.push(u as u8);
        } else if u <= 0x07FF {
            out.push(0xC0 | ((u >> 6) & 0x1F) as u8);
            out.push(0x80 | (u & 0x3F) as u8);
        } else {
            out.push(0xE0 | ((u >> 12) & 0x0F) as u8);
            out.push(0x80 | ((u >> 6) & 0x3F) as u8);
            out.push(0x80 | (u & 0x3F) as u8);
        }
    }
    out
}

/// 按目标容器版本编码单字条目：v1–v7 用旧结构，v8+ 用 `[UTF 名称][u32 浮点个数]...`。
pub fn encode_glyph_version(cp: u32, points: &[[f32; 2]], flags: &[u8], version: u32) -> Vec<u8> {
    if version < 8 {
        return encode_glyph(cp, points, flags);
    }
    let name = char::from_u32(cp).map(|c| c.to_string()).unwrap_or_else(|| cp.to_string());
    let name_bytes = modified_utf8(&name);
    let mut out = Vec::new();
    out.extend_from_slice(&(name_bytes.len() as u16).to_be_bytes());
    out.extend_from_slice(&name_bytes);
    if version >= 9 {
        out.extend_from_slice(&0f32.to_be_bytes());
    }
    let flen = points.len() * 2;
    out.extend_from_slice(&(flen as u32).to_be_bytes());
    for p in points {
        out.extend_from_slice(&p[0].to_be_bytes());
        out.extend_from_slice(&p[1].to_be_bytes());
    }
    out.extend_from_slice(&(flags.len() as u32).to_be_bytes());
    out.extend_from_slice(flags);
    out
}

/// 把字形对象编码成明文容器头里的预览记录（v1–v7 形态）。
pub fn preview_record_from_glyph(cp: u32, g: &Glyph) -> Vec<u8> {
    let flen = g.points.len() * 2;
    let mut out = Vec::with_capacity(10 + flen * 4 + g.flags.len());
    out.extend_from_slice(&(cp as u16).to_be_bytes());
    out.extend_from_slice(&(flen as u32).to_be_bytes());
    for p in &g.points {
        out.extend_from_slice(&p[0].to_be_bytes());
        out.extend_from_slice(&p[1].to_be_bytes());
    }
    out.extend_from_slice(&(g.flags.len() as u32).to_be_bytes());
    out.extend_from_slice(&g.flags);
    out
}

pub fn encode_glyph(cp: u32, points: &[[f32; 2]], flags: &[u8]) -> Vec<u8> {
    let flen = points.len() * 2;
    let mut out = Vec::with_capacity(10 + flen * 4 + flags.len());
    out.extend_from_slice(&(cp as u16).to_be_bytes());
    out.extend_from_slice(&0u16.to_be_bytes());
    out.extend_from_slice(&(flen as u16).to_be_bytes());
    for p in points {
        out.extend_from_slice(&p[0].to_be_bytes());
        out.extend_from_slice(&p[1].to_be_bytes());
    }
    out.extend_from_slice(&(flags.len() as u32).to_be_bytes());
    out.extend_from_slice(flags);
    out
}

/// 把单字条目转成明文容器头里的预览记录：
/// `[u16 码点][u32 浮点个数][f32...][u32 点数][flags]`
pub fn payload_to_preview_record(cp: u32, raw: &[u8]) -> Option<Vec<u8>> {
    let g = decode_glyph(raw)?;
    let flen = g.points.len() * 2;
    let mut out = Vec::with_capacity(6 + flen * 4 + 4 + g.flags.len());
    out.extend_from_slice(&(cp as u16).to_be_bytes());
    out.extend_from_slice(&(flen as u32).to_be_bytes());
    for p in &g.points {
        out.extend_from_slice(&p[0].to_be_bytes());
        out.extend_from_slice(&p[1].to_be_bytes());
    }
    out.extend_from_slice(&(g.flags.len() as u32).to_be_bytes());
    out.extend_from_slice(&g.flags);
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn entry_names_roundtrip() {
        for cp in [0x2Eu32, 0x4E00, 0x1F600, 0x20000] {
            let name = entry_name(cp);
            assert_eq!(parse_entry_name(&name), Some(cp), "cp={cp:X} name={name}");
        }
        assert_eq!(parse_entry_name("233"), Some(0xE9));
        assert_eq!(parse_entry_name("55357_56832"), Some(0x1F600));
    }

    #[test]
    fn decode_v8_one_stroke() {
        // 宋体 v8 条目：readUTF 名称 + u32 浮点个数 + f32... + u32 点数 + flags
        let mut raw = Vec::new();
        let name = "一".as_bytes();
        raw.extend_from_slice(&(name.len() as u16).to_be_bytes());
        raw.extend_from_slice(name);
        raw.extend_from_slice(&4u32.to_be_bytes());
        for v in [-50.0f32, -100.0, 50.0, -100.0] {
            raw.extend_from_slice(&v.to_be_bytes());
        }
        raw.extend_from_slice(&2u32.to_be_bytes());
        raw.extend_from_slice(&[0, 1]);
        let g = decode_glyph_version(&raw, 8, Some(0x4E00)).unwrap();
        assert_eq!(g.points.len(), 2);
        assert_eq!(g.flags, vec![0, 1]);
    }
}

/// 解析一条预览记录，返回 (码点, 消耗字节数)。
pub fn parse_preview_record(data: &[u8], pos: usize) -> Option<(u32, usize)> {
    if pos + 10 > data.len() {
        return None;
    }
    let cp = u16::from_be_bytes([data[pos], data[pos + 1]]) as u32;
    let nfl = u32::from_be_bytes(data[pos + 2..pos + 6].try_into().ok()?) as usize;
    let nflag_off = pos.checked_add(6)?.checked_add(nfl.checked_mul(4)?)?;
    if nflag_off + 4 > data.len() {
        return None;
    }
    let npts = u32::from_be_bytes(data[nflag_off..nflag_off + 4].try_into().ok()?) as usize;
    let end = nflag_off.checked_add(4)?.checked_add(npts)?;
    if end > data.len() {
        return None;
    }
    Some((cp, end - pos))
}
