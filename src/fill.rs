//! 符号补全：按共有汉字拟合缩放/平移，把捐助库的白名单非汉字字形搬到目标库。

use crate::font::{build_zip, write_plain_font_with_glyphs, Container, Font};
use crate::glyph::{decode_glyph, encode_glyph_version, Glyph};
use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::path::Path;

/// 判为「汉字」的区段：这些不补，避免中文混入第二种手写风格。
pub const CJK_RANGES: &[(u32, u32)] = &[
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2FA1F),
    (0x3000, 0x303F),
    (0xFF00, 0xFFEF),
];

/// 允许补入的符号/标点/拉丁/希腊/数学区段，排除泰文藏文假名 emoji 私用区。
pub const KEEP_RANGES: &[(u32, u32)] = &[
    (0x0020, 0x007F),
    (0x00A0, 0x00FF),
    (0x0100, 0x024F),
    (0x0370, 0x03FF),
    (0x2000, 0x206F),
    (0x2070, 0x209F),
    (0x20A0, 0x20CF),
    (0x2100, 0x214F),
    (0x2150, 0x218F),
    (0x2190, 0x21FF),
    (0x2200, 0x22FF),
    (0x2300, 0x23FF),
    (0x2460, 0x24FF),
    (0x25A0, 0x25FF),
    (0x2600, 0x26FF),
    (0x2900, 0x297F),
    (0x2980, 0x29FF),
    (0x2A00, 0x2AFF),
    (0x2B00, 0x2BFF),
    (0x3000, 0x303F),
    (0xFE30, 0xFE4F),
    (0xFE50, 0xFE6F),
    (0xFF00, 0xFFEF),
];

pub fn in_ranges(cp: u32, ranges: &[(u32, u32)]) -> bool {
    ranges.iter().any(|(a, b)| *a <= cp && cp <= *b)
}

