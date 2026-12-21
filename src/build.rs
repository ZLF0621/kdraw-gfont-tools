//! 从 hanzi-writer-data 的 `all.json` 与基底 gfont 生成新的明文头字库。

use crate::font::{write_plain_font, Font};
use crate::glyph::{encode_glyph, Glyph};
use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;

// Python 版全部以双精度计算、最后按 float32 打包；这里保持同样的运算顺序以得到逐字节一致的结果。
pub const SX: f64 = 0.4715;
pub const SY: f64 = 0.4587;
pub const CX: f64 = 512.0;
pub const CY: f64 = 512.0;
pub const XOFF: f64 = 1.8;
pub const YOFF: f64 = -213.5;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BuildOptions {
    pub all_json: String,
    pub base_gfont: String,
    pub out_gfont: String,
    #[serde(default = "default_name")]
    pub name: String,
    #[serde(default = "default_x")]
    pub x: u16,
    #[serde(default = "default_author")]
    pub author: String,
    #[serde(default)]
    pub desc: String,
}

fn default_name() -> String {
    "HANZI".to_string()
}
fn default_x() -> u16 {
    650
}
fn default_author() -> String {
    "minis".to_string()
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BuildStats {
    pub hw_chars: usize,
    pub base_entries: usize,
    pub union_entries: usize,
    pub base_only: usize,
    pub hw_only: usize,
    pub shared: usize,
    pub sample_cps: Vec<u32>,
    pub sample_chars: Vec<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BuildReport {
    pub out: String,
    pub entries: usize,
    pub hw_entries: usize,
    pub x: u16,
    pub name: String,
    pub bytes: usize,
    pub preview_records: usize,
}

#[derive(Deserialize)]
struct HwEntry {
    medians: Vec<Vec<[f64; 2]>>,
}

fn load_hw(path: &Path) -> Result<BTreeMap<u32, HwEntry>> {
    let text = std::fs::read_to_string(path).with_context(|| format!("读取 {}", path.display()))?;
    let value: serde_json::Value = serde_json::from_str(&text).context("all.json 不是合法 JSON")?;
    let obj = value.as_object().context("all.json 顶层应为对象")?;
    let mut out = BTreeMap::new();
    for (ch, v) in obj {
        let mut chars = ch.chars();
        let Some(c) = chars.next() else { continue };
        if chars.next().is_some() {
            continue;
        }
        let entry: HwEntry = serde_json::from_value(v.clone())
            .with_context(|| format!("字符 {ch} 缺少 medians"))?;
        out.insert(c as u32, entry);
    }
    Ok(out)
}

pub fn medians_to_glyph(cp: u32, medians: &[Vec<[f64; 2]>]) -> Glyph {
    let mut points = Vec::new();
    let mut flags = Vec::new();
    for seg in medians {
        for (i, p) in seg.iter().enumerate() {
            points.push([
                ((p[0] - CX) * SX + XOFF) as f32,
                (-(p[1] - CY) * SY + YOFF) as f32,
            ]);
            flags.push(if i == 0 { 0 } else { 1 });
        }
    }
    Glyph { cp, points, flags }
}

pub fn stats(all_json: &Path, base_gfont: &Path) -> Result<BuildStats> {
    let hw = load_hw(all_json)?;
    let base = Font::open(base_gfont)?;
    let hw_cps: BTreeSet<u32> = hw.keys().copied().collect();
    let base_cps: BTreeSet<u32> = base.entries.keys().copied().collect();
    let union: BTreeSet<u32> = hw_cps.union(&base_cps).copied().collect();
    let sample_cps: Vec<u32> = [0x6B66u32, 0x5B57, 0x221A, 0x2248, 0x03B8]
        .into_iter()
        .filter(|cp| union.contains(cp))
        .collect();
    let sample_chars = sample_cps.iter().filter_map(|cp| char::from_u32(*cp)).map(|c| c.to_string()).collect();
    Ok(BuildStats {
        hw_chars: hw_cps.len(),
        base_entries: base_cps.len(),
        union_entries: union.len(),
        base_only: base_cps.difference(&hw_cps).count(),
        hw_only: hw_cps.difference(&base_cps).count(),
        shared: hw_cps.intersection(&base_cps).count(),
        sample_cps,
        sample_chars,
    })
}

pub fn build(opts: &BuildOptions) -> Result<BuildReport> {
    if opts.name.as_bytes().len() > u16::MAX as usize {
        bail!("字体名过长");
    }
    let hw = load_hw(Path::new(&opts.all_json))?;
    let base = Font::open(Path::new(&opts.base_gfont))?;
    let mut cps: BTreeSet<u32> = base.entries.keys().copied().collect();
    cps.extend(hw.keys().copied());

    let mut entries: BTreeMap<u32, Vec<u8>> = BTreeMap::new();
    for cp in &cps {
        if let Some(e) = hw.get(cp) {
            let g = medians_to_glyph(*cp, &e.medians);
            entries.insert(*cp, encode_glyph(*cp, &g.points, &g.flags));
        } else if let Some(raw) = base.entries.get(cp) {
            entries.insert(*cp, raw.clone());
        }
    }
    let out = Path::new(&opts.out_gfont);
    let blob = write_plain_font(out, &opts.name, &opts.author, &opts.desc, opts.x, &entries)?;
    let preview_records = crate::format::PREVIEW_CP.iter().filter(|cp| entries.contains_key(cp)).count();
    Ok(BuildReport {
        out: opts.out_gfont.clone(),
        entries: entries.len(),
        hw_entries: hw.len(),
        x: opts.x,
        name: opts.name.clone(),
        bytes: blob.len(),
        preview_records,
    })
}
