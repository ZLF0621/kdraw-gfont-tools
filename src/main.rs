use anyhow::{bail, Context, Result};
use clap::{Parser, Subcommand};
use kdraw_gfont::build::{self, BuildOptions};
use kdraw_gfont::fill::{self, FillOptions};
use kdraw_gfont::font::{Container, Font};
use kdraw_gfont::render;
use kdraw_gfont::verify::{self, MATH_CP};
use serde::Deserialize;
use std::path::PathBuf;

#[derive(Parser)]
#[command(name = "kdraw-gfont", version, about = "奎享雕刻 .gfont 字库工具（Rust 版）")]
struct Cli {
    #[command(subcommand)]
    command: Option<Command>,
}

#[derive(Subcommand)]
enum Command {
    /// 启动 WebView2 图形界面
    Gui,
    /// 读取文件头/容器头（明文或加密）
    Inspect {
        font: PathBuf,
        #[arg(long)]
        json: bool,
    },
    /// 从 all.json + 基底字库生成新字库
    Build {
        all_json: PathBuf,
        base: PathBuf,
        out: PathBuf,
        #[arg(long, default_value = "HANZI")]
        name: String,
        #[arg(long, default_value_t = 650)]
        x: u16,
        #[arg(long, default_value = "minis")]
        author: String,
        #[arg(long, default_value = "标准笔顺楷体")]
        desc: String,
    },
    /// 用捐助字库补全目标缺失的符号
    Fill {
        target: PathBuf,
        donor: PathBuf,
        out: PathBuf,
        #[arg(long)]
        name: Option<String>,
        #[arg(long)]
        x: Option<u32>,
        #[arg(long)]
        author: Option<String>,
        #[arg(long)]
        desc: Option<String>,
        #[arg(long)]
        scale: Option<f64>,
        #[arg(long)]
        keep_header: bool,
        #[arg(long)]
        json: bool,
    },
    /// 按 spec.json 批量补符号
    FillSpec {
        spec: PathBuf,
        donor: PathBuf,
        #[arg(long)]
        outdir: Option<PathBuf>,
        #[arg(long)]
        scale: Option<f64>,
        #[arg(long)]
        keep_header: bool,
    },
    /// 校验字库产物
    Verify {
        product: PathBuf,
        #[arg(long)]
        target: Option<PathBuf>,
        #[arg(long)]
        json: bool,
    },
    /// 改写 X 缩放参考值（明文头与加密头都支持），另存为新文件
    SetX {
        font: PathBuf,
        out: PathBuf,
        x: u32,
    },
    /// 改明文头的名字/作者/描述/X，另存为新文件
    Meta {
        font: PathBuf,
        out: PathBuf,
        #[arg(long)]
        name: Option<String>,
        #[arg(long)]
        author: Option<String>,
        #[arg(long)]
        desc: Option<String>,
        #[arg(long)]
        x: Option<u16>,
    },
    /// 扫描目录（只读 ZIP 条目名，不解压字形）
    Library {
        dir: PathBuf,
        #[arg(long)]
        json: bool,
    },
    /// 扫描目录输出数学符号覆盖矩阵
    Coverage {
        dir: PathBuf,
        #[arg(long)]
        target: Option<String>,
        #[arg(long)]
        json: bool,
    },
    /// 把指定码点渲染成 SVG 网格
    Render {
        font: PathBuf,
        out: PathBuf,
        cps: Vec<String>,
        #[arg(long, default_value_t = 8)]
        cols: usize,
    },
    /// 把一行行文字渲染成 SVG 样张
    Sample {
        font: PathBuf,
        out: PathBuf,
        #[arg(long)]
        text: Vec<String>,
        #[arg(long, default_value_t = 500.0)]
        advance: f64,
        #[arg(long, default_value_t = 0.16)]
        scale: f64,
    },
}

#[derive(Deserialize)]
struct SpecItem {
    target: String,
    out: String,
    #[serde(default)]
    name: Option<String>,
    #[serde(default)]
    x: Option<u32>,
    #[serde(default)]
    author: Option<String>,
    #[serde(default)]
    desc: Option<String>,
}

fn parse_cp(s: &str) -> Option<u32> {
    let t = s.trim().trim_start_matches("U+").trim_start_matches("u+");
    if let Some(hex) = t.strip_prefix("0x").or_else(|| t.strip_prefix("0X")) {
        u32::from_str_radix(hex, 16).ok()
    } else if t.chars().count() == 1 {
        Some(t.chars().next().unwrap() as u32)
    } else if t.chars().all(|c| c.is_ascii_hexdigit()) && t.chars().count() >= 2 {
        u32::from_str_radix(t, 16).ok().or_else(|| t.parse().ok())
    } else {
        t.parse().ok()
    }
}

