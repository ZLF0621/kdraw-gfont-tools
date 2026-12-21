//! 校验产物与扫描字库目录。

use crate::fill::is_cjk;
use crate::font::{Container, Font};
use crate::glyph::decode_glyph;
use anyhow::Result;
use serde::{Deserialize, Serialize};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

pub const MATH_CP: &[u32] = &[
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
];

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Gate {
    pub name: String,
    pub label: String,
    pub ok: bool,
    pub detail: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct VerifyReport {
    pub product: String,
    pub target: Option<String>,
    pub display_name: String,
    pub version: u32,
    pub header_kind: String,
    pub x: u32,
    pub x_in_header: u32,
    pub count_header: u32,
    pub zip_entries: usize,
    pub preview_count: usize,
    pub header_residue: i64,
    pub zip_ok: bool,
    pub zip_error: Option<String>,
    pub originals_kept: Option<bool>,
    pub changed_or_missing: usize,
    pub added: usize,
    pub cjk_added: usize,
    pub math_have: usize,
    pub math_total: usize,
    pub missing_math: Vec<u32>,
    pub sym_over_hanzi: Option<f64>,
    pub own_sym_over_hanzi: Option<f64>,
    pub hanzi_height_median: Option<f64>,
    pub gates: Vec<Gate>,
}

fn zip_integrity(font: &Font) -> (bool, Option<String>) {
    let slice = &font.data[font.zip_offset..];
    let mut archive = match zip::ZipArchive::new(std::io::Cursor::new(slice)) {
        Ok(a) => a,
        Err(e) => return (false, Some(e.to_string())),
    };
    for i in 0..archive.len() {
        match archive.by_index(i) {
            Ok(mut f) => {
                let name = f.name().to_string();
                let mut sink = Vec::new();
                if let Err(e) = f.read_to_end(&mut sink) {
                    return (false, Some(format!("{name}: {e}")));
                }
            }
            Err(e) => return (false, Some(e.to_string())),
        }
    }
    (true, None)
}

fn hanzi_height(font: &Font) -> Option<f64> {
    let mut hs = Vec::new();
    for cp in font.entries.keys().copied().filter(|cp| (0x4E00..=0x9FFF).contains(cp)) {
        if let Some(g) = font.glyph(cp) {
            if g.points.len() >= 4 {
                if let Some((_, h, _, _)) = crate::fill::metrics(&g) {
                    hs.push(h);
                }
            }
        }
    }
    crate::fill::median(&mut hs)
}

fn math_ratio(font: &Font, hanzi_med: Option<f64>) -> Option<f64> {
    let base = hanzi_med?;
    let mut ratios = Vec::new();
    for cp in MATH_CP {
        if let Some(g) = font.glyph(*cp) {
            if g.points.len() > 1 {
                if let Some((_, h, _, _)) = crate::fill::metrics(&g) {
                    ratios.push(h / base);
                }
            }
        }
    }
    crate::fill::median(&mut ratios)
}

pub fn verify(product_path: &Path, target_path: Option<&Path>) -> Result<VerifyReport> {
    let product = Font::open(product_path)?;
    let target = match target_path {
        Some(p) => Some(Font::open(p)?),
        None => None,
    };
    let (header_kind, residue, count_header, preview_count) = match &product.info.header {
        Container::Plain(h) => ("plain".to_string(), h.residue, h.count as u32, h.previews.len()),
        Container::Encrypted(h) => {
            ("encrypted".to_string(), h.residue, h.count, h.previews.len())
        }
        Container::Unknown { .. } => ("unknown".to_string(), -1, 0, 0),
    };
    let (zip_ok, zip_error) = zip_integrity(&product);
    let (originals_kept, changed_or_missing, added, cjk_added) = if let Some(t) = &target {
        let changed = t
            .entries
            .iter()
            .filter(|(cp, raw)| match product.entries.get(*cp) {
                None => true,
                Some(pr) if pr == *raw => false,
                // 跨容器版本（v8+ → 明文 v3）时条目 raw 会转码，改为比较解码后的点与标志。
                Some(_) if t.info.version != product.info.version => {
                    match (t.glyph(**cp), product.glyph(**cp)) {
                        (Some(a), Some(b)) => a.points != b.points || a.flags != b.flags,
                        _ => true,
                    }
                }
                Some(_) => true,
            })
            .count();
        let added_cps: Vec<u32> =
            product.entries.keys().copied().filter(|cp| !t.entries.contains_key(cp)).collect();
        let cjk = added_cps.iter().filter(|cp| is_cjk(**cp)).count();
        (Some(changed == 0), changed, added_cps.len(), cjk)
    } else {
        (None, 0, 0, 0)
    };
    let math_have = MATH_CP.iter().filter(|cp| product.entries.contains_key(cp)).count();
    let missing_math: Vec<u32> =
        MATH_CP.iter().copied().filter(|cp| !product.entries.contains_key(cp)).collect();
    let hh = hanzi_height(&product);
    let sym_over_hanzi = math_ratio(&product, hh);
    let own_sym_over_hanzi = target.as_ref().and_then(|t| math_ratio(t, hanzi_height(t)));
    let header_clean = residue == 0;
    let count_ok = count_header as usize == product.entries.len();
    let cjk_ok = cjk_added == 0;
    let original_ok = originals_kept.unwrap_or(true);
    let mut gates = vec![
        Gate {
            name: "header".into(),
            label: "头零残余".into(),
            ok: header_clean,
            detail: if header_clean {
                "容器头正好在 ZIP 起点结束".into()
            } else {
                format!("残余 {residue} B")
            },
        },
        Gate {
            name: "zip".into(),
            label: "ZIP 完整".into(),
            ok: zip_ok,
            detail: zip_error.clone().unwrap_or_else(|| "全部条目 CRC 通过".into()),
        },
        Gate {
            name: "count".into(),
            label: "条目数一致".into(),
            ok: count_ok,
            detail: format!("头内 {} / ZIP {}", count_header, product.entries.len()),
        },
    ];
    if target.is_some() {
        gates.push(Gate {
            name: "originals".into(),
            label: "原有条目未改".into(),
            ok: original_ok,
            detail: if !original_ok {
                format!("{} 条被改或缺失", changed_or_missing)
            } else if target.as_ref().map(|t| t.info.version != product.info.version).unwrap_or(false) {
                "跨版本转码：解码后的笔画与标志一致".into()
            } else {
                "逐字节一致".into()
            },
        });
        gates.push(Gate {
            name: "cjk".into(),
            label: "未增补汉字".into(),
            ok: cjk_ok,
            detail: format!("新增中的汉字 {cjk_added} 条"),
        });
    }
    Ok(VerifyReport {
        product: product.info.file_name.clone(),
        target: target.as_ref().map(|t| t.info.file_name.clone()),
        display_name: product.display_name(),
        version: product.info.version,
        header_kind,
        x: product.x_ref(),
        x_in_header: product.x_ref(),
        count_header,
        zip_entries: product.entries.len(),
        preview_count,
        header_residue: residue,
        zip_ok,
        zip_error,
        originals_kept,
        changed_or_missing,
        added,
        cjk_added,
        math_have,
        math_total: MATH_CP.len(),
        missing_math,
        sym_over_hanzi,
        own_sym_over_hanzi,
        hanzi_height_median: hh,
        gates,
    })
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct LibraryFont {
    pub path: String,
    pub file_name: String,
    pub display_name: String,
    pub entries: usize,
    pub math_have: usize,
    pub math_total: usize,
    pub header_kind: String,
    pub version: u32,
    pub x: u32,
    pub file_size: u64,
    pub modified: u64,
    pub has_cjk: bool,
}

pub fn scan_dir(dir: &Path) -> Result<Vec<LibraryFont>> {
    let mut out = Vec::new();
    let rd = match std::fs::read_dir(dir) {
        Ok(r) => r,
        Err(_) => return Ok(out),
    };
    let mut files: Vec<PathBuf> = rd
        .filter_map(|e| e.ok().map(|e| e.path()))
        .filter(|p| p.extension().map(|e| e.eq_ignore_ascii_case("gfont")).unwrap_or(false))
        .collect();
    files.sort();
    for path in files {
        let Ok(data) = std::fs::read(&path) else { continue };
        let Some(zip_off) = crate::format::find_zip_offset(&data) else { continue };
        let header = crate::font::parse_container(&data, zip_off);
        let cps = crate::font::zip_codepoints(&data, zip_off);
        let set: std::collections::HashSet<u32> = cps.iter().copied().collect();
        let version = if data.len() >= 4 { u32::from_be_bytes(data[0..4].try_into().unwrap()) } else { 0 };
        let header_kind = match &header {
            Container::Plain(_) => "plain",
            Container::Encrypted(_) => "encrypted",
            Container::Unknown { .. } => "unknown",
        };
        let (display_name, x) = match &header {
            Container::Plain(h) => (h.strings.first().cloned().unwrap_or_default(), h.x as u32),
            Container::Encrypted(h) => (h.name.clone(), h.x),
            Container::Unknown { .. } => {
                (path.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default(), 0)
            }
        };
        let meta = std::fs::metadata(&path).ok();
        let modified = meta
            .as_ref()
            .and_then(|m| m.modified().ok())
            .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
            .map(|d| d.as_secs())
            .unwrap_or(0);
        let has_cjk = set.iter().any(|cp| (0x4E00..=0x9FFF).contains(cp));
        out.push(LibraryFont {
            path: path.display().to_string(),
            file_name: path.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default(),
            display_name: if display_name.is_empty() {
                path.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default()
            } else {
                display_name
            },
            entries: cps.len(),
            math_have: MATH_CP.iter().filter(|cp| set.contains(cp)).count(),
            math_total: MATH_CP.len(),
            header_kind: header_kind.to_string(),
            version,
            x,
            file_size: data.len() as u64,
            modified,
            has_cjk,
        });
    }
    Ok(out)
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct CoverageMatrix {
    pub fonts: Vec<String>,
    pub rows: Vec<CoverageRow>,
    pub target: Option<String>,
    pub missing: Vec<MissingSymbol>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct CoverageRow {
    pub font: String,
    pub have: Vec<bool>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct MissingSymbol {
    pub cp: u32,
    pub donors: Vec<String>,
}

pub fn coverage_matrix(dir: &Path, target: Option<&str>) -> Result<CoverageMatrix> {
    // 只读中央目录里的条目名，不解压字形；20 多个字库也能即时返回。
    let mut fonts: Vec<(String, std::collections::HashSet<u32>)> = Vec::new();
    for entry in std::fs::read_dir(dir)?.filter_map(|e| e.ok()) {
        let p = entry.path();
        if p.extension().map(|e| e.eq_ignore_ascii_case("gfont")).unwrap_or(false) {
            let Ok(data) = std::fs::read(&p) else { continue };
            let Some(off) = crate::format::find_zip_offset(&data) else { continue };
            let set: std::collections::HashSet<u32> = crate::font::zip_codepoints(&data, off).into_iter().collect();
            let name = p.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
            fonts.push((name, set));
        }
    }
    fonts.sort_by(|a, b| a.0.cmp(&b.0));
    let rows: Vec<CoverageRow> = fonts
        .iter()
        .map(|(n, set)| CoverageRow {
            font: n.clone(),
            have: MATH_CP.iter().map(|cp| set.contains(cp)).collect(),
        })
        .collect();
    let target_idx = target.and_then(|t| fonts.iter().position(|(n, _)| n == t));
    let missing = if let Some(i) = target_idx {
        MATH_CP
            .iter()
            .enumerate()
            .filter(|(ri, _)| !rows[i].have[*ri])
            .map(|(ri, cp)| MissingSymbol {
                cp: *cp,
                donors: rows
                    .iter()
                    .enumerate()
                    .filter(|(j, r)| *j != i && r.have[ri])
                    .map(|(_, r)| r.font.clone())
                    .collect(),
            })
            .collect()
    } else {
        Vec::new()
    };
    Ok(CoverageMatrix {
        fonts: fonts.iter().map(|(n, _)| n.clone()).collect(),
        rows,
        target: target.map(|s| s.to_string()),
        missing,
    })
}

pub fn decode_raw(raw: &[u8]) -> Option<crate::glyph::Glyph> {
    decode_glyph(raw)
}
