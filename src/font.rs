//! 打开/保存 gfont，解析明文或加密容器头。

use crate::format::{decrypt_container, find_zip_offset, PREVIEW_CP, PLAIN_FILE_HDR};
use crate::glyph::{
    decode_glyph_version, encode_glyph, entry_name, parse_entry_name,
    payload_to_preview_record, preview_record_from_glyph, Glyph,
};
use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::io::{Cursor, Read, Write};
use std::path::{Path, PathBuf};

#[derive(Clone, Debug, Serialize, Deserialize, Default)]
pub struct PreviewInfo {
    pub cp: u32,
    pub floats: usize,
    pub points: usize,
}

#[derive(Clone, Debug, Serialize, Deserialize, Default)]
pub struct PlainHeader {
    pub strings: Vec<String>,
    pub x: u16,
    pub count: u16,
    pub pad_a: u16,
    pub pad_b: u16,
    pub previews: Vec<PreviewInfo>,
    pub header_end: usize,
    pub residue: i64,
}

#[derive(Clone, Debug, Serialize, Deserialize, Default)]
pub struct EncryptedHeader {
    pub version: u32,
    pub cipher_len: u32,
    pub plain_len: usize,
    pub signature: String,
    pub font_type: u32,
    pub name: String,
    pub author: String,
    pub desc: String,
    pub x: u32,
    pub count: u32,
    pub extra_utf: Vec<String>,
    pub floats: Vec<f32>,
    pub previews: Vec<PreviewInfo>,
    pub header_end: usize,
    pub residue: i64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Container {
    Plain(PlainHeader),
    Encrypted(EncryptedHeader),
    Unknown { version: u32, reason: String },
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct FontInfo {
    pub path: String,
    pub file_name: String,
    pub file_size: u64,
    pub version: u32,
    pub header: Container,
    pub zip_entries: usize,
    pub zip_offset: usize,
    pub glyphs_with_points: usize,
}

#[derive(Clone)]
pub struct Font {
    pub path: PathBuf,
    pub data: Vec<u8>,
    pub zip_offset: usize,
    pub entries: BTreeMap<u32, Vec<u8>>,
    pub info: FontInfo,
}

fn read_java_utf(buf: &[u8], pos: &mut usize) -> Result<String> {
    if *pos + 2 > buf.len() {
        bail!("readUTF 越界");
    }
    let len = u16::from_be_bytes([buf[*pos], buf[*pos + 1]]) as usize;
    *pos += 2;
    if *pos + len > buf.len() {
        bail!("readUTF 字符串越界");
    }
    let s = String::from_utf8_lossy(&buf[*pos..*pos + len]).into_owned();
    *pos += len;
    Ok(s)
}

fn parse_previews(buf: &[u8], mut pos: usize, version: u32) -> Result<(Vec<PreviewInfo>, usize)> {
    if pos + 4 > buf.len() {
        bail!("缺少预览记录数");
    }
    let n = u32::from_be_bytes(buf[pos..pos + 4].try_into().unwrap()) as usize;
    pos += 4;
    if n > 4096 {
        bail!("预览记录数异常：{n}");
    }
    let mut out = Vec::with_capacity(n);
    for _ in 0..n {
        // v1–v7：预览记录以 u16 码点开头；v8+ 改为 readUTF 的十进制名字；v9+ 名字后多一个 float。
        let cp: u32;
        if version >= 8 {
            let s = read_java_utf(buf, &mut pos)?;
            cp = parse_entry_name(&s).unwrap_or(0);
            if version >= 9 {
                if pos + 4 > buf.len() {
                    bail!("预览记录缺少质量值");
                }
                pos += 4;
            }
        } else {
            if pos + 2 > buf.len() {
                bail!("预览记录被截断");
            }
            cp = u16::from_be_bytes([buf[pos], buf[pos + 1]]) as u32;
            pos += 2;
        }
        if pos + 4 > buf.len() {
            bail!("预览记录被截断");
        }
        let nfl = u32::from_be_bytes(buf[pos..pos + 4].try_into().unwrap()) as usize;
        pos += 4;
        if nfl % 2 != 0 || pos.checked_add(nfl.checked_mul(4).ok_or_else(|| anyhow::anyhow!("预览长度溢出"))?).map(|p| p + 4 > buf.len()).unwrap_or(true) {
            bail!("预览浮点数组越界（{nfl}）");
        }
        pos += nfl * 4;
        let npts = u32::from_be_bytes(buf[pos..pos + 4].try_into().unwrap()) as usize;
        pos += 4;
        // 预览区的标志数组长度不必等于点数（v7 样本里存在 222 点 / 108 字节标志的记录）。
        if pos + npts > buf.len() {
            bail!("预览标志数组越界（{npts}）");
        }
        pos += npts;
        out.push(PreviewInfo { cp, floats: nfl, points: npts });
    }
    Ok((out, pos))
}

fn parse_plain_header(data: &[u8], zip_offset: usize) -> Result<PlainHeader> {
    if data.len() < 13 || &data[8..13] != b"enjoy" {
        bail!("没有 enjoy 明文头");
    }
    let mut pos = 13usize;
    let nstr = u32::from_be_bytes(data[pos..pos + 4].try_into().unwrap()) as usize;
    pos += 4;
    if nstr > 16 {
        bail!("字符串数量异常：{nstr}");
    }
    let mut strings = Vec::new();
    for _ in 0..nstr {
        let len = u16::from_be_bytes(data[pos..pos + 2].try_into().unwrap()) as usize;
        pos += 2;
        if pos + len > data.len() {
            bail!("字符串越界");
        }
        strings.push(String::from_utf8_lossy(&data[pos..pos + len]).into_owned());
        pos += len;
    }
    let x = u16::from_be_bytes(data[pos..pos + 2].try_into().unwrap());
    let pad_a = u16::from_be_bytes(data[pos + 2..pos + 4].try_into().unwrap());
    let count = u16::from_be_bytes(data[pos + 4..pos + 6].try_into().unwrap());
    let pad_b = u16::from_be_bytes(data[pos + 6..pos + 8].try_into().unwrap());
    pos += 8;
    let (previews, end) = parse_previews(data, pos, 3)?;
    let header_end = end - 8; // 相对于容器头起点（文件偏移 8）
    let residue = zip_offset as i64 - end as i64;
    Ok(PlainHeader { strings, x, count, pad_a, pad_b, previews, header_end, residue })
}

fn parse_encrypted_header(data: &[u8], zip_offset: usize) -> Result<EncryptedHeader> {
    let version = u32::from_be_bytes(data[0..4].try_into().unwrap());
    let cipher_len = u32::from_be_bytes(data[4..8].try_into().unwrap());
    if 8 + cipher_len as usize > data.len() {
        bail!("密文长度越界");
    }
    let plain = decrypt_container(&data[8..8 + cipher_len as usize])?;
    let mut pos = 0usize;
    let signature = read_java_utf(&plain, &mut pos)?;
    if pos + 8 > plain.len() {
        bail!("解密结果不像容器头");
    }
    let font_type = u32::from_be_bytes(plain[pos..pos + 4].try_into().unwrap());
    pos += 4;
    let name = read_java_utf(&plain, &mut pos)?;
    let author = read_java_utf(&plain, &mut pos)?;
    let desc = read_java_utf(&plain, &mut pos)?;
    if pos + 8 > plain.len() {
        bail!("解密结果缺少 X/字符数字段");
    }
    let x = u32::from_be_bytes(plain[pos..pos + 4].try_into().unwrap());
    let count = u32::from_be_bytes(plain[pos + 4..pos + 8].try_into().unwrap());
    pos += 8;
    let mut extra_utf = Vec::new();
    let mut floats = Vec::new();
    if version >= 2 && pos + 2 <= plain.len() {
        extra_utf.push(read_java_utf(&plain, &mut pos)?);
    }
    if version >= 4 && pos + 2 <= plain.len() {
        let skip = u16::from_be_bytes(plain[pos..pos + 2].try_into().unwrap()) as usize;
        pos = (pos + 2 + skip).min(plain.len());
    }
    if version >= 7 && pos + 2 <= plain.len() {
        extra_utf.push(read_java_utf(&plain, &mut pos)?);
    }
    if version >= 9 && pos + 24 <= plain.len() {
        for _ in 0..6 {
            floats.push(f32::from_be_bytes(plain[pos..pos + 4].try_into().unwrap()));
            pos += 4;
        }
    }
    let preview_start = 8 + cipher_len as usize;
    let (previews, end) = parse_previews(data, preview_start, version)?;
    let header_end = end - 8;
    let residue = zip_offset as i64 - end as i64;
    Ok(EncryptedHeader {
        version,
        cipher_len,
        plain_len: plain.len(),
        signature,
        font_type,
        name,
        author,
        desc,
        x,
        count,
        extra_utf,
        floats,
        previews,
        header_end,
        residue,
    })
}

pub fn list_zip_candidates(data: &[u8]) -> Vec<usize> {
    let mut out = Vec::new();
    let mut i = 0;
    while i + 4 <= data.len() {
        if &data[i..i + 4] == b"PK\x03\x04" {
            out.push(i);
        }
        i += 1;
    }
    out
}

fn open_zip_at(data: &[u8], off: usize) -> Option<BTreeMap<u32, Vec<u8>>> {
    let mut archive = zip::ZipArchive::new(Cursor::new(&data[off..])).ok()?;
    let mut entries = BTreeMap::new();
    for i in 0..archive.len() {
        let mut f = archive.by_index(i).ok()?;
        let name = f.name().to_string();
        let Some(cp) = parse_entry_name(&name) else { continue };
        let mut buf = Vec::with_capacity(f.size() as usize);
        f.read_to_end(&mut buf).ok()?;
        entries.insert(cp, buf);
    }
    if entries.is_empty() {
        None
    } else {
        Some(entries)
    }
}

/// 先信 EOCD 反推的偏移；失败时退回扫描 `PK\x03\x04` 并挑出条目最多的候选。
fn load_zip(data: &[u8]) -> Result<(usize, BTreeMap<u32, Vec<u8>>)> {
    if let Some(off) = find_zip_offset(data) {
        if let Some(entries) = open_zip_at(data, off) {
            return Ok((off, entries));
        }
    }
    let mut best: Option<(usize, BTreeMap<u32, Vec<u8>>)> = None;
    for off in list_zip_candidates(data) {
        if let Some(entries) = open_zip_at(data, off) {
            let better = best.as_ref().map(|(_, e)| entries.len() > e.len()).unwrap_or(true);
            if better {
                best = Some((off, entries));
            }
        }
    }
    best.context("找不到可读的 ZIP 字形区")
}

/// 只解析容器头（不读 ZIP 内容），供目录扫描使用。
pub fn parse_container(data: &[u8], zip_offset: usize) -> Container {
    let version = if data.len() >= 4 {
        u32::from_be_bytes(data[0..4].try_into().unwrap())
    } else {
        0
    };
    if data.len() >= 13 && &data[8..13] == b"enjoy" {
        match parse_plain_header(data, zip_offset) {
            Ok(h) => Container::Plain(h),
            Err(e) => Container::Unknown { version, reason: format!("明文头解析失败：{e}") },
        }
    } else if version >= 5 {
        match parse_encrypted_header(data, zip_offset) {
            Ok(h) => Container::Encrypted(h),
            Err(e) => Container::Unknown { version, reason: format!("加密头解析失败：{e}") },
        }
    } else {
        Container::Unknown { version, reason: "未知容器头格式".to_string() }
    }
}

/// 只读 ZIP 中央目录里的条目名，不解压字形，列出全部十进制码点。
pub fn zip_codepoints(data: &[u8], zip_offset: usize) -> Vec<u32> {
    let mut out = Vec::new();
    if let Ok(archive) = zip::ZipArchive::new(Cursor::new(&data[zip_offset..])) {
        for name in archive.file_names() {
            if let Some(cp) = parse_entry_name(name) {
                out.push(cp);
            }
        }
    }
    out
}

impl Font {
    pub fn open(path: &Path) -> Result<Font> {
        let data = std::fs::read(path).with_context(|| format!("读取 {}", path.display()))?;
        let (zip_offset, entries) = load_zip(&data)?;
        let version = if data.len() >= 4 {
            u32::from_be_bytes(data[0..4].try_into().unwrap())
        } else {
            0
        };
        let header = parse_container(&data, zip_offset);
        let glyphs_with_points = entries
            .iter()
            .filter(|(cp, r)| decode_glyph_version(r, version, Some(**cp)).is_some())
            .count();
        let info = FontInfo {
            path: path.display().to_string(),
            file_name: path.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default(),
            file_size: data.len() as u64,
            version,
            header,
            zip_entries: entries.len(),
            zip_offset,
            glyphs_with_points,
        };
        Ok(Font { path: path.to_path_buf(), data, zip_offset, entries, info })
    }

    pub fn glyph(&self, cp: u32) -> Option<Glyph> {
        let raw = self.entries.get(&cp)?;
        decode_glyph_version(raw, self.info.version, Some(cp))
    }

    pub fn glyphs(&self, cps: &[u32]) -> Vec<Glyph> {
        cps.iter().filter_map(|cp| self.glyph(*cp)).collect()
    }

    pub fn display_name(&self) -> String {
        match &self.info.header {
            Container::Plain(h) => h.strings.first().cloned().unwrap_or_default(),
            Container::Encrypted(h) => h.name.clone(),
            Container::Unknown { .. } => self.info.file_name.clone(),
        }
    }

    pub fn author(&self) -> String {
        match &self.info.header {
            Container::Plain(h) => h.strings.get(1).cloned().unwrap_or_default(),
            Container::Encrypted(h) => h.author.clone(),
            Container::Unknown { .. } => String::new(),
        }
    }

    pub fn desc(&self) -> String {
        match &self.info.header {
            Container::Plain(h) => h.strings.get(2).cloned().unwrap_or_default(),
            Container::Encrypted(h) => h.desc.clone(),
            Container::Unknown { .. } => String::new(),
        }
    }

    pub fn x_ref(&self) -> u32 {
        match &self.info.header {
            Container::Plain(h) => h.x as u32,
            Container::Encrypted(h) => h.x,
            Container::Unknown { .. } => 0,
        }
    }

    pub fn codepoints(&self) -> Vec<u32> {
        self.entries.keys().copied().collect()
    }
}

fn encode_plain_header(
    name: &str,
    author: &str,
    desc: &str,
    x_ref: u16,
    entry_count: usize,
    preview_records: &[Vec<u8>],
) -> Vec<u8> {
    let mut hdr = Vec::new();
    hdr.extend_from_slice(b"enjoy");
    hdr.extend_from_slice(&4u32.to_be_bytes());
    for s in [name, author, desc, ""] {
        let b = s.as_bytes();
        hdr.extend_from_slice(&(b.len() as u16).to_be_bytes());
        hdr.extend_from_slice(b);
    }
    hdr.extend_from_slice(&x_ref.to_be_bytes());
    hdr.extend_from_slice(&0u16.to_be_bytes());
    hdr.extend_from_slice(&(entry_count as u16).to_be_bytes());
    hdr.extend_from_slice(&0u16.to_be_bytes());
    hdr.extend_from_slice(&(preview_records.len() as u32).to_be_bytes());
    for rec in preview_records {
        hdr.extend_from_slice(rec);
    }
    hdr
}

/// 生成明文容器头（从第一个 `enjoy` 字节起，不含 8 字节文件头）。用于 v1–v7 条目。
pub fn build_plain_header(
    name: &str,
    author: &str,
    desc: &str,
    x_ref: u16,
    entries: &BTreeMap<u32, Vec<u8>>,
) -> Vec<u8> {
    let recs: Vec<Vec<u8>> = PREVIEW_CP
        .iter()
        .copied()
        .filter(|cp| entries.contains_key(cp))
        .filter_map(|cp| payload_to_preview_record(cp, &entries[&cp]))
        .collect();
    encode_plain_header(name, author, desc, x_ref, entries.len(), &recs)
}

/// 用已解码的字形生成明文头（兼容从 v8/v9 来源迁移过来的条目）。
pub fn build_plain_header_from_glyphs(
    name: &str,
    author: &str,
    desc: &str,
    x_ref: u16,
    entries: &BTreeMap<u32, Vec<u8>>,
    previews: &[(u32, Glyph)],
) -> Vec<u8> {
    let recs: Vec<Vec<u8>> = previews.iter().map(|(cp, g)| preview_record_from_glyph(*cp, g)).collect();
    encode_plain_header(name, author, desc, x_ref, entries.len(), &recs)
}

pub fn build_zip(entries: &BTreeMap<u32, Vec<u8>>) -> Result<Vec<u8>> {
    let mut zw = zip::ZipWriter::new(Cursor::new(Vec::new()));
    // 固定为 DOS 最小时间并关闭 zip64，避免每条目附加 9 字节扩展时间戳字段。
    let opts = zip::write::SimpleFileOptions::default()
        .compression_method(zip::CompressionMethod::Deflated)
        .last_modified_time(zip::DateTime::from_date_and_time(1980, 1, 1, 0, 0, 0).unwrap());
    for (cp, raw) in entries {
        zw.start_file(entry_name(*cp), opts)?;
        zw.write_all(raw)?;
    }
    let cursor = zw.finish()?;
    Ok(cursor.into_inner())
}

/// 重新打包：保持 8 字节文件头 + 明文容器头 + 新 ZIP。
pub fn write_plain_font(
    path: &Path,
    name: &str,
    author: &str,
    desc: &str,
    x_ref: u16,
    entries: &BTreeMap<u32, Vec<u8>>,
) -> Result<Vec<u8>> {
    let header = build_plain_header(name, author, desc, x_ref, entries);
    let zip = build_zip(entries)?;
    let mut blob = Vec::with_capacity(8 + header.len() + zip.len());
    blob.extend_from_slice(&PLAIN_FILE_HDR);
    blob.extend_from_slice(&header);
    blob.extend_from_slice(&zip);
    std::fs::write(path, &blob).with_context(|| format!("写入 {}", path.display()))?;
    Ok(blob)
}

/// 重新打包并显式提供预览字形（用于目标条目可能来自 v8/v9 的补全流程）。
pub fn write_plain_font_with_glyphs(
    path: &Path,
    name: &str,
    author: &str,
    desc: &str,
    x_ref: u16,
    entries: &BTreeMap<u32, Vec<u8>>,
    previews: &[(u32, Glyph)],
) -> Result<Vec<u8>> {
    let header = build_plain_header_from_glyphs(name, author, desc, x_ref, entries, previews);
    let zip = build_zip(entries)?;
    let mut blob = Vec::with_capacity(8 + header.len() + zip.len());
    blob.extend_from_slice(&PLAIN_FILE_HDR);
    blob.extend_from_slice(&header);
    blob.extend_from_slice(&zip);
    std::fs::write(path, &blob).with_context(|| format!("写入 {}", path.display()))?;
    Ok(blob)
}

/// 明文头原地改 X（等长），返回完整新文件字节。
pub fn patch_plain_x(font: &Font, new_x: u16) -> Result<Vec<u8>> {
    let Container::Plain(h) = &font.info.header else {
        bail!("不是明文容器头，无法按明文偏移改写");
    };
    // 定位 X：8 + 5 + 4 + 各字符串 (2+len)
    let mut pos = 8 + 5 + 4;
    for s in &h.strings {
        pos += 2 + s.len();
    }
    let mut out = font.data.clone();
    out[pos..pos + 2].copy_from_slice(&new_x.to_be_bytes());
    Ok(out)
}

/// 改写 X：明文头按字段偏移改写；加密头解密后改写再等长加回。
pub fn patch_x(font: &Font, new_x: u32) -> Result<Vec<u8>> {
    match &font.info.header {
        Container::Plain(_) => patch_plain_x(font, new_x as u16),
        Container::Encrypted(h) => {
            let cipher_len = h.cipher_len as usize;
            let mut plain = decrypt_container(&font.data[8..8 + cipher_len])?;
            let mut pos = 0usize;
            let _ = read_java_utf(&plain, &mut pos)?; // 签名
            pos += 4; // 字体类型
            let _ = read_java_utf(&plain, &mut pos)?; // 名字
            let _ = read_java_utf(&plain, &mut pos)?; // 作者
            let _ = read_java_utf(&plain, &mut pos)?; // 描述
            if pos + 4 > plain.len() {
                bail!("加密头里找不到 X 字段");
            }
            plain[pos..pos + 4].copy_from_slice(&new_x.to_be_bytes());
            let cipher = crate::format::encrypt_container(&plain);
            if cipher.len() != cipher_len {
                bail!("重加密后长度变化（{} → {}），放弃回写", cipher_len, cipher.len());
            }
            let mut out = font.data.clone();
            out[8..8 + cipher_len].copy_from_slice(&cipher);
            Ok(out)
        }
        Container::Unknown { version, reason } => {
            bail!("无法改写未知容器头（version={version}：{reason}）")
        }
    }
}

/// 明文头改元数据（名字/作者/描述/X）。ZIP 字节原样保留。
pub fn rewrite_plain_metadata(
    font: &Font,
    name: &str,
    author: &str,
    desc: &str,
    x_ref: u16,
) -> Result<Vec<u8>> {
    if !matches!(font.info.header, Container::Plain(_)) {
        bail!("只有明文容器头支持改名字/作者/描述");
    }
    let previews: Vec<(u32, Glyph)> = PREVIEW_CP
        .iter()
        .copied()
        .filter(|cp| font.entries.contains_key(cp))
        .filter_map(|cp| font.glyph(cp).map(|g| (cp, g)))
        .collect();
    let header = build_plain_header_from_glyphs(name, author, desc, x_ref, &font.entries, &previews);
    let zip = &font.data[font.zip_offset..];
    let mut out = Vec::with_capacity(8 + header.len() + zip.len());
    out.extend_from_slice(&PLAIN_FILE_HDR);
    out.extend_from_slice(&header);
    out.extend_from_slice(zip);
    Ok(out)
}

pub fn encode_entry(cp: u32, g: &Glyph) -> Vec<u8> {
    encode_glyph(cp, &g.points, &g.flags)
}