fn print_inspect(f: &Font) {
    println!("== {}", f.info.file_name);
    println!("   文件 {} B，ZIP@{}，ZIP 条目 {}", f.info.file_size, f.zip_offset, f.entries.len());
    match &f.info.header {
        Container::Plain(h) => {
            println!("   容器头：明文 enjoy，X={}，字符数头内={}，预览={} 条", h.x, h.count, h.previews.len());
            for (i, s) in h.strings.iter().enumerate() {
                println!("   strings[{i}] = {s:?}");
            }
            println!("   头残余 {} B", h.residue);
        }
        Container::Encrypted(h) => {
            println!(
                "   容器头：加密 v{}（L={}，明文 {} B），签名={}，名字={}，作者={}，X={}，字符数={}，预览={} 条",
                h.version, h.cipher_len, h.plain_len, h.signature, h.name, h.author, h.x, h.count, h.previews.len()
            );
            println!("   头残余 {} B", h.residue);
        }
        Container::Unknown { version, reason } => println!("   容器头未知（version={version}）：{reason}"),
    }
    println!("   含有效笔画数据的条目：{}", f.info.glyphs_with_points);
}

fn run() -> Result<()> {
    if std::env::args_os().len() == 1 {
        return kdraw_gfont::gui::run();
    }
    let cli = Cli::parse();
    match cli.command.unwrap_or(Command::Gui) {
        Command::Gui => kdraw_gfont::gui::run(),
        Command::Inspect { font, json } => {
            let f = Font::open(&font)?;
            if json {
                println!("{}", serde_json::to_string_pretty(&f.info)?);
            } else {
                print_inspect(&f);
            }
            Ok(())
        }
        Command::Build { all_json, base, out, name, x, author, desc } => {
            let opts = BuildOptions {
                all_json: all_json.display().to_string(),
                base_gfont: base.display().to_string(),
                out_gfont: out.display().to_string(),
                name,
                x,
                author,
                desc,
            };
            let r = build::build(&opts)?;
            println!("生成 {}：{} 条目，X={}，名字={}，{} B，预览 {} 条", r.out, r.entries, r.x, r.name, r.bytes, r.preview_records);
            Ok(())
        }
        Command::Fill { target, donor, out, name, x, author, desc, scale, keep_header, json } => {
            let opts = FillOptions {
                target: target.display().to_string(),
                donor: donor.display().to_string(),
                out: out.display().to_string(),
                name,
                x,
                author,
                desc,
                scale,
                keep_header,
            };
            let r = fill::fill(&opts)?;
            if json {
                println!("{}", serde_json::to_string_pretty(&r)?);
            } else {
                println!(
                    "== {} + {} → {}\n   条目 {} → {}（新增 {}，跳过 {}），标准符号集 {} 项",
                    r.target, r.donor, r.out, r.entries_before, r.entries_after, r.added, r.skipped, r.donor_standard_symbols
                );
                println!(
                    "   标定 s={:.4} ox={:.1} oy={:.1}（共有汉字 {}，尺寸比中位 {:.3} [{:.2},{:.2}]）",
                    r.fit.s, r.fit.ox, r.fit.oy, r.fit.n, r.fit.ratio_med, r.fit.ratio_lo, r.fit.ratio_hi
                );
                println!("   输出 {} B，名字={}，X={}", r.size, r.name, r.x);
            }
            Ok(())
        }
        Command::FillSpec { spec, donor, outdir, scale, keep_header } => {
            let text = std::fs::read_to_string(&spec).with_context(|| format!("读取 {}", spec.display()))?;
            let items: Vec<SpecItem> = serde_json::from_str(&text)?;
            for item in items {
                let target = if std::path::Path::new(&item.target).is_absolute() {
                    PathBuf::from(&item.target)
                } else {
                    spec.parent().unwrap_or(std::path::Path::new(".")).join(&item.target)
                };
                let out = match &outdir {
                    Some(d) => d.join(&item.out),
                    None => target.parent().unwrap_or(std::path::Path::new(".")).join(&item.out),
                };
                let r = fill::fill(&FillOptions {
                    target: target.display().to_string(),
                    donor: donor.display().to_string(),
                    out: out.display().to_string(),
                    name: item.name,
                    x: item.x,
                    author: item.author,
                    desc: item.desc,
                    scale,
                    keep_header,
                })?;
                println!(
                    "{} → {}：新增 {}，条目 {} → {}，s={:.4}",
                    r.target, r.out, r.added, r.entries_before, r.entries_after, r.fit.s
                );
            }
            Ok(())
        }
        Command::Verify { product, target, json } => {
            let r = verify::verify(&product, target.as_deref())?;
            if json {
                println!("{}", serde_json::to_string_pretty(&r)?);
            } else {
                println!("== {}（{}，version {}，X={}）", r.product, r.display_name, r.version, r.x);
                println!(
                    "   条目 {}（头内 {}），预览 {}，头残余 {} B，ZIP={}",
                    r.zip_entries, r.count_header, r.preview_count, r.header_residue, if r.zip_ok { "OK" } else { "损坏" }
                );
                println!("   数学符号 {}/{}", r.math_have, r.math_total);
                if let Some(ratio) = r.sym_over_hanzi {
                    println!("   符号/汉字高度比：{:.3}", ratio);
                }
                for g in &r.gates {
                    println!("   [{}] {}：{}", if g.ok { "✓" } else { "×" }, g.label, g.detail);
                }
            }
            Ok(())
        }
        Command::SetX { font, out, x } => {
            let f = Font::open(&font)?;
            let bytes = kdraw_gfont::font::patch_x(&f, x)?;
            std::fs::write(&out, &bytes)?;
            println!("{}：X {} → {}，另存为 {}（{} B）", f.info.file_name, f.x_ref(), x, out.display(), bytes.len());
            Ok(())
        }
        Command::Meta { font, out, name, author, desc, x } => {
            let f = Font::open(&font)?;
            let bytes = if matches!(f.info.header, Container::Encrypted(_)) {
                kdraw_gfont::font::patch_x(&f, x.unwrap_or(f.x_ref() as u16) as u32)?
            } else {
                let n = name.unwrap_or_else(|| f.display_name());
                let a = author.unwrap_or_else(|| f.author());
                let d = desc.unwrap_or_else(|| f.desc());
                let nx = x.unwrap_or(f.x_ref() as u16);
                kdraw_gfont::font::rewrite_plain_metadata(&f, &n, &a, &d, nx)?
            };
            std::fs::write(&out, &bytes)?;
            println!("另存为 {}（{} B）", out.display(), bytes.len());
            Ok(())
        }
        Command::Library { dir, json } => {
            let lib = verify::scan_dir(&dir)?;
            if json {
                println!("{}", serde_json::to_string_pretty(&lib)?);
            } else {
                for f in &lib {
                    println!(
                        "{:>6} 条  {:<2}/{}  {:<8}  {:<40}  {}",
                        f.entries, f.math_have, f.math_total, f.header_kind, f.display_name, f.file_name
                    );
                }
                println!("共 {} 个字库", lib.len());
            }
            Ok(())
        }
        Command::Coverage { dir, target, json } => {
            let m = verify::coverage_matrix(&dir, target.as_deref())?;
            if json {
                println!("{}", serde_json::to_string_pretty(&m)?);
            } else {
                for (i, font) in m.fonts.iter().enumerate() {
                    let have = m.rows[i].have.iter().filter(|b| **b).count();
                    println!("{have:>2}/{}  {font}", MATH_CP.len());
                }
                if let Some(t) = &m.target {
                    println!("\n目标 {t} 缺失 {} 个：", m.missing.len());
                    for ms in &m.missing {
                        let ch = char::from_u32(ms.cp).map(|c| c.to_string()).unwrap_or_default();
                        println!(
                            "  U+{:04X} {} ← {}",
                            ms.cp,
                            ch,
                            if ms.donors.is_empty() { "（无来源）".to_string() } else { ms.donors.join(", ") }
                        );
                    }
                }
            }
            Ok(())
        }
        Command::Render { font, out, cps, cols } => {
            let f = Font::open(&font)?;
            let mut list = Vec::new();
            for tok in cps {
                for part in tok.split([',', ' ']).filter(|s| !s.is_empty()) {
                    if let Some(cp) = parse_cp(part) {
                        list.push(cp);
                    } else {
                        bail!("无法识别的码点：{part}");
                    }
                }
            }
            let n = render::write_preview(&out, &f, &list, cols)?;
            println!("{}：{} 格，{} B", out.display(), list.len(), n);
            Ok(())
        }
        Command::Sample { font, out, text, advance, scale } => {
            let f = Font::open(&font)?;
            if text.is_empty() {
                bail!("至少给一行 --text");
            }
            let n = render::write_sample(&out, &f, &text, advance, scale)?;
            println!("{}：{} 行，{} B", out.display(), text.len(), n);
            Ok(())
        }
    }
}

fn main() {
    if let Err(e) = run() {
        eprintln!("错误：{e:#}");
        std::process::exit(1);
    }
}
