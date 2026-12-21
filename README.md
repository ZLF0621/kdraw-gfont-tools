# kdraw-gfont-tools — 奎享雕刻自定义字库工具（Rust + WebView2）

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

逆向奎享雕刻（派曦写字机上位机）的 `.gfont` 字体格式，并提供一套**从通用笔顺数据生成、补全、校验与预览 gfont 字库**的完整工具链。

当前主实现为 **Rust（`kdraw-gfont` 0.2.0）**：核心库 + 命令行 + 系统 WebView2 图形界面。
Windows 10/11 自带 WebView2 Runtime；程序不依赖 Python、JRE 或任何常驻服务。

## 图形界面

直接双击或运行：

```powershell
cargo build --release
.\target\release\kdraw-gfont.exe          # 无参数 = 打开图形界面
.\target\release\kdraw-gfont.exe gui      # 显式打开图形界面
```

界面按上一次讨论定稿的四个工作任务组织，全部调用 Rust 后端，没有演示数据：

| 页面 | 作用 |
|---|---|
| **启动台** | 扫描字库目录、最近字库、数学符号覆盖概况、操作记录 |
| **字库工作台** | 三栏布局：左库列表 / 中 8 列字形网格 + 底部大字预览 / 右检查器；支持搜索、区间过滤、笔画高亮、元数据另存、导出预览与整行样张 |
| **制字流水线** | 四步向导：数据源 → 字体参数 → 预览与校验 → 导出；右侧摘要实时复述产出；生成后自动跑校验门 |
| **对位台** | 目标库 / 捐助库并排；共有汉字中位数拟合 `s / ox / oy`；差异表 + 真实笔画对照预览；一键生成并校验 |
| **校验** | 头零残余、ZIP 完整、条目数、原有条目、未增补汉字等校验门；数学符号与高度比；导出 JSON 报告 |
| **覆盖矩阵** | 扫描目录内全部 `.gfont`，96 个数学符号逐库对照，列目标缺失与可提供捐助库 |

界面配色：启动台固定为青瓷色板（方案 C），工作台默认暖纸色（方案 A），右上角可切换为青瓷（方案 E）。

环境变量：

- `KFONT_DIR`：默认字库目录（缺省 `C:\Program Files (x86)\kdraw(x64)\gcodeFonts`）。
- `KDRAW_GFONT_UI_DIR`：开发时从该目录读取 `ui/{index.html,app.css,app.js}`，不必重新编译。

### 界面截图

| 启动台 | 字库工作台 |
|---|---|
| ![启动台](docs/screenshots/01-启动台.png) | ![字库工作台](docs/screenshots/02-字库工作台.png) |
| **制字流水线** | **对位台** |
| ![制字流水线](docs/screenshots/03-制字流水线.png) | ![对位台](docs/screenshots/04-对位台.png) |
| **校验** | **覆盖矩阵** |
| ![校验](docs/screenshots/05-校验.png) | ![覆盖矩阵](docs/screenshots/06-覆盖矩阵.png) |

实现细节见 [`docs/界面与实现.md`](docs/界面与实现.md)。

## 命令行

```powershell
kdraw-gfont <命令> ...
```

| 命令 | 说明 |
|---|---|
| `inspect <字库> [--json]` | 解析 8B 文件头 / 明文 `enjoy` 头 / 加密头（TEA-16），输出名字、作者、X、字符数、预览数与头残余 |
| `build <all.json> <基底.gfont> <输出.gfont>` | 从 hanzi-writer `all.json` + 基底字库生成明文头新字库；可选 `--name` `--x` `--author` `--desc` |
| `fill <目标> <捐助> <输出>` | 按共有汉字拟合缩放/平移，补入捐助库白名单非汉字符号；可选 `--name` `--x` `--author` `--desc` `--scale` `--keep-header` `--json` |
| `fill-spec <spec.json> <捐助> [--outdir]` | 按 specs 批量补符号 |
| `set-x <字库> <输出> <X>` | 改 X 缩放参考值；明文头与 v5–v9 加密头都支持，加密头等长回写 |
| `meta <字库> <输出> [--name --author --desc --x]` | 改明文头元数据并另存 |
| `verify <产物> [--target <基准>] [--json]` | 校验容器头、ZIP、条目数、原条目字节、符号覆盖与高度比 |
| `library <目录> [--json]` | 只读 ZIP 条目名扫描字库目录，不解压字形 |
| `coverage <目录> [--target 文件名] [--json]` | 数学符号覆盖矩阵与缺失清单 |
| `render <字库> <输出.svg> <码点...> [--cols 8]` | 等 em 框字形网格 SVG |
| `sample <字库> <输出.svg> --text "一行" ...` | 按字格步进排版整行样张 |

码点可以写 `0x221A`、`U+221A`、`221A`、十进制，或单个字符。

示例：

```powershell
# 生成（默认名 HANZI、X=650）
kdraw-gfont build all.json base.gfont HANZI.gfont --name HANZI --x 650

# 以陈继世6加符号为标准补全数学符号
kdraw-gfont fill HANZI.gfont 陈继世6加符号.gfont HANZI加符号.gfont `
  --name HANZI加符号 --x 650 --author minis --desc "标准笔顺楷体 + 数学符号"

