# kdraw-gfont-tools — 奎享雕刻自定义字库制作工具

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

逆向破解了奎享雕刻（派曦写字机上位机软件）的 `.gfont` 字体格式，提供一套**从 hanzi-writer 标准笔顺数据生成可用的 gfont 字库**的开源管线。

**效果**：生成的字库在奎享雕刻中正常显示/书写，名字可自定义（HANZI），缩放与内置字体一致，支持 9700+ 汉字（标准楷书笔顺）。

## 为什么做这个

奎享雕刻的字体只有两个官方来源：软件内下载（手写体为主，标准字体少）和奎享造字（需手动录入 6000 字）。市面上的 TTF→gfont 转换服务（如聚梦坊）是付费的，且转换结果**没有笔顺**。

本项目开源了一条免费路线：使用 [hanzi-writer-data](https://github.com/chanind/hanzi-writer-data)（MIT 协议，9574 字标准笔顺数据）生成 gfont 字库。

## gfont 格式（逆向结论）

```
.gfont 文件 = 8字节文件头 + 容器头 + ZIP
```

> **加密头已解**（2026-10-18）：第三方字库的加密容器头可以解出名字/作者/X，并使用同一套 TEA 回写。
> 详见 [docs/加密头解密.md](docs/加密头解密.md)，工具 `tools/gfont_header.py`。

### 容器头（两种版本）
- **新版明文**（方正兰亭等官方字库）：
  ```
  "enjoy" (5B magic)
  [u32 BE 字符串数] 4 × ([u16 BE 长度][UTF-8 字符串])  # 名字/作者/描述/空
  [u16 BE 缩放参考值 X]  # 渲染大小 ∝ 数据范围/X，需与内置字体校准
  [u16 BE 0]
  [u16 BE 字符数]
  [u16 BE 0]
  [u32 BE 预览记录数] + N × 预览记录
  ```
  预览记录 = `[u16 码点][u32 浮点数][float32 BE 坐标...][u32 点数][标志数组]`
- **旧版加密**（楷体/宋体等用户上传字库）：同一结构但整体加密（KvenjoyEncrypt.dll），无法直接编辑。

### ZIP 部分
每字一个文件，**文件名 = Unicode 十进制码点**（如 `27494` = 武），DEFLATE 压缩：
```
[u16 BE 码点][u16 0][u16 BE 浮点个数][float32 BE x,y,x,y...][u32 BE 点数N][N字节标志]
```
标志：`0x00` = 笔段起点（抬笔移动），`0x01` = 续笔。每段 = 一笔。

### 坐标
- **y 轴朝下**（屏幕坐标）；x 以 0 为中心，字符中心 y ≈ -160
- hanzi-writer medians（y-up, 0..1024）→ gfont 的换算（经 300 字最小二乘校准）：
  ```
  gx = 0.4715 * (hx - 512) + 1.8
  gy = -0.4587 * (hy - 512) - 213.5   # 注意 y 翻转！
  ```

### 缩放
容器头的 `[u16 X]` 字段 = 设计参考值。内置字库的 X 与各自数据范围匹配；自制字库需要**实测校准**（本项目 hanzi-writer 数据取 X=650 与内置字体一致，数据 maxW≈450）。

## 使用方法

```bash
# 1. 准备数据
#    - all.json: 从 chanind/hanzi-writer-data 仓库获取 data/all.json
#    - base.gfont: 任意一个旧版加密 gfont（提供标点/符号数据回退，如楷体）

# 2. 生成
python3 build_hanzi_font_full.py all.json base.gfont HANZI_kvenjoy_minis.gfont "HANZI"

# 3. 复制到软件字体目录（Windows）
copy HANZI_kvenjoy_minis.gfont "C:\Program Files (x86)\kdraw(x64)\gcodeFonts\"
# 重启奎享雕刻即可在字体列表中看到
```

> ⚠️ 脚本依赖 `hw2gfont.py`（同目录）。**不要上传商业 gfont/TTF 文件**，仅使用脚本和数据即可。

## 已验证

- 单字数据替换测试（武→方块）✓
- 明文头部 + 自定义名字（HANZI）✓
- 缩放校准（X=650 与其他字体一致）✓
- 全量 9716 字（hanzi-writer 9574 ∪ 基底字库标点），含新增生僻字 ✓

## 相关链接

- [hanzi-writer-data](https://github.com/chanind/hanzi-writer-data) — 汉字笔顺数据（MIT）
- [hanzi-writer](https://github.com/chanind/hanzi-writer) — 汉字笔顺动画库

## 致谢

- **逆向分析与开发**：deepseek-v4-flash（AI 助手 Minis，由用户 ZLF0621 发起并全程参与真机验证）
- **数据来源**：[hanzi-writer-data](https://github.com/chanind/hanzi-writer-data)（MIT，作者 Chanind）
- 本仓库的格式逆向、坐标校准、缩放调参均在真实设备（派曦 P22 + 奎享雕刻）上验证

## License

本仓库采用 [MIT + NO CLAUDE License（MITNC-1.0）](LICENSE)，SPDX 标识符 `LicenseRef-MITNC-1.0`：对 Anthropic, PBC 及其关联方、代其行事的人员，以及由其运营的爬虫、训练/蒸馏/评估管线、产品和内部研究模型之外的所有人，按 MIT 式条款授权；排除对象不获任何授权，并明确保留文本与数据挖掘权。

OSI 的开源定义（第 5 条）不允许针对特定个人或组织设限，因此 MITNC-1.0 属于 source-available（源代码可用），不是 OSI 认可的开源许可证；GitHub 会将其标为 “Other / 自定义”。

本仓库不含任何奎享/派曦商业数据；使用基底字体需用户自备已授权文件。`hanzi-writer-data` 的笔顺数据为第三方作品（MIT，作者 Chanind），按其原许可证使用，不在本仓库许可证的重新许可范围内。
