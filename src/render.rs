//! SVG 样张渲染：等比例字形预览与按字格步进的整行样张。

use crate::font::Font;
use crate::glyph::Glyph;
use anyhow::{bail, Result};
use serde::{Deserialize, Serialize};
use std::path::Path;

pub const K: f64 = 0.5;
pub const FRAME: f64 = 450.0;
pub const CELL: f64 = FRAME * K;
pub const LABEL: f64 = 22.0;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct GlyphView {
    pub cp: u32,
    pub ch: String,
    pub points: Vec<[f32; 2]>,
    pub flags: Vec<u8>,
    pub segments: Vec<Vec<[f32; 2]>>,
    pub bbox: Option<[f32; 4]>,
    pub points_count: usize,
    pub strokes: usize,
}

pub fn view(g: &Glyph) -> GlyphView {
    let segs = g.segments();
    let ch = if g.cp > 0x20 {
        char::from_u32(g.cp).map(|c| c.to_string()).unwrap_or_else(|| format!("U+{:04X}", g.cp))
    } else {
        format!("U+{:04X}", g.cp)
    };
    GlyphView {
        cp: g.cp,
        ch,
        points: g.points.clone(),
        flags: g.flags.clone(),
        segments: segs.clone(),
        bbox: g.bbox().map(|(w, h, cx, cy)| [w, h, cx, cy]),
        points_count: g.points.len(),
        strokes: segs.len(),
    }
}

fn xml_escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;")
}

fn svg_text_label(cp: u32) -> String {
    if (0x20..0x3000).contains(&cp) {
        if let Some(c) = char::from_u32(cp) {
            if !c.is_control() {
                return xml_escape(&c.to_string());
            }
        }
    }
    String::new()
}

/// 每个字一个等大 em 框的网格预览（与旧 render_preview.py 等价）。
pub fn preview_svg(font: &Font, cps: &[u32], cols: usize) -> Result<String> {
    if cps.is_empty() {
        bail!("没有选中任何码点");
    }
    let cols = cols.max(1);
    let rows = (cps.len() + cols - 1) / cols;
    let w = cols as f64 * CELL + 20.0;
    let h = rows as f64 * (CELL + LABEL) + 20.0;
    let mut body = vec![format!(
        r##"<rect width="100%" height="100%" fill="white"/>"##
    )];
    for (i, cp) in cps.iter().enumerate() {
        let r = i / cols;
        let c = i % cols;
        let ox = 10.0 + c as f64 * CELL;
        let oy = 10.0 + r as f64 * (CELL + LABEL);
        body.push(format!(
            r##"<rect x="{ox:.1}" y="{oy:.1}" width="{CELL:.1}" height="{CELL:.1}" fill="none" stroke="#dddddd" stroke-width="1"/>"##
        ));
        body.push(format!(
            r##"<line x1="{ox:.1}" y1="{:.1}" x2="{:.1}" y2="{:.1}" stroke="#bbbbbb" stroke-width="1" stroke-dasharray="4 4"/>"##,
            oy + CELL,
            ox + CELL,
            oy + CELL
        ));
        if let Some(g) = font.glyph(*cp) {
            for s in g.segments() {
                if s.is_empty() {
                    continue;
                }
                let pts: Vec<String> = s
                    .iter()
                    .map(|p| {
                        format!(
                            "{:.1},{:.1}",
                            ox + (p[0] as f64 + FRAME / 2.0) * K,
                            oy + (p[1] as f64 + FRAME) * K
                        )
                    })
                    .collect();
                body.push(format!(
                    r##"<polyline points="{}" fill="none" stroke="#111111" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>"##,
                    pts.join(" ")
                ));
            }
        }
        let label = svg_text_label(*cp);
        body.push(format!(
            r##"<text x="{:.0}" y="{:.0}" font-size="12" fill="#666666" text-anchor="middle">{} U+{:04X}</text>"##,
            ox + CELL / 2.0,
            oy + CELL + 16.0,
            label,
            cp
        ));
    }
    Ok(format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0}" height="{h:.0}" viewBox="0 0 {w:.0} {h:.0}">{}</svg>"##,
        body.join("")
    ))
}

/// 整行文字样张：每个字按 advance 步进，缺字画红框。
pub fn sample_svg(font: &Font, lines: &[String], advance: f64, scale: f64) -> String {
    let line_h = 620.0;
    let pad = 40.0;
    let maxlen = lines.iter().map(|s| s.chars().count()).max().unwrap_or(1).max(1);
    let y_top = -450.0;
    let w = pad * 2.0 + maxlen as f64 * advance * scale;
    let h = pad * 2.0 + lines.len() as f64 * line_h * scale;
    let mut body = vec![r##"<rect width="100%" height="100%" fill="white"/>"##.to_string()];
    for (li, text) in lines.iter().enumerate() {
        let base_y = pad + li as f64 * line_h * scale - y_top * scale;
        let n = text.chars().count();
        for k in 0..=n {
            let x = pad + k as f64 * advance * scale;
            body.push(format!(
                r##"<line x1="{x:.1}" y1="{:.1}" x2="{x:.1}" y2="{:.1}" stroke="#eeeeee" stroke-width="1"/>"##,
                base_y - 450.0 * scale,
                base_y + 60.0 * scale
            ));
        }
        body.push(format!(
            r##"<line x1="{pad:.1}" y1="{base_y:.1}" x2="{:.1}" y2="{base_y:.1}" stroke="#f0c0c0" stroke-width="1" stroke-dasharray="6 4"/>"##,
            (w - pad).max(pad)
        ));
        for (ci, ch) in text.chars().enumerate() {
            let cp = ch as u32;
            let ox = pad + ci as f64 * advance * scale;
            match font.glyph(cp) {
                Some(g) => {
                    for s in g.segments() {
                        let pts: Vec<String> = s
                            .iter()
                            .map(|p| {
                                format!("{:.1},{:.1}", ox + p[0] as f64 * scale, base_y + p[1] as f64 * scale)
                            })
                            .collect();
                        body.push(format!(
                            r##"<polyline points="{}" fill="none" stroke="#111111" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>"##,
                            pts.join(" ")
                        ));
                    }
                }
                None => {
                    if cp != 0x20 {
                        body.push(format!(
                            r##"<rect x="{:.1}" y="{:.1}" width="{:.1}" height="{:.1}" fill="none" stroke="#dd2222" stroke-width="1.6"/>"##,
                            ox + 20.0 * scale,
                            base_y - 420.0 * scale,
                            advance * 0.6 * scale,
                            430.0 * scale
                        ));
                        body.push(format!(
                            r##"<text x="{:.1}" y="{:.1}" font-size="{:.0}" fill="#dd2222">缺</text>"##,
                            ox + 24.0 * scale,
                            base_y - 380.0 * scale,
                            (34.0 * scale).max(10.0)
                        ));
                    }
                }
            }
        }
    }
    format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0}" height="{h:.0}" viewBox="0 0 {w:.0} {h:.0}">{}</svg>"##,
        body.join("")
    )
}

pub fn write_preview(path: &Path, font: &Font, cps: &[u32], cols: usize) -> Result<usize> {
    let svg = preview_svg(font, cps, cols)?;
    std::fs::write(path, &svg)?;
    Ok(svg.len())
}

pub fn write_sample(path: &Path, font: &Font, lines: &[String], advance: f64, scale: f64) -> Result<usize> {
    let svg = sample_svg(font, lines, advance, scale);
    std::fs::write(path, &svg)?;
    Ok(svg.len())
}