# 校验并输出 JSON
kdraw-gfont verify HANZI加符号.gfont --target HANZI.gfont --json
```

## 格式实现

```
.gfont = [8B 文件头] + [容器头] + [预览区（明文）] + [ZIP 字形区]
```

- **明文容器头（v3 `enjoy`）**：`"enjoy" + u32 字符串数 + (u16 长度 + UTF-8)×4 + u16 X + u16 0 + u16 字符数 + u16 0 + u32 预览数 + 预览记录`。
- **加密容器头（v5–v9）**：`u32 版本 + u32 L + L 字节密文`，密文为 16 轮 TEA 的自定义 CBC 封装（固定 16 字节密钥）；解密后的字段为 `readUTF 签名 / u32 类型 / readUTF 名字 / 作者 / 描述 / u32 X / u32 字符数`，随后按版本读取附加 UTF 字段与 v9 的 6 个 float。
- **ZIP 字形区**：条目名 = 十进制码点；非 BMP 字符按 Java 习惯写成 `高代理_低代理`。
  - v1–v7 条目：`[u16 码点][u16 0][u16 浮点个数][f32 x,y...][u32 点数][flags]`
  - v8+ 条目：`[u16 名长]["UTF 名称"][u32 浮点个数][f32...][u32 标记数][flags]`（v9 在名称后多一个 float）
- **预览区**：v7 及以下以 u16 码点开头，v8+ 使用 `readUTF` 名称，v9+ 多一个 float；随后是浮点数组与标志数组。
- **坐标**：gfont y 轴朝下；hanzi-writer medians（y 向上，0..1024）换算：
  `gx = 0.4715*(hx-512)+1.8`，`gy = -0.4587*(hy-512)-213.5`。
- **缩放**：渲染大小 ∝ 数据范围 / 头部 X；hanzi-writer 数据常用 X=650。

算法常量与逆向结论来自 `docs/gfont格式文档.md`、`docs/加密头解密.md`、`docs/符号补全方案.md`。

## 已验证

- 本机 23 个真实字库全部完成目录扫描；明文头、v5–v9 加密头全部识别，无未知头。
- 对 96 个数学符号样本，`fill` 结果与 Python 版 `fill_symbols.py` 的标定值一致（如 HANZI：`s=1.0209, ox=-13.1, oy=17.6`，新增 837 项，条目 9716 → 10553）。
- 逐条对比解压后的字形数据：`build` 产物与既有 `HANZI_kvenjoy_minis.gfont` 的 9716 个条目**逐字节一致**；`fill` 产物与既有 `HANZI加符号_kvenjoy_minis.gfont` 的 10553 个条目**逐字节一致**。ZIP 压缩流因 deflate 实现不同体积相差约 0.5%，不影响软件读取。
- `set-x` 对加密头（陈继世6，X 600→650）等长回写后：头仍可解密、X 正确、ZIP 条目逐字节未改。
- v8 宋体（21081 条，加密头）可解析、可渲染；用其做目标补符号会转码成 v3 条目并补齐到 96/96。
- `cargo test --lib`：4 个单元测试（TEA 往返、容器封装往返、条目名往返、v8 条目解码）。

## 目录

```
Cargo.toml / Cargo.lock        Rust 工程（库 + 二进制）
src/format.rs                  gfont 常量、TEA 解密/加密、ZIP 起点定位
src/glyph.rs                   字形条目编解码（v1–v7 / v8+）、预览记录
src/font.rs                    容器头解析、ZIP 读写、明文头构建、X/元数据回写
src/build.rs                   all.json + 基底 → 新字库
src/fill.rs                    符号补全、中位数标定、预检计划
src/verify.rs                  校验门、目录扫描、覆盖矩阵
src/render.rs                  SVG 预览/样张
src/gui.rs                     WebView2 窗口、IPC 命令分发
ui/                            内嵌 HTML/CSS/JS
docs/                          格式、加密头、符号补全文档与界面截图
tools/ / build_*.py / hw2gfont.py   旧 Python 实现，保留作参考与回归对照
re/                            逆向过程脚本与产物（本地，不提交）
```

## 与旧 Python 版的关系

Rust 版覆盖生产路径：构建、符号补全、校验、覆盖分析、明文/加密头读取与回写、SVG 渲染，以及图形界面的全部动作。旧 Python 脚本不再被 Rust 版调用；它们留在原路径便于对照行为或复核逆向结论。`re/` 下的一次性逆向脚本与 `glyph_compose*.py` 的“手工拼装 17 个符号”过程属于生成标准捐助字库的一次性工序，未作为运行时功能重复实现。

## 相关链接

- [hanzi-writer-data](https://github.com/chanind/hanzi-writer-data) — 汉字笔顺数据（MIT）
- [hanzi-writer](https://github.com/chanind/hanzi-writer) — 汉字笔顺动画库

## 致谢

- **逆向分析与开发**：deepseek-v4-flash（AI 助手 Minis，由用户 ZLF0621 发起并全程参与真机验证）
- **Rust 重写与界面**：deepseek-v4.1-flash（AI 助手 Deepseek Harness，按用户 ZLF0621 的定稿方案实现）
- **数据来源**：[hanzi-writer-data](https://github.com/chanind/hanzi-writer-data)（MIT，作者 Chanind）
- 格式逆向、坐标校准、缩放调参均在真实设备（派曦 P22 + 奎享雕刻）上验证

## License

本仓库采用 [MIT + NO CLAUDE License（MITNC-1.0）](LICENSE)，SPDX 标识符 `LicenseRef-MITNC-1.0`：对 Anthropic, PBC 及其关联方、代其行事的人员，以及由其运营的爬虫、训练/蒸馏/评估管线、产品和内部研究模型之外的所有人，按 MIT 式条款授权；排除对象不获任何授权，并明确保留文本与数据挖掘权。作者反对任何人/组织对开源成果的践踏和剽窃，并严厉斥责这种行为。

本仓库不含任何奎享/派曦商业数据；使用基底字体需用户自备已授权文件。`hanzi-writer-data` 的笔顺数据为第三方作品（MIT，作者 Chanind），按其原许可证使用，不在本仓库许可证的重新许可范围内。
