//! WebView2 图形界面：Rust 后端 + 内嵌 HTML/CSS/JS，IPC 走 window.ipc.postMessage。

use crate::build::{self, BuildOptions};
use crate::fill::{self, FillOptions};
use crate::font::{patch_x, rewrite_plain_metadata, Container, Font};
use crate::render;
use crate::verify::{self, MATH_CP};
use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use tao::dpi::LogicalSize;
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::window::WindowBuilder;
use wry::WebViewBuilder;

const APP_TITLE: &str = "字房 · kdraw-gfont";

#[derive(Debug)]
enum UserEvent {
    Ipc(String),
}

#[derive(Serialize, Deserialize)]
struct IpcRequest {
    id: u64,
    cmd: String,
    #[serde(default)]
    args: Value,
}

struct AppState {
    library_dir: PathBuf,
    cached: std::collections::HashMap<String, Font>,
}

#[derive(Serialize, Deserialize, Default)]
struct Settings {
    library_dir: Option<String>,
    theme: Option<String>,
}

fn settings_path() -> PathBuf {
    let base = std::env::var_os("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."));
    base.join("kdraw-gfont").join("settings.json")
}

fn load_settings() -> Settings {
    std::fs::read_to_string(settings_path())
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

fn append_log(line: &str) {
    let path = settings_path().with_file_name("gui.log");
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
        use std::io::Write;
        let _ = f.write_all(line.as_bytes());
    }
}

fn save_settings(settings: &Settings) {
    let path = settings_path();
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    if let Ok(s) = serde_json::to_string_pretty(settings) {
        let _ = std::fs::write(path, s);
    }
}