pub fn is_cjk(cp: u32) -> bool {
    in_ranges(cp, CJK_RANGES)
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct FillOptions {
    pub target: String,
    pub donor: String,
    pub out: String,
    #[serde(default)]
    pub name: Option<String>,
    #[serde(default)]
    pub x: Option<u32>,
    #[serde(default)]
    pub author: Option<String>,
    #[serde(default)]
    pub desc: Option<String>,
    #[serde(default)]
    pub scale: Option<f64>,
    #[serde(default)]
    pub keep_header: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Fit {
    pub s: f64,
    pub ox: f64,
    pub oy: f64,
    pub n: usize,
    pub ratio_med: f64,
    pub ratio_lo: f64,
    pub ratio_hi: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct FillReport {
    pub target: String,
    pub donor: String,
    pub donor_standard_symbols: usize,
    pub out: String,
    pub name: String,
    pub author: String,
    pub x: u32,
    pub keep_header: bool,
    pub entries_before: usize,
    pub entries_after: usize,
    pub added: usize,
    pub skipped: usize,
    pub fit: Fit,
    pub size: usize,
    pub added_cps: Vec<u32>,
    pub preview_records: usize,
}

pub fn median(values: &mut [f64]) -> Option<f64> {
    if values.is_empty() {
        return None;
    }
    values.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = values.len();
    if n % 2 == 1 {
        Some(values[n / 2])
    } else {
        Some((values[n / 2 - 1] + values[n / 2]) / 2.0)
    }
}

/// (宽, 高, 中心 x, 中心 y)。全部用双精度，与 Python 版的 float 行为一致。
pub(crate) fn metrics(g: &Glyph) -> Option<(f64, f64, f64, f64)> {
    if g.points.is_empty() {
        return None;
    }
    let (mut min_x, mut max_x) = (f64::INFINITY, f64::NEG_INFINITY);
    let (mut min_y, mut max_y) = (f64::INFINITY, f64::NEG_INFINITY);
    for p in &g.points {
        let x = p[0] as f64;
        let y = p[1] as f64;
        min_x = min_x.min(x);
        max_x = max_x.max(x);
        min_y = min_y.min(y);
        max_y = max_y.max(y);
    }
    Some((max_x - min_x, max_y - min_y, (max_x + min_x) / 2.0, (max_y + min_y) / 2.0))
}

pub fn fit_transform(target: &Font, donor: &Font, scale_override: Option<f64>) -> Result<Fit> {
    let mut pairs: Vec<((f64, f64, f64, f64), (f64, f64, f64, f64))> = Vec::new();
    for cp in target.entries.keys() {
        if !is_cjk(*cp) {
            continue;
        }
        let Some(dcp) = donor.entries.get(cp) else { continue };
        let (Some(tg), Some(dg)) = (target.glyph(*cp), decode_glyph(dcp)) else { continue };
        if tg.points.len() < 4 || dg.points.len() < 4 {
            continue;
        }
        pairs.push((metrics(&tg).unwrap(), metrics(&dg).unwrap()));
    }
    if pairs.len() < 50 {
        bail!("共有汉字样本不足（{}），无法标定", pairs.len());
    }
    let mut svals = Vec::new();
    for (tm, dm) in &pairs {
        if dm.0 > 1.0 && dm.1 > 1.0 {
            svals.push((tm.0 * tm.1 / (dm.0 * dm.1)).sqrt());
        }
    }
    let s = scale_override.unwrap_or(median(&mut svals).context("没有可用缩放样本")?);
    let mut oxs: Vec<f64> = pairs.iter().map(|(tm, dm)| tm.2 - s * dm.2).collect();
    let mut oys: Vec<f64> = pairs.iter().map(|(tm, dm)| tm.3 - s * dm.3).collect();
    let ox = median(&mut oxs).unwrap();
    let oy = median(&mut oys).unwrap();
    let mut ratios: Vec<f64> =
        pairs.iter().filter(|(tm, _)| tm.0 > 1.0).map(|(tm, dm)| dm.0 * s / tm.0).collect();
    ratios.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let ratio_med = median(&mut ratios.clone()).unwrap_or(1.0);
    let lo = ratios.get((ratios.len() as f64 * 0.05) as usize).copied().unwrap_or(ratio_med);
    let hi = ratios
        .get(((ratios.len() as f64 * 0.95) as usize).min(ratios.len().saturating_sub(1)))
        .copied()
        .unwrap_or(ratio_med);
    Ok(Fit { s, ox, oy, n: pairs.len(), ratio_med, ratio_lo: lo, ratio_hi: hi })
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct FillPlan {
    pub target: String,
    pub donor: String,
    pub target_display_name: String,
    pub donor_display_name: String,
    pub target_entries: usize,
    pub donor_standard_symbols: usize,
    pub missing_standard: Vec<u32>,
    pub addable: Vec<u32>,
    pub skipped: usize,
    pub entries_after: usize,
    pub fit: Fit,
    pub math_have_before: usize,
    pub math_have_after: usize,
    pub math_total: usize,
    pub still_missing_math: Vec<u32>,
    pub default_name: String,
    pub default_author: String,
    pub default_desc: String,
    pub default_x: u32,
    pub target_x: u32,
    pub donor_entries: usize,
}

/// 只读预检：计算标定、将要补入的符号、补后数学符号覆盖。
pub fn plan(target_path: &Path, donor_path: &Path, scale_override: Option<f64>) -> Result<FillPlan> {
    let target = Font::open(target_path)?;
    let donor = Font::open(donor_path)?;
    let standard: Vec<u32> = donor
        .entries
        .keys()
        .copied()
        .filter(|cp| !is_cjk(*cp) && in_ranges(*cp, KEEP_RANGES))
        .collect();
    let fit = fit_transform(&target, &donor, scale_override)?;
    let mut missing_standard = Vec::new();
    let mut addable = Vec::new();
    let mut skipped = 0usize;
    for cp in &standard {
        if target.entries.contains_key(cp) {
            continue;
        }
        missing_standard.push(*cp);
        match donor.glyph(*cp) {
            Some(g) if !g.points.is_empty() => addable.push(*cp),
            _ => skipped += 1,
        }
    }
    let after: std::collections::BTreeSet<u32> =
        target.entries.keys().copied().chain(addable.iter().copied()).collect();
    let math_have_before = crate::verify::MATH_CP.iter().filter(|cp| target.entries.contains_key(cp)).count();
    let math_have_after = crate::verify::MATH_CP.iter().filter(|cp| after.contains(cp)).count();
    let still_missing_math = crate::verify::MATH_CP
        .iter()
        .copied()
        .filter(|cp| !after.contains(cp))
        .collect();
    let default_name = format!("{}加符号", target.display_name());
    let default_author = {
        let a = target.author();
        if a.is_empty() { "奎享雕刻".to_string() } else { a }
    };
    Ok(FillPlan {
        target: target.info.file_name.clone(),
        donor: donor.info.file_name.clone(),
        target_display_name: target.display_name(),
        donor_display_name: donor.display_name(),
        target_entries: target.entries.len(),
        donor_standard_symbols: standard.len(),
        missing_standard,
        addable,
        skipped,
        entries_after: after.len(),
        fit,
        math_have_before,
        math_have_after,
        math_total: crate::verify::MATH_CP.len(),
        still_missing_math,
        default_name,
        default_author,
        default_desc: target.desc(),
        default_x: if target.x_ref() > 0 { target.x_ref() } else { 800 },
        target_x: target.x_ref(),
        donor_entries: donor.entries.len(),
    })
}

pub fn fill(opts: &FillOptions) -> Result<FillReport> {
    let target = Font::open(Path::new(&opts.target))?;
    let donor = Font::open(Path::new(&opts.donor))?;
    let standard: Vec<u32> = donor
        .entries
        .keys()
        .copied()
        .filter(|cp| !is_cjk(*cp) && in_ranges(*cp, KEEP_RANGES))
        .collect();
    let fit = fit_transform(&target, &donor, opts.scale)?;
    let (s, ox, oy) = (fit.s, fit.ox, fit.oy);
    // 保留原头时沿用目标的条目版本；重建明文头（v3）时，v8+ 条目必须转码成旧结构，否则软件读不了。
    let out_version = if opts.keep_header { target.info.version } else { 3 };

    let mut entries: BTreeMap<u32, Vec<u8>> = if target.info.version >= 8 && !opts.keep_header {
        target
            .entries
            .iter()
            .filter_map(|(cp, _)| {
                target
                    .glyph(*cp)
                    .map(|g| (*cp, encode_glyph_version(*cp, &g.points, &g.flags, 3)))
            })
            .collect()
    } else {
        target.entries.clone()
    };
    let mut added_cps = Vec::new();
    let mut skipped = 0usize;
    for cp in &standard {
        if entries.contains_key(cp) {
            continue;
        }
        let Some(g) = donor.glyph(*cp) else {
            skipped += 1;
            continue;
        };
        if g.points.is_empty() {
            skipped += 1;
            continue;
        }
        let pts: Vec<[f32; 2]> =
            g.points.iter().map(|p| [(p[0] as f64 * s + ox) as f32, (p[1] as f64 * s + oy) as f32]).collect();
        entries.insert(*cp, encode_glyph_version(*cp, &pts, &g.flags, out_version));
        added_cps.push(*cp);
    }
    if added_cps.iter().any(|cp| is_cjk(*cp)) {
        bail!("内部错误：汉语区段被误补");
    }

    let name = opts
        .name
        .clone()
        .filter(|n| !n.is_empty())
        .unwrap_or_else(|| {
            Path::new(&opts.target)
                .file_stem()
                .map(|s| s.to_string_lossy().into_owned())
                .unwrap_or_else(|| "gfont".to_string())
        });
    let x_ref = opts.x.unwrap_or_else(|| target.x_ref());
    let author = opts
        .author
        .clone()
        .filter(|a| !a.is_empty())
        .unwrap_or_else(|| {
            let a = target.author();
            if a.is_empty() { "奎享雕刻".to_string() } else { a }
        });
    let desc = opts.desc.clone().unwrap_or_default();
    let out_path = Path::new(&opts.out);
    let blob = if opts.keep_header {
        let zip = build_zip(&entries)?;
        let mut blob = Vec::with_capacity(target.zip_offset + zip.len());
        blob.extend_from_slice(&target.data[..target.zip_offset]);
        blob.extend_from_slice(&zip);
        std::fs::write(out_path, &blob).with_context(|| format!("写入 {}", out_path.display()))?;
        blob
    } else {
        let previews: Vec<(u32, Glyph)> = crate::format::PREVIEW_CP
            .iter()
            .copied()
            .filter_map(|cp| entries.get(&cp).and_then(|raw| decode_glyph(raw)).map(|g| (cp, g)))
            .collect();
        write_plain_font_with_glyphs(out_path, &name, &author, &desc, x_ref as u16, &entries, &previews)?
    };
    let preview_records = match &target.info.header {
        Container::Plain(h) if opts.keep_header => h.previews.len(),
        _ => crate::format::PREVIEW_CP.iter().filter(|cp| entries.contains_key(cp)).count(),
    };
    Ok(FillReport {
        target: target.info.file_name.clone(),
        donor: donor.info.file_name.clone(),
        donor_standard_symbols: standard.len(),
        out: opts.out.clone(),
        name,
        author,
        x: x_ref,
        keep_header: opts.keep_header,
        entries_before: target.entries.len(),
        entries_after: entries.len(),
        added: added_cps.len(),
        skipped,
        fit,
        size: blob.len(),
        added_cps,
        preview_records,
    })
}