fn default_library_dir() -> PathBuf {
    if let Ok(d) = std::env::var("KFONT_DIR") {
        let p = PathBuf::from(d);
        if p.is_dir() {
            return p;
        }
    }
    let installed = PathBuf::from(r"C:\Program Files (x86)\kdraw(x64)\gcodeFonts");
    if installed.is_dir() {
        return installed;
    }
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

fn arg_str(args: &Value, key: &str) -> String {
    args.get(key).and_then(|v| v.as_str()).unwrap_or("").to_string()
}

fn arg_opt_str(args: &Value, key: &str) -> Option<String> {
    args.get(key).and_then(|v| v.as_str()).filter(|s| !s.is_empty()).map(|s| s.to_string())
}

fn arg_u32(args: &Value, key: &str, default: u32) -> u32 {
    args.get(key)
        .and_then(|v| v.as_u64().map(|n| n as u32).or_else(|| v.as_str().and_then(|s| s.parse().ok())))
        .unwrap_or(default)
}

fn arg_f64(args: &Value, key: &str) -> Option<f64> {
    args.get(key)
        .and_then(|v| v.as_f64().or_else(|| v.as_str().and_then(|s| s.trim().parse().ok())))
        .filter(|n| n.is_finite())
}

fn arg_str_vec(args: &Value, key: &str) -> Vec<String> {
    args.get(key)
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
        .unwrap_or_default()
}

fn arg_u32_vec(args: &Value, key: &str) -> Vec<u32> {
    args.get(key)
        .and_then(|v| v.as_array())
        .map(|a| {
            a.iter()
                .filter_map(|x| {
                    x.as_u64().map(|n| n as u32).or_else(|| x.as_str().and_then(|s| s.parse().ok()))
                })
                .collect()
        })
        .unwrap_or_default()
}

impl AppState {
    fn ensure_font(&mut self, path: &str) -> Result<()> {
        if !self.cached.contains_key(path) {
            if self.cached.len() >= 3 {
                self.cached.clear();
            }
            let font = Font::open(Path::new(path))?;
            self.cached.insert(path.to_string(), font);
        }
        Ok(())
    }

    fn font(&self, path: &str) -> Result<&Font> {
        self.cached.get(path).context("尚未打开字库")
    }
}

fn open_font_payload(font: &Font) -> Value {
    let codepoints = font.codepoints();
    let math_cps: Vec<u32> = MATH_CP.to_vec();
    let missing_math: Vec<u32> =
        MATH_CP.iter().copied().filter(|cp| !font.entries.contains_key(cp)).collect();
    let preview_cps: Vec<u32> = match &font.info.header {
        Container::Plain(h) => h.previews.iter().map(|p| p.cp).collect(),
        Container::Encrypted(h) => h.previews.iter().map(|p| p.cp).collect(),
        Container::Unknown { .. } => Vec::new(),
    };
    json!({
        "info": font.info,
        "codepoints": codepoints,
        "display_name": font.display_name(),
        "author": font.author(),
        "desc": font.desc(),
        "x": font.x_ref(),
        "preview_cps": preview_cps,
        "math_cps": math_cps,
        "missing_math": missing_math,
        "math_have": MATH_CP.len() - missing_math.len(),
        "math_total": MATH_CP.len(),
    })
}

fn handle_command(state: &mut AppState, cmd: &str, args: &Value) -> Result<Value> {
    match cmd {
        "__js_error" => {
            let line = format!(
                "[js_error] {} @ {}:{} ({} col) {}\n",
                arg_str(args, "message"),
                arg_str(args, "src"),
                arg_u32(args, "line", 0),
                arg_u32(args, "col", 0),
                arg_str(args, "stack"),
            );
            append_log(&line);
            eprintln!("{line}");
            Ok(json!({ "ok": true }))
        }
        "hello" => {
            let settings = load_settings();
            let dir = settings
                .library_dir
                .as_ref()
                .map(PathBuf::from)
                .filter(|p| p.is_dir())
                .unwrap_or_else(|| state.library_dir.clone());
            state.library_dir = dir.clone();
            let library = verify::scan_dir(&dir)?;
            Ok(json!({
                "version": env!("CARGO_PKG_VERSION"),
                "library_dir": dir,
                "library": library,
                "theme": settings.theme.unwrap_or_else(|| "paper".to_string()),
                "math_cps": MATH_CP,
            }))
        }
        "scan_dir" => {
            let dir = PathBuf::from(arg_str(args, "dir"));
            if !dir.is_dir() {
                bail!("目录不存在：{}", dir.display());
            }
            state.library_dir = dir.clone();
            let mut settings = load_settings();
            settings.library_dir = Some(dir.display().to_string());
            save_settings(&settings);
            let library = verify::scan_dir(&dir)?;
            Ok(json!({ "library_dir": dir, "library": library }))
        }
        "pick_dir" => {
            let title = arg_str(args, "title");
            let mut dlg = rfd::FileDialog::new();
            if !title.is_empty() {
                dlg = dlg.set_title(&title);
            }
            if let Some(initial) = arg_opt_str(args, "initial") {
                if Path::new(&initial).is_dir() {
                    dlg = dlg.set_directory(&initial);
                }
            }
            let picked = dlg.pick_folder();
            Ok(json!({ "path": picked.map(|p| p.display().to_string()) }))
        }
        "pick_file" => {
            let title = arg_str(args, "title");
            let exts = arg_str_vec(args, "extensions");
            let mut dlg = rfd::FileDialog::new();
            if !title.is_empty() {
                dlg = dlg.set_title(&title);
            }
            if !exts.is_empty() {
                dlg = dlg.add_filter(&arg_str(args, "filter"), &exts);
            }
            if let Some(initial) = arg_opt_str(args, "initial") {
                let p = Path::new(&initial);
                if p.is_dir() {
                    dlg = dlg.set_directory(p);
                }
            }
            let picked = dlg.pick_file();
            Ok(json!({ "path": picked.map(|p| p.display().to_string()) }))
        }
        "pick_save" => {
            let title = arg_str(args, "title");
            let exts = arg_str_vec(args, "extensions");
            let mut dlg = rfd::FileDialog::new();
            if !title.is_empty() {
                dlg = dlg.set_title(&title);
            }
            if !exts.is_empty() {
                dlg = dlg.add_filter(&arg_str(args, "filter"), &exts);
            }
            if let Some(name) = arg_opt_str(args, "name") {
                dlg = dlg.set_file_name(&name);
            }
            if let Some(initial) = arg_opt_str(args, "initial") {
                let p = Path::new(&initial);
                if p.is_dir() {
                    dlg = dlg.set_directory(p);
                } else if let Some(parent) = p.parent() {
                    dlg = dlg.set_directory(parent);
                }
            }
            let picked = dlg.save_file();
            Ok(json!({ "path": picked.map(|p| p.display().to_string()) }))
        }
        "save_theme" => {
            let mut settings = load_settings();
            settings.theme = Some(arg_str(args, "theme"));
            save_settings(&settings);
            Ok(json!({ "ok": true }))
        }
        "open_font" => {
            let path = arg_str(args, "path");
            state.ensure_font(&path)?;
            let font = state.font(&path)?;
            let mut payload = open_font_payload(font);
            let v = verify::verify(Path::new(&path), None)?;
            payload["verify"] = serde_json::to_value(v)?;
            Ok(payload)
        }
        "glyphs" => {
            let path = arg_str(args, "path");
            state.ensure_font(&path)?;
            let cps = arg_u32_vec(args, "cps");
            let font = state.font(&path)?;
            let views: Vec<_> = cps.iter().filter_map(|cp| font.glyph(*cp)).map(|g| render::view(&g)).collect();
            let missing: Vec<u32> =
                cps.iter().copied().filter(|cp| !font.entries.contains_key(cp)).collect();
            Ok(json!({ "views": views, "missing": missing }))
        }
        "build_stats" => {
            let all_json = arg_str(args, "all_json");
            let base = arg_str(args, "base_gfont");
            let s = build::stats(Path::new(&all_json), Path::new(&base))?;
            Ok(serde_json::to_value(s)?)
        }
        "build" => {
            let opts = BuildOptions {
                all_json: arg_str(args, "all_json"),
                base_gfont: arg_str(args, "base_gfont"),
                out_gfont: arg_str(args, "out"),
                name: arg_str(args, "name"),
                x: arg_u32(args, "x", 650) as u16,
                author: arg_str(args, "author"),
                desc: arg_str(args, "desc"),
            };
            if opts.all_json.is_empty() || opts.base_gfont.is_empty() || opts.out_gfont.is_empty() {
                bail!("数据源、基底字库和输出路径都必须填写");
            }
            let report = build::build(&opts)?;
            let verify = verify::verify(Path::new(&opts.out_gfont), None)?;
            Ok(json!({ "report": report, "verify": verify }))
        }
        "fill_plan" => {
            let target = arg_str(args, "target");
            let donor = arg_str(args, "donor");
            if target.is_empty() || donor.is_empty() {
                bail!("请选择目标字库与捐助字库");
            }
            let plan = fill::plan(Path::new(&target), Path::new(&donor), arg_f64(args, "scale"))?;
            Ok(serde_json::to_value(plan)?)
        }
        "fill" => {
            let opts = FillOptions {
                target: arg_str(args, "target"),
                donor: arg_str(args, "donor"),
                out: arg_str(args, "out"),
                name: arg_opt_str(args, "name"),
                x: args.get("x").and_then(|v| v.as_u64()).map(|n| n as u32),
                author: arg_opt_str(args, "author"),
                desc: args.get("desc").and_then(|v| v.as_str()).map(|s| s.to_string()),
                scale: arg_f64(args, "scale"),
                keep_header: args.get("keep_header").and_then(|v| v.as_bool()).unwrap_or(false),
            };
            if opts.target.is_empty() || opts.donor.is_empty() || opts.out.is_empty() {
                bail!("目标字库、捐助字库与输出路径都必须填写");
            }
            let report = fill::fill(&opts)?;
            let verify = verify::verify(Path::new(&opts.out), Some(Path::new(&opts.target)))?;
            Ok(json!({ "report": report, "verify": verify }))
        }
        "verify" => {
            let product = arg_str(args, "product");
            if product.is_empty() {
                bail!("请选择待校验的字库");
            }
            let target = arg_opt_str(args, "target");
            let report = verify::verify(Path::new(&product), target.as_deref().map(Path::new))?;
            Ok(serde_json::to_value(report)?)
        }
        "coverage" => {
            let dir = arg_opt_str(args, "dir").unwrap_or_else(|| state.library_dir.display().to_string());
            let target = arg_opt_str(args, "target");
            let matrix = verify::coverage_matrix(Path::new(&dir), target.as_deref())?;
            Ok(serde_json::to_value(matrix)?)
        }
        "export_preview" => {
            let path = arg_str(args, "path");
            let font_path = arg_str(args, "font");
            if path.is_empty() || font_path.is_empty() {
                bail!("缺少字体路径或输出路径");
            }
            let font = Font::open(Path::new(&font_path))?;
            let cps = arg_u32_vec(args, "cps");
            let cols = arg_u32(args, "cols", 8) as usize;
            let n = render::write_preview(Path::new(&path), &font, &cps, cols)?;
            Ok(json!({ "path": path, "bytes": n, "count": cps.len() }))
        }
        "export_sample" => {
            let path = arg_str(args, "path");
            let font_path = arg_str(args, "font");
            if path.is_empty() || font_path.is_empty() {
                bail!("缺少字体路径或输出路径");
            }
            let font = Font::open(Path::new(&font_path))?;
            let lines = arg_str_vec(args, "lines");
            let advance = arg_f64(args, "advance").unwrap_or(500.0);
            let scale = arg_f64(args, "scale").unwrap_or(0.16);
            let n = render::write_sample(Path::new(&path), &font, &lines, advance, scale)?;
            Ok(json!({ "path": path, "bytes": n, "lines": lines.len() }))
        }
        "save_text" => {
            let path = arg_str(args, "path");
            let text = arg_str(args, "text");
            if path.is_empty() {
                bail!("缺少输出路径");
            }
            std::fs::write(&path, text).with_context(|| format!("写入 {path}"))?;
            Ok(json!({ "path": path }))
        }
        "save_meta" => {
            let path = arg_str(args, "path");
            let out = arg_str(args, "out");
            if path.is_empty() || out.is_empty() {
                bail!("缺少源文件或输出路径");
            }
            let font = Font::open(Path::new(&path))?;
            let new_x = arg_u32(args, "x", font.x_ref());
            let bytes = match &font.info.header {
                Container::Plain(_) => rewrite_plain_metadata(
                    &font,
                    &arg_str(args, "name"),
                    &arg_str(args, "author"),
                    &arg_str(args, "desc"),
                    new_x as u16,
                )?,
                Container::Encrypted(_) => patch_x(&font, new_x)?,
                Container::Unknown { .. } => bail!("未知容器头无法改写"),
            };
            std::fs::write(&out, &bytes).with_context(|| format!("写入 {out}"))?;
            Ok(json!({ "out": out, "bytes": bytes.len() }))
        }
        other => Err(anyhow!("未知命令：{other}")),
    }
}

fn load_ui() -> Result<String> {
    if let Ok(dir) = std::env::var("KDRAW_GFONT_UI_DIR") {
        let dir = PathBuf::from(dir);
        let read = |name: &str| -> Result<String> {
            std::fs::read_to_string(dir.join(name)).with_context(|| format!("读取界面文件 {}", name))
        };
        let html = read("index.html")?;
        let css = read("app.css")?;
        let js = read("app.js")?;
        return Ok(html.replace("/*__CSS__*/", &css).replace("/*__JS__*/", &js));
    }
    let html = include_str!("../ui/index.html");
    let css = include_str!("../ui/app.css");
    let js = include_str!("../ui/app.js");
    Ok(html.replace("/*__CSS__*/", css).replace("/*__JS__*/", js))
}

fn js_literal(value: &Value) -> String {
    serde_json::to_string(value)
        .unwrap_or_else(|_| "null".to_string())
        .replace('\u{2028}', "\\u2028")
        .replace('\u{2029}', "\\u2029")
}

pub fn run() -> Result<()> {
    let html = load_ui()?;
    let event_loop = EventLoopBuilder::<UserEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();
    let window = WindowBuilder::new()
        .with_title(APP_TITLE)
        .with_inner_size(LogicalSize::new(1480.0, 940.0))
        .with_min_inner_size(LogicalSize::new(1120.0, 720.0))
        .build(&event_loop)
        .context("创建窗口失败")?;

    let mut builder = WebViewBuilder::new()
        .with_html(html)
        .with_devtools(cfg!(debug_assertions))
        .with_ipc_handler(move |req: wry::http::Request<String>| {
            let body = req.body().clone();
            append_log(&format!("[ipc_in] {}\n", body.chars().take(120).collect::<String>()));
            let _ = proxy.send_event(UserEvent::Ipc(body));
        });
    #[cfg(windows)]
    {
        use wry::WebViewBuilderExtWindows;
        if let Ok(port) = std::env::var("KDRAW_GFONT_DEBUG_PORT") {
            builder = builder.with_additional_browser_args(format!(
                "--remote-debugging-port={port} --remote-allow-origins=*"
            ));
        }
    }
    let webview = builder.build(&window).context("创建 WebView2 控件失败")?;

    let mut state = AppState {
        library_dir: default_library_dir(),
        cached: std::collections::HashMap::new(),
    };

    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::Wait;
        match event {
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                *control_flow = ControlFlow::Exit;
            }
            Event::UserEvent(UserEvent::Ipc(body)) => {
                let reply = match serde_json::from_str::<IpcRequest>(&body) {
                    Ok(req) => match handle_command(&mut state, &req.cmd, &req.args) {
                        Ok(result) => json!({ "id": req.id, "ok": true, "result": result }),
                        Err(e) => json!({ "id": req.id, "ok": false, "error": format!("{e:#}") }),
                    },
                    Err(e) => json!({ "id": 0, "ok": false, "error": format!("IPC 解析失败：{e}") }),
                };
                let js = format!("window.__gfontReceive({});", js_literal(&reply));
                match webview.evaluate_script(&js) {
                    Ok(()) => append_log("[ipc_out] ok\n"),
                    Err(e) => append_log(&format!("[ipc_out] err: {e}\n")),
                }
            }
            _ => {}
        }
    });
}
