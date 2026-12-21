/* kdraw-gfont WebView2 前端：所有数据都来自 Rust 后端 IPC */
'use strict';

const ICON = {
  folder: '▸', open: '↥', play: '▶', check: '✓', cross: '×', arrow: '→', back: '←',
};
const MATH_FALLBACK = [];

const S = {
  hello: null,
  version: '0.2.0',
  libraryDir: '',
  library: [],
  theme: 'paper',
  view: 'home',
  busy: false,
  work: { path: '', data: null, filter: 'all', query: '', page: 0, pageSize: 64, selected: null, cache: {}, stroke: -1, libQuery: '', pageLoading: false },
  wizard: { step: 1, allJson: '', base: '', out: '', name: 'HANZI', x: 650, author: 'minis', desc: '标准笔顺楷体', stats: null, sample: null, report: null, verify: null, statsKey: '' },
  compare: { target: '', donor: '', plan: null, scaleInput: '', out: '', name: '', x: '', author: '', desc: '', keepHeader: false, previewCp: null, viewTarget: null, viewDonor: null, diffFilter: 'math', result: null, loading: false },
  verify: { product: '', target: '', report: null, loading: false },
  coverage: { target: '', matrix: null, loading: false },
};

let history = [];
try { history = JSON.parse(localStorage.getItem('kdraw.history') || '[]'); } catch (e) { history = []; }

const pending = new Map();
let nextId = 1;

function call(cmd, args = {}) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    try {
      window.ipc.postMessage(JSON.stringify({ id, cmd, args }));
    } catch (e) {
      pending.delete(id);
      reject(new Error('IPC 通道不可用：' + e));
    }
  });
}

window.__gfontReceive = function (msg) {
  if (!msg || typeof msg !== 'object') return;
  const p = pending.get(msg.id);
  if (!p) return;
  pending.delete(msg.id);
  if (msg.ok) p.resolve(msg.result);
  else p.reject(new Error(msg.error || '未知错误'));
};

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const cpHex = (cp) => 'U+' + Number(cp).toString(16).toUpperCase().padStart(4, '0');
const charOf = (cp) => { try { return String.fromCodePoint(cp); } catch (e) { return ''; } };
const fmt = (n, d = 0) => Number(n).toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d });
const fmtBytes = (n) => {
  n = Number(n) || 0;
  if (n >= 1048576) return (n / 1048576).toFixed(2) + ' MB';
  if (n >= 1024) return (n / 1024).toFixed(1) + ' KB';
  return n + ' B';
};
const baseName = (p) => String(p || '').split(/[\\/]/).pop();
const dirName = (p) => String(p || '').split(/[\\/]/).slice(0, -1).join('\\');
const timeAgo = (sec) => {
  if (!sec) return '';
  const d = new Date(sec * 1000);
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 3600) return Math.max(1, Math.floor(diff / 60)) + ' 分钟前';
  if (diff < 86400) return Math.floor(diff / 3600) + ' 小时前';
  if (diff < 86400 * 7) return Math.floor(diff / 86400) + ' 天前';
  return `${d.getMonth() + 1}-${String(d.getDate()).padStart(2, '0')}`;
};
const isCjkCp = (cp) => (cp >= 0x3400 && cp <= 0x4DBF) || (cp >= 0x4E00 && cp <= 0x9FFF) || (cp >= 0xF900 && cp <= 0xFAFF) || (cp >= 0x20000 && cp <= 0x2FA1F) || (cp >= 0x3000 && cp <= 0x303F) || (cp >= 0xFF00 && cp <= 0xFFEF);
const isMathCp = (cp) => (S.hello?.math_cps || MATH_FALLBACK).includes(cp);
const shortFontName = (n) => String(n).replace(/\.gfont$/i, '').split('_kvenjoy')[0].split('_xiongzai')[0];
const headerKindLabel = (k) => k === 'plain' ? '明文头' : k === 'encrypted' ? '加密头' : '未知头';

function status(text) { const el = $('#statusLeft'); if (el) el.textContent = text; }
function statusRight(text) { const el = $('#statusRight'); if (el) el.textContent = text; }
let toastTimer = null;
function toast(text, isErr = false) {
  const el = $('#toast');
  el.textContent = text;
  el.className = 'toast show' + (isErr ? ' err' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = 'toast'; }, 3200);
}
function setBusy(on, text = '正在处理…') {
  S.busy = on;
  $('#busyText').textContent = text;
  $('#busy').classList.toggle('hidden', !on);
}
function addHistory(text, ok = true) {
  history.unshift({ text, ok, time: Date.now() });
  history = history.slice(0, 12);
  try { localStorage.setItem('kdraw.history', JSON.stringify(history)); } catch (e) {}
  const box = $('#historyList');
  if (box) box.innerHTML = historyHtml();
}

/* ---------- 通用 SVG ---------- */
function guidesSvg() {
  return `<g stroke="currentColor" stroke-opacity=".16" fill="none" stroke-width="1" vector-effect="non-scaling-stroke">
    <rect x="-225" y="-450" width="450" height="450"/>
    <line x1="-225" y1="-225" x2="225" y2="-225" stroke-dasharray="5 5"/>
    <line x1="0" y1="-450" x2="0" y2="0" stroke-dasharray="5 5"/>
    <line x1="-225" y1="-450" x2="225" y2="0" stroke-dasharray="5 5"/>
    <line x1="225" y1="-450" x2="-225" y2="0" stroke-dasharray="5 5"/>
  </g>`;
}
function segmentSvg(segments, highlight = -1) {
  return segments.map((seg, i) => {
    const pts = seg.map((p) => `${Number(p[0]).toFixed(2)},${Number(p[1]).toFixed(2)}`).join(' ');
    const dim = highlight >= 0 && i !== highlight;
    return `<polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="${highlight === i ? 3.2 : 2.1}" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke" opacity="${dim ? .18 : 1}"/>`;
  }).join('');
}
function dynamicViewBox(view, tf) {
  let x0 = -225, x1 = 225, y0 = -450, y1 = 0;
  if (view && view.bbox) {
    const [w, h, cx, cy] = view.bbox;
    let a = cx - w / 2, b = cx + w / 2, c = cy - h / 2, d = cy + h / 2;
    if (tf) { a = a * tf.s + tf.ox; b = b * tf.s + tf.ox; c = c * tf.s + tf.oy; d = d * tf.s + tf.oy; }
    x0 = Math.min(x0, a - 16); x1 = Math.max(x1, b + 16);
    y0 = Math.min(y0, c - 16); y1 = Math.max(y1, d + 16);
  }
  return `${x0.toFixed(2)} ${y0.toFixed(2)} ${(x1 - x0).toFixed(2)} ${(y1 - y0).toFixed(2)}`;
}
function glyphSvg(view, o = {}) {
  if (!view) return '';
  const guides = o.guides ? guidesSvg() : '';
  const vb = dynamicViewBox(view, null);
  return `<svg class="${o.cls || ''}" style="width:100%;height:100%;display:block" viewBox="${vb}" preserveAspectRatio="xMidYMid meet">${guides}${segmentSvg(view.segments, typeof o.highlight === 'number' ? o.highlight : -1)}</svg>`;
}
function transformedGlyphSvg(view, s, ox, oy, o = {}) {
  if (!view) return '';
  const guides = o.guides ? guidesSvg() : '';
  const vb = dynamicViewBox(view, { s, ox, oy });
  return `<svg class="${o.cls || ''}" style="width:100%;height:100%;display:block" viewBox="${vb}" preserveAspectRatio="xMidYMid meet">${guides}<g transform="translate(${ox} ${oy}) scale(${s})">${segmentSvg(view.segments)}</g></svg>`;
}

/* ---------- 顶栏 / 渲染入口 ---------- */
function renderTop() {
  const app = $('#app');
  app.dataset.view = S.view;
  app.dataset.theme = S.theme;
  $$('#mainNav button').forEach((b) => b.classList.toggle('active', b.dataset.view === S.view));
  $('#libraryLabel').textContent = S.libraryDir ? baseName(S.libraryDir) || S.libraryDir : '未选择目录';
  $('#themeLabel').textContent = S.theme === 'paper' ? '纸色' : '青瓷';
  statusRight(`WebView2 · kdraw-gfont v${S.version}`);
}
function render() {
  renderTop();
  const stage = $('#stage');
  if (S.view === 'home') stage.innerHTML = renderHome();
  else if (S.view === 'work') stage.innerHTML = renderWork();
  else if (S.view === 'build') stage.innerHTML = renderBuild();
  else if (S.view === 'compare') stage.innerHTML = renderCompare();
  else if (S.view === 'verify') stage.innerHTML = renderVerify();
  else if (S.view === 'coverage') stage.innerHTML = renderCoverage();
  const modalRoot = $('#modalRoot');
  if (!S.modal) modalRoot.innerHTML = '';
}
function navigate(view) {
  S.view = view;
  closeModal();
  render();
  if (view === 'work' && S.work.data && !S.work.cache[S.work.selected]) loadPage();
  if (view === 'build' && S.wizard.allJson && S.wizard.base && !S.wizard.stats) loadWizardStats();
  if (view === 'coverage' && !S.coverage.matrix) loadCoverage();
}

/* ---------- 启动台 ---------- */
function recentFonts() { return [...S.library].sort((a, b) => (b.modified || 0) - (a.modified || 0)); }
function historyHtml() {
  if (!history.length) return '<div class="hint">还没有操作记录。生成或校验一次字库后会出现在这里。</div>';
  return history.map((h) => `<div class="history-row"><span class="h-dot ${h.ok ? '' : 'bad'}"></span><span class="h-text">${esc(h.text)}</span><span class="h-time">${timeAgo(h.time / 1000)}</span></div>`).join('');
}
function renderHome() {
  const recent = recentFonts();
  const totalEntries = S.library.reduce((a, f) => a + (f.entries || 0), 0);
  const full = S.library.filter((f) => f.math_total && f.math_have >= f.math_total).length;
  const avg = S.library.length ? S.library.reduce((a, f) => a + (f.math_have || 0), 0) / S.library.length : 0;
  const rows = recent.slice(0, 8).map((f) => {
    const pct = f.math_total ? Math.round(f.math_have * 100 / f.math_total) : 0;
    return `<button class="rec-row" data-act="home-open" data-arg="${esc(f.path)}">
      <span class="rec-glyph">${esc((f.display_name || f.file_name || '字').slice(0, 1))}</span>
      <span class="rec-name"><b>${esc(f.display_name || f.file_name)}</b><small>${esc(f.file_name)} · ${fmt(f.entries)} 字 · X ${f.x || '—'} · ${headerKindLabel(f.header_kind)}</small></span>
      <span class="rec-bar ${pct < 100 ? 'warm' : ''}"><i style="width:${pct}%"></i></span>
      <span class="rec-pct">${pct}%</span>
      <span class="pill ${f.header_kind === 'plain' ? 'ok' : 'lock'}">${f.header_kind === 'plain' ? '明文' : '加密'}</span>
      <span class="rec-time">${timeAgo(f.modified)}</span>
    </button>`;
  }).join('');
  const empty = !S.library.length;
  const libLabel = S.libraryDir || '字库目录';
  return `<div class="view home">
    <section class="home-main">
      <div class="greet">
        <div><h1>今天写哪一笔？</h1><p>本地字库工作台 · 解析、制字、补符号、校验一条线。</p></div>
        <div class="local-chip" title="${esc(libLabel)}"><i></i><span>${esc(libLabel)}</span></div>
      </div>
      <div class="hero-row">
        <div class="hero">
          <svg class="hero-art" viewBox="-225 -450 450 450"><g stroke="currentColor" stroke-width="10" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M-100 -360 L80 -360 M-140 -260 L130 -260 M-170 -150 L150 -150 M0 -380 L0 -40 M-70 -120 C-40 -60 20 -30 90 -10 M90 -130 C40 -80 -20 -40 -90 -10"/></g></svg>
          <div class="eyebrow">KFONT STUDIO · 本地工具</div>
          <h2>从笔顺数据到可用字库</h2>
          <p>选一份 hanzi-writer all.json 与基底 gfont，四步生成带明文容器头的新字库。没有云端、没有账号，所有字节都在本机处理。</p>
          <div class="hero-actions">
            <button class="btn-cream" data-act="nav" data-arg="build">开始制作字库 →</button>
            <button class="btn-ghost-light" data-act="home-pick">打开现有字库</button>
          </div>
        </div>
        <div class="hero-side">
          <button class="side-card tone" data-act="nav" data-arg="compare">
            <span class="side-icon">补</span>
            <span class="side-text"><b>符号补全</b><small>用捐助库补齐缺失的数学符号与希腊字母</small></span>
            <span class="side-arrow">→</span>
          </button>
          <button class="side-card" data-act="nav" data-arg="verify">
            <span class="side-icon">验</span>
            <span class="side-text"><b>产物校验</b><small>头零残余、ZIP 完整、条目数、原有字节</small></span>
            <span class="side-arrow">→</span>
          </button>
        </div>
      </div>
      <div class="quick-row">
        <button class="quick" data-act="home-pick"><span class="quick-icon">开</span><span><b>打开字库</b><small>选择 .gfont 文件</small></span></button>
        <button class="quick" data-act="nav" data-arg="compare"><span class="quick-icon">补</span><span><b>对位补符号</b><small>基准库 → 目标库</small></span></button>
        <button class="quick" data-act="nav" data-arg="coverage"><span class="quick-icon">表</span><span><b>覆盖矩阵</b><small>96 个数学符号逐库对照</small></span></button>
        <button class="quick" data-act="change-library"><span class="quick-icon">库</span><span><b>扫描目录</b><small>切换字库文件夹</small></span></button>
      </div>
      <div class="section-head"><b>最近字库</b><button class="link" data-act="change-library">更换目录</button></div>
      <div class="recent card">${empty ? `<div class="empty"><b>这个目录里还没有 .gfont</b><span>选择奎享雕刻的 gcodeFonts 目录，或直接打开单个文件。</span><button class="btn primary small" data-act="change-library">选择字库目录</button></div>` : rows}</div>
    </section>
    <aside class="home-side">
      <div class="panel tone">
        <h3>开始三步 <span class="pill">本地处理</span></h3>
        <div class="step-list">
          <div class="step-item"><span class="step-num">1</span><div><b>准备数据源</b><small>all.json（笔顺） + 基底 .gfont（回退符号）</small></div></div>
          <div class="step-item"><span class="step-num">2</span><div><b>定参数出字</b><small>名字、X 缩放参考值、作者与描述</small></div></div>
          <div class="step-item"><span class="step-num">3</span><div><b>校验后交付</b><small>头零残余、ZIP 完整、条目数一致</small></div></div>
        </div>
        <div style="margin-top:12px"><button class="btn primary small" data-act="nav" data-arg="build">打开制字流水线</button></div>
      </div>
      <div class="panel">
        <h3>字库概况 <button class="link" data-act="refresh-library">刷新</button></h3>
        <div class="stats-grid">
          <div class="stat"><b>${fmt(S.library.length)}</b><small>扫描到字库</small></div>
          <div class="stat"><b>${fmt(totalEntries)}</b><small>条目总数</small></div>
          <div class="stat"><b>${full}</b><small>数学符号 100%</small></div>
          <div class="stat"><b>${avg.toFixed(1)}</b><small>平均符号覆盖 /96</small></div>
        </div>
      </div>
      <div class="panel">
        <h3>操作记录</h3>
        <div class="history-list" id="historyList">${historyHtml()}</div>
      </div>
    </aside>
  </div>`;
}

/* ---------- 字库工作台 ---------- */
function workFiltered() {
  const w = S.work; const d = w.data; if (!d) return [];
  let list = d.codepoints;
  if (w.filter === 'hanzi') list = list.filter(isCjkCp);
  else if (w.filter === 'symbol') list = list.filter((cp) => !isCjkCp(cp) && cp >= 0x20);
  else if (w.filter === 'preview') list = list.filter((cp) => d.preview_cps.includes(cp));
  else if (w.filter === 'math') list = list.filter(isMathCp);
  else if (w.filter === 'missingmath') list = d.missing_math.slice();
  const q = w.query.trim();
  if (q) {
    let cp = null;
    if (q.length === 1) cp = q.codePointAt(0);
    else if (/^u\+[0-9a-f]{1,6}$/i.test(q)) cp = parseInt(q.slice(2), 16);
    else if (/^(0x)?[0-9a-f]{2,6}$/i.test(q)) cp = parseInt(q.replace(/^0x/i, ''), 16);
    else if (/^\d{2,7}$/.test(q)) cp = parseInt(q, 10);
    if (q.length === 1 || cp !== null) {
      const range = /^([0-9a-f]{2,6})\s*-\s*([0-9a-f]{2,6})$/i.exec(q);
      if (range) { const a = parseInt(range[1], 16), b = parseInt(range[2], 16); list = list.filter((x) => x >= a && x <= b); }
      else list = list.filter((x) => x === cp);
    } else {
      const needle = q.toLowerCase();
      list = list.filter((x) => cpHex(x).toLowerCase().includes(needle) || String.fromCodePoint(x).includes(needle));
    }
  }
  return list;
}
function workPageCount() { return Math.max(1, Math.ceil(workFiltered().length / S.work.pageSize)); }
function workFilterLabel() {
  const f = S.work.filter;
  return f === 'math' ? '数学符号' : f === 'missingmath' ? '缺失数学符号' : f === 'hanzi' ? '汉字区段' : f === 'preview' ? '字库预览' : f === 'symbol' ? '非汉字符号' : '全部字符';
}
function workCellsHtml() {
  const w = S.work; const list = workFiltered();
  const start = w.page * w.pageSize; const cps = list.slice(start, start + w.pageSize);
  if (!cps.length) return `<div class="empty" style="grid-column:1/-1"><b>没有匹配的字符</b><span>换一个搜索词，或切回「全部」。</span></div>`;
  return cps.map((cp) => {
    const g = w.cache[cp];
    return `<button class="glyph-cell ${w.selected === cp ? 'selected' : ''}" data-act="wf-select" data-arg="${cp}" title="${cpHex(cp)}">
      <div class="g-svg">${g ? glyphSvg(g) : ''}</div>
      <span class="g-cp">${cpHex(cp)}</span>
    </button>`;
  }).join('');
}
function workPreviewHtml() {
  const w = S.work; const d = w.data;
  if (!d) return '';
  const cp = w.selected; const g = cp != null ? w.cache[cp] : null;
  const ch = cp != null ? charOf(cp) : '';
  const pv = g ? glyphSvg(g, { guides: true, highlight: w.stroke }) : `<div class="empty"><b>${cp != null ? cpHex(cp) : '未选择'}</b><span>${cp != null && !d.codepoints.includes(cp) ? '这个码点在本字库中缺失' : '从网格中选择一个字'}</span></div>`;
  const pills = g ? g.segments.map((seg, i) => `<button class="stroke-pill ${w.stroke === i ? 'active' : ''}" data-act="wf-stroke" data-arg="${i}">${i + 1} · ${seg.length}</button>`).join('') : '';
  return `<div class="big-glyph-box" title="${cp != null ? cpHex(cp) : ''}">${pv}</div>
    <div class="preview-info">
      <h3>${esc(ch || '—')}<small>${cp != null ? cpHex(cp) : ''}</small></h3>
      <div class="p-meta">${g ? `${g.strokes} 笔 · ${g.points_count} 个点${g.bbox ? ` · 宽 ${g.bbox[0].toFixed(0)} / 高 ${g.bbox[1].toFixed(0)}` : ''}` : '等待字形数据'}</div>
      <div class="stroke-pills">${pills || '<span class="hint">没有笔画数据</span>'}</div>
      <div class="preview-actions">
        <button class="btn small" data-act="wf-prev">← 上一个</button>
        <button class="btn small" data-act="wf-next">下一个 →</button>
        ${w.stroke >= 0 ? '<button class="btn small ghost" data-act="wf-stroke" data-arg="-1">显示全部笔画</button>' : ''}
      </div>
    </div>`;
}
function workGatesMiniHtml() {
  const d = S.work.data; if (!d || !d.verify) return '<div class="hint">打开字库后显示校验摘要。</div>';
  return `<div class="gates">${d.verify.gates.slice(0, 4).map(gateHtml).join('')}</div>`;
}
function workInspectorHtml() {
  const w = S.work; const d = w.data; if (!d) return '';
  const info = d.info; const h = info.header;
  const cp = w.selected; const g = cp != null ? w.cache[cp] : null;
  const pct = d.math_total ? Math.round(d.math_have * 100 / d.math_total) : 0;
  const headRows = h.kind === 'plain'
    ? `<dt>容器头</dt><dd>明文 enjoy · v${info.version}</dd><dt>名字</dt><dd>${esc(d.display_name || '—')}</dd><dt>作者</dt><dd>${esc(d.author || '—')}</dd><dt>描述</dt><dd>${esc(d.desc || '—')}</dd>`
    : h.kind === 'encrypted'
      ? `<dt>容器头</dt><dd>加密 v${h.version} · 签名 ${esc(h.signature)}</dd><dt>名字</dt><dd>${esc(h.name)}</dd><dt>作者</dt><dd>${esc(h.author)}</dd><dt>描述</dt><dd>${esc(h.desc || '—')}</dd>`
      : `<dt>容器头</dt><dd class="warn">${esc(h.reason || '未知')}</dd>`;
  return `<div class="insp-block">
      <div class="insp-title">字库信息 <span class="mono">${fmt(info.zip_entries)} 条目</span></div>
      <dl class="kv">
        <dt>文件</dt><dd title="${esc(info.path)}">${esc(info.file_name)}</dd>
        <dt>文件大小</dt><dd>${fmtBytes(info.file_size)}</dd>
        ${headRows}
        <dt>X 缩放值</dt><dd class="mono">${d.x || '—'}</dd>
        <dt>ZIP 偏移</dt><dd class="mono">${fmt(info.zip_offset)} B</dd>
        <dt>有效字形</dt><dd class="mono">${fmt(info.glyphs_with_points)}</dd>
      </dl>
    </div>
    <div class="insp-block">
      <div class="insp-title">当前字形 <span class="mono">${cp != null ? cpHex(cp) : ''}</span></div>
      <div class="insp-glyph">
        <div class="ig-box">${g ? glyphSvg(g) : ''}</div>
        <div><h4>${esc(cp != null ? charOf(cp) : '—')}</h4><small>${g ? `${g.strokes} 笔 / ${g.points_count} 点` : '无数据'}</small><small>${g && g.bbox ? `bbox ${g.bbox[0].toFixed(1)} × ${g.bbox[1].toFixed(1)}` : ''}</small></div>
      </div>
    </div>
    <div class="insp-block">
      <div class="insp-title">数学符号覆盖 <span class="mono">${d.math_have}/${d.math_total}</span></div>
      <div class="coverage-row"><span class="bar ${pct < 100 ? 'warm' : ''}"><i style="width:${pct}%"></i></span><span class="mono">${pct}%</span></div>
      <div class="hint">缺失 ${d.missing_math.length} 个：${d.missing_math.slice(0, 18).map(charOf).join(' ') || '无'}</div>
    </div>
    <div class="insp-block">
      <div class="insp-title">校验门 <span class="mono">${d.verify ? d.verify.gates.filter((x) => x.ok).length + '/' + d.verify.gates.length : '—'}</span></div>
      <div class="gates" id="workGates">${d.verify ? d.verify.gates.map(gateHtml).join('') : ''}</div>
    </div>
    <div class="insp-block">
      <div class="insp-title">编辑元数据</div>
      <div class="field-inline"><span>X</span><input id="quickX" class="mono" type="number" min="0" max="65535" value="${d.x || 0}"><button class="btn small" data-act="wf-quick-x">另存</button></div>
      <div class="hint">${h.kind === 'encrypted' ? '加密头只支持改 X（等长回写）；名字/作者/描述请用「元数据」按钮查看。' : '名字、作者、描述与 X 都可在「元数据」里修改并另存为新文件。'}</div>
      <div class="preview-actions"><button class="btn small" data-act="wf-meta">元数据…</button></div>
    </div>`;
}
function workLibListHtml() {
  const q = S.work.libQuery.trim().toLowerCase();
  const list = S.library.filter((f) => !q || (f.display_name + ' ' + f.file_name).toLowerCase().includes(q));
  if (!list.length) return '<div class="hint" style="padding:8px">没有匹配的字库</div>';
  return list.map((f) => `<button class="font-item ${S.work.path === f.path ? 'active' : ''}" data-act="wf-lib" data-arg="${esc(f.path)}" title="${esc(f.file_name)}">
    <span class="mini-glyph">${esc((f.display_name || f.file_name || '字').slice(0, 1))}</span>
    <span class="font-meta"><span class="font-name">${esc(f.display_name || f.file_name)}</span><span class="font-sub">${fmt(f.entries)} 字 · ${f.math_have}/${f.math_total} 符号</span></span>
    <span class="pill ${f.header_kind === 'plain' ? 'ok' : 'lock'}">${f.header_kind === 'plain' ? '明' : '密'}</span>
  </button>`).join('');
}
function renderWork() {
  const w = S.work; const d = w.data;
  const side = `<aside class="work-side">
    <div class="side-head"><span class="eyebrow">字库库</span><span class="mono faint">${S.library.length}</span></div>
    <div class="side-search"><span class="faint">⌕</span><input placeholder="过滤字库名…" value="${esc(w.libQuery)}" oninput="onLibSearch(this.value)"></div>
    <div class="font-list">${workLibListHtml()}</div>
    <div class="side-section">
      <div class="side-section-title"><span>字符分组</span><span class="mono">${d ? d.codepoints.length : 0}</span></div>
      <div class="chips">
        ${[['all', '全部'], ['hanzi', '汉字'], ['symbol', '符号'], ['preview', '预览'], ['math', '数学'], ['missingmath', '缺符号']].map(([k, label]) => `<button class="chip ${w.filter === k ? 'active' : ''}" data-act="wf-filter" data-arg="${k}">${label}</button>`).join('')}
      </div>
    </div>
    <div class="side-section"><div class="side-section-title"><span>校验门摘要</span></div><div id="workGatesMini">${workGatesMiniHtml()}</div></div>
  </aside>`;
  if (!d) {
    return `<div class="view work">${side}
      <section class="work-center"><div class="empty" style="height:100%"><b>还没有打开字库</b><span>从左侧选一本，或打开一个 .gfont 文件。</span><div class="preview-actions"><button class="btn primary" data-act="wf-open">打开字库…</button><button class="btn" data-act="wf-pick-folder">扫描目录…</button></div></div></section>
      <aside class="work-inspector"><div class="empty"><b>检查器</b><span>打开字库后显示容器头、字形与校验结果。</span></div></aside>
    </div>`;
  }
  const list = workFiltered();
  const totalPages = workPageCount();
  const info = d.info;
  return `<div class="view work">${side}
    <section class="work-center">
      <div class="work-head">
        <div class="work-title"><h2>${esc(d.display_name || info.file_name)}</h2><p title="${esc(info.path)}">${esc(info.file_name)} · ${fmt(info.file_size)} B · ${headerKindLabel(info.header.kind)} · X ${d.x || '—'} · ZIP@${fmt(info.zip_offset)}</p></div>
        <button class="btn small" data-act="wf-open">打开…</button>
        <button class="btn small" data-act="wf-export-preview">导出预览</button>
        <button class="btn small" data-act="wf-export-sample">导出样张</button>
        <button class="btn small primary" data-act="wf-refresh">刷新</button>
      </div>
      <div class="work-tools">
        <div class="work-search"><span class="faint">⌕</span><input id="workSearch" placeholder="码点 / U+221A / 单个字符 / 区间 2200-22FF" value="${esc(w.query)}" oninput="onWorkSearch(this.value)"></div>
        <span class="pill" id="workCountPill">${fmt(list.length)} 个结果</span>
        <span class="pill" id="workFilterPill">${workFilterLabel()}</span>
        <div class="spacer"></div>
        <div class="page-ctl"><button class="btn small" data-act="wf-page" data-arg="prev" ${w.page <= 0 ? 'disabled' : ''}>←</button><span>${w.page + 1} / ${totalPages}</span><button class="btn small" data-act="wf-page" data-arg="next" ${w.page >= totalPages - 1 ? 'disabled' : ''}>→</button></div>
      </div>
      <div class="glyph-scroll" id="glyphScroll">
        <div class="glyph-grid" id="glyphGrid">${workCellsHtml()}</div>
      </div>
      <div class="preview-panel" id="previewPanel">${workPreviewHtml()}</div>
    </section>
    <aside class="work-inspector" id="workInspector">${workInspectorHtml()}</aside>
  </div>`;
}
function updateWorkPreview() {
  const pv = $('#previewPanel'); if (pv) pv.innerHTML = workPreviewHtml();
  const ins = $('#workInspector'); if (ins) ins.innerHTML = workInspectorHtml();
}
function updateWorkGrid() {
  const grid = $('#glyphGrid'); if (!grid) return;
  grid.innerHTML = workCellsHtml();
  const countPill = $('#workCountPill'); if (countPill) countPill.textContent = `${fmt(workFiltered().length)} 个结果`;
  const filterPill = $('#workFilterPill'); if (filterPill) filterPill.textContent = workFilterLabel();
  const totalPages = workPageCount();
  const ctl = $('.page-ctl'); if (ctl) ctl.innerHTML = `<button class="btn small" data-act="wf-page" data-arg="prev" ${S.work.page <= 0 ? 'disabled' : ''}>←</button><span>${S.work.page + 1} / ${totalPages}</span><button class="btn small" data-act="wf-page" data-arg="next" ${S.work.page >= totalPages - 1 ? 'disabled' : ''}>→</button>`;
}
async function loadPage(force = false) {
  const w = S.work; const d = w.data; if (!d || w.pageLoading) return;
  const list = workFiltered(); const start = w.page * w.pageSize;
  const cps = list.slice(start, start + w.pageSize);
  const need = cps.filter((cp) => !w.cache[cp]);
  if (!need.length) { updateWorkGrid(); return; }
  w.pageLoading = true;
  try {
    const res = await call('glyphs', { path: w.path, cps: need });
    res.views.forEach((v) => { w.cache[v.cp] = v; });
    updateWorkGrid();
    updateWorkPreview();
  } catch (e) { toast(e.message, true); }
  w.pageLoading = false;
}
async function loadGlyph(cp) {
  const w = S.work; if (cp == null || w.cache[cp] || !w.path) return;
  try {
    const res = await call('glyphs', { path: w.path, cps: [cp] });
    res.views.forEach((v) => { w.cache[v.cp] = v; });
  } catch (e) {}
}
async function openFontPath(path) {
  if (!path) return;
  setBusy(true, '正在读取字库…');
  try {
    const data = await call('open_font', { path });
    const w = S.work;
    w.path = path; w.data = data; w.filter = 'all'; w.query = ''; w.page = 0; w.cache = {}; w.stroke = -1;
    w.selected = data.preview_cps[0] ?? data.codepoints[0] ?? null;
    S.view = 'work';
    render();
    await loadPage();
    if (w.selected != null && !w.cache[w.selected]) await loadGlyph(w.selected);
    updateWorkPreview();
    status(`已打开 ${data.info.file_name} · ${fmt(data.info.zip_entries)} 条目 · ${headerKindLabel(data.info.header.kind)} · X ${data.x || '—'}`);
  } catch (e) { toast(e.message, true); }
  setBusy(false);
}
function onWorkSearch(v) {
  S.work.query = v; S.work.page = 0;
  clearTimeout(onWorkSearch._t);
  onWorkSearch._t = setTimeout(async () => { updateWorkGrid(); await loadPage(); }, 160);
}
function onLibSearch(v) {
  S.work.libQuery = v;
  const list = $('.font-list'); if (list) list.innerHTML = workLibListHtml();
}

/* ---------- 制字流水线 ---------- */
function wizardCan(n) {
  const w = S.wizard;
  if (n <= 1) return true;
  if (n === 2 || n === 3) return !!(w.allJson && w.base);
  if (n === 4) return !!(w.allJson && w.base);
  return true;
}
function wizardStepDefs() {
  return [
    ['01', '数据源', 'all.json 与基底字库'],
    ['02', '字体参数', '名字、X、作者与描述'],
    ['03', '预览与校验', '抽样字形与校验门'],
    ['04', '导出', '生成新字库并检查'],
  ];
}
function wizStatsHtml() {
  const st = S.wizard.stats; if (!st) return '<div class="hint">选好两个数据源后自动统计字符并集。</div>';
  return `<div class="stat-row">
    <div class="stat"><b>${fmt(st.union_entries)}</b><small>并集总字符</small></div>
    <div class="stat"><b>${fmt(st.hw_chars)}</b><small>hanzi-writer 字符</small></div>
    <div class="stat"><b>${fmt(st.base_entries)}</b><small>基底字库条目</small></div>
    <div class="stat"><b>${fmt(st.base_only)}</b><small>仅基底独有（回退）</small></div>
  </div>`;
}
function wizSamplesHtml() {
  const w = S.wizard; const st = w.stats; if (!st || !w.sample) return '<div class="hint">统计完成后显示抽样字形。</div>';
  return `<div class="sample-row">${st.sample_cps.map((cp) => { const g = w.sample[cp]; return `<div class="sample-cell">${g ? glyphSvg(g, { guides: true }) : ''}<small>${cpHex(cp)}</small></div>`; }).join('')}</div>`;
}
function wizSummaryHtml() {
  const w = S.wizard; const st = w.stats;
  const sourceReady = !!(w.allJson && w.base);
  return `<div class="summary-card">
    <h3>本次将产出</h3>
    <div class="big-num">${st ? fmt(st.union_entries) : '—'}<small>个字符条目（并集）</small></div>
    <dl class="kv">
      <dt>字体名</dt><dd>${esc(w.name || '—')}</dd>
      <dt>X 缩放值</dt><dd class="mono">${esc(w.x)}</dd>
      <dt>作者</dt><dd>${esc(w.author || '—')}</dd>
      <dt>描述</dt><dd>${esc(w.desc || '—')}</dd>
      <dt>容器头</dt><dd>明文 enjoy（v3）</dd>
      <dt>预览记录</dt><dd>从并集中取 30 个难字</dd>
      <dt>输出</dt><dd title="${esc(w.out)}">${w.out ? esc(baseName(w.out)) : '<span class="faint">尚未选择</span>'}</dd>
    </dl>
  </div>
  <div class="summary-card">
    <h3>依赖关系</h3>
    <div class="hint" style="line-height:1.75">基底字库<strong>只补缺字</strong>：hanzi-writer 已有的字符一律用标准笔顺，基底只在 hanzi-writer 没有该码点时提供标点、符号等回退字形。</div>
    <div class="hint" style="line-height:1.75">${sourceReady ? `并集中 ${fmt(st ? st.base_only : 0)} 个字符仅来自基底。` : '先在两处选好数据源与基底字库。'}</div>
  </div>`;
}
function wizStepContent() {
  const w = S.wizard;
  if (w.step === 1) {
    return `<div class="wizard-card">
      <h3>数据源</h3><p>hanzi-writer 的 all.json 提供标准笔顺；基底 gfont 提供缺失字符的回退字形。两个文件都只在本机读取。</p>
      <div class="source-grid">
        <div class="source-card ${w.allJson ? 'picked' : ''}">
          <div class="sc-head"><b>① hanzi-writer all.json</b>${w.allJson ? '<span class="pill ok">已选择</span>' : '<span class="pill">待选择</span>'}</div>
          <div class="sc-path" title="${esc(w.allJson)}">${w.allJson ? esc(w.allJson) : '未选择（JSON 文件，约 9574 个字符）'}</div>
          <div class="preview-actions"><button class="btn small" data-act="wiz-pick" data-arg="all">选择 all.json…</button></div>
        </div>
        <div class="source-card ${w.base ? 'picked' : ''}">
          <div class="sc-head"><b>② 基底 gfont</b>${w.base ? '<span class="pill ok">已选择</span>' : '<span class="pill">待选择</span>'}</div>
          <div class="sc-path" title="${esc(w.base)}">${w.base ? esc(w.base) : '未选择（任意旧版或新版 .gfont）'}</div>
          <div class="preview-actions"><button class="btn small" data-act="wiz-pick" data-arg="base">选择基底字库…</button></div>
        </div>
      </div>
    </div>
    <div class="wizard-card"><h3>字符并集</h3><p>并集 = hanzi-writer 的所有字符 ∪ 基底字库 ZIP 条目。下面的数字来自当前选择的文件。</p><div id="wizStats">${wizStatsHtml()}</div></div>`;
  }
  if (w.step === 2) {
    return `<div class="wizard-card">
      <h3>字体参数</h3><p>这些参数会写进明文容器头；X 是奎享雕刻的缩放参考值，生成后可按实测调整。</p>
      <div class="form-grid">
        <div class="field"><label>字体名 *</label><input class="input" data-wiz="name" value="${esc(w.name)}" oninput="onWizardInput('name',this.value)" placeholder="例如 HANZI"></div>
        <div class="field"><label>X 缩放参考值 *</label><input class="input mono" type="number" min="0" max="65535" data-wiz="x" value="${esc(w.x)}" oninput="onWizardInput('x',this.value)"><span class="hint">hanzi-writer 数据常用 650；与内置字体大小一致。</span></div>
        <div class="field"><label>作者</label><input class="input" data-wiz="author" value="${esc(w.author)}" oninput="onWizardInput('author',this.value)"></div>
        <div class="field"><label>描述</label><input class="input" data-wiz="desc" value="${esc(w.desc)}" oninput="onWizardInput('desc',this.value)"></div>
      </div>
      <div class="range-cards" style="margin-top:16px">
        <div class="range-card active"><b>${$wCount('hw')}</b><small>hanzi-writer 标准笔顺</small></div>
        <div class="range-card"><b>${$wCount('base_only')}</b><small>仅基底独有（回退）</small></div>
        <div class="range-card"><b>${$wCount('union')}</b><small>并集总条目</small></div>
      </div>
      <div class="hint" style="margin-top:10px">目前不支持只导出子范围：生成器总是写入并集，基底独有的标点/符号也会一并进入新字库。</div>
    </div>`;
  }
  if (w.step === 3) {
    return `<div class="wizard-card">
      <h3>预览与校验</h3><p>抽样字形来自基底字库（如果该码点在 hanzi-writer 中则来自标准笔顺）。点击「生成」后会自动运行四道校验门。</p>
      <div id="wizSamples">${wizSamplesHtml()}</div>
      <div class="result-box" style="margin-top:14px">
        <h4>生成后自动校验</h4>
        <div class="hint">① 容器头零残余 ② ZIP 完整性 ③ 头内字符数 = ZIP 条目数 ④ 原有基底条目未改 ⑤ 未产生非法汉字补入（仅补符号时）</div>
      </div>
    </div>`;
  }
  return `<div class="wizard-card">
      <h3>导出</h3><p>选择输出位置，然后生成明文容器头的新字库。原文件不会被修改。</p>
      <div class="source-card ${w.out ? 'picked' : ''}" style="margin-bottom:12px">
        <div class="sc-head"><b>输出文件（.gfont）</b>${w.out ? '<span class="pill ok">已选择</span>' : '<span class="pill">待选择</span>'}</div>
        <div class="sc-path" title="${esc(w.out)}">${w.out ? esc(w.out) : '未选择'}</div>
        <div class="preview-actions"><button class="btn small" data-act="wiz-pick" data-arg="out">选择输出位置…</button></div>
      </div>
      <div class="preview-actions" style="margin:0 0 12px"><button class="btn primary" data-act="wiz-build" ${w.out ? '' : 'disabled'}>生成字库并校验</button></div>
      <div id="wizResult">${wizResultHtml()}</div>
    </div>`;
}
function $wCount(k) {
  const st = S.wizard.stats; if (!st) return '—';
  return fmt(k === 'hw' ? st.hw_chars : k === 'base_only' ? st.base_only : st.union_entries);
}
function wizResultHtml() {
  const w = S.wizard; if (!w.report) return '<div class="hint">尚未生成。完成后这里会显示输出文件和校验结果。</div>';
  const r = w.report; const v = w.verify;
  return `<div class="result-box">
    <h4>已生成：${esc(baseName(r.out))}</h4>
    <dl class="kv">
      <dt>输出条目</dt><dd>${fmt(r.entries)}</dd>
      <dt>字体名 / X</dt><dd>${esc(r.name)} / ${r.x}</dd>
      <dt>文件大小</dt><dd>${fmtBytes(r.bytes)}</dd>
      <dt>预览记录</dt><dd>${r.preview_records} 条</dd>
    </dl>
    <div class="gates">${v ? v.gates.map(gateHtml).join('') : ''}</div>
    <div class="preview-actions"><button class="btn small primary" data-act="wiz-open-work">在工作台打开</button><button class="btn small" data-act="nav" data-arg="verify">去校验页</button></div>
  </div>`;
}
function gateHtml(g) {
  return `<div class="gate ${g.ok ? 'ok' : 'bad'}"><span class="gate-ico">${g.ok ? '✓' : '×'}</span><div class="gate-body"><div class="gate-label">${esc(g.label)}</div><div class="gate-detail">${esc(g.detail)}</div></div></div>`;
}
function renderBuild() {
  const w = S.wizard; const defs = wizardStepDefs();
  const rail = `<aside class="wizard-rail"><div class="eyebrow">制字流水线</div>
    ${defs.map(([n, t, d], i) => { const sn = i + 1; const cls = sn === w.step ? 'active' : (sn < w.step ? 'done' : ''); return `<button class="wstep ${cls}" data-act="wiz-go" data-arg="${sn}"><span class="wstep-num">${n}</span><span><b>${t}</b><small>${d}</small></span></button>`; }).join('')}
    <div class="rail-tip"><b>数据流向</b>all.json ∩ 基底字库 → 并集 → 明文头 + ZIP → 校验门。</div>
  </aside>`;
  const idx = w.step - 1;
  const main = `<section class="wizard-main">
    <div class="wizard-head"><div><h2>${w.step === 1 ? '选数据源' : w.step === 2 ? '定下字体参数' : w.step === 3 ? '预览并准备校验' : '导出与检查'}</h2><p>${w.step === 1 ? '先给生成器两份输入：笔顺数据与基底字库。' : w.step === 2 ? '名字、X、作者与描述都会写进明文容器头。' : w.step === 3 ? '确认字符并集和抽样字形，再走到导出。' : '生成后立即跑校验门，不需要另外启动脚本。'}</p></div><div class="ring" style="--p:${(w.step / 4) * 100}"><span>${w.step}/4</span></div></div>
    <div id="wizardContent">${wizStepContent()}</div>
  </section>`;
  const summary = `<aside class="wizard-summary" id="wizardSummary">${wizSummaryHtml()}<div class="summary-actions"><button class="btn" data-act="wiz-prev" ${w.step <= 1 ? 'disabled' : ''}>上一步</button>${w.step < 4 ? `<button class="btn primary" data-act="wiz-next" ${wizardCan(w.step + 1) ? '' : 'disabled'}>下一步</button>` : `<button class="btn primary" data-act="wiz-build" ${w.out ? '' : 'disabled'}>生成并校验</button>`}</div></aside>`;
  return `<div class="view build">${rail}${main}${summary}</div>`;
}
function onWizardInput(key, value) {
  const w = S.wizard;
  if (key === 'x') w.x = value; else w[key] = value;
  const sum = $('#wizardSummary'); if (sum) sum.innerHTML = wizSummaryHtml() + '<div class="summary-actions"><button class="btn" data-act="wiz-prev" ' + (w.step <= 1 ? 'disabled' : '') + '>上一步</button>' + (w.step < 4 ? '<button class="btn primary" data-act="wiz-next" ' + (wizardCan(w.step + 1) ? '' : 'disabled') + '>下一步</button>' : '<button class="btn primary" data-act="wiz-build" ' + (w.out ? '' : 'disabled') + '>生成并校验</button>') + '</div>';
}
async function loadWizardStats() {
  const w = S.wizard; if (!w.allJson || !w.base) return;
  const key = w.allJson + '|' + w.base; if (w.statsKey === key && w.stats) return;
  try {
    const st = await call('build_stats', { all_json: w.allJson, base_gfont: w.base });
    w.stats = st; w.statsKey = key;
    let sample = {};
    if (st.sample_cps.length) {
      const res = await call('glyphs', { path: w.base, cps: st.sample_cps });
      res.views.forEach((v) => { sample[v.cp] = v; });
    }
    w.sample = sample;
    if (S.view === 'build') render();
  } catch (e) { w.stats = null; toast(e.message, true); if (S.view === 'build') render(); }
}
async function wizardBuild() {
  const w = S.wizard;
  if (!w.out) { toast('请先选择输出文件', true); return; }
  setBusy(true, '正在生成新字库并校验…');
  try {
    const res = await call('build', { all_json: w.allJson, base_gfont: w.base, out: w.out, name: w.name, x: Number(w.x), author: w.author, desc: w.desc });
    w.report = res.report; w.verify = res.verify;
    addHistory(`生成 ${baseName(w.out)} · ${fmt(res.report.entries)} 条目`, true);
    await reloadLibrary(false);
    render();
    status(`已生成 ${baseName(w.out)} · ${fmt(res.report.bytes)} B · 校验 ${res.verify.gates.filter((g) => g.ok).length}/${res.verify.gates.length}`);
  } catch (e) { toast(e.message, true); addHistory(`生成失败 · ${e.message}`, false); }
  setBusy(false);
}

/* ---------- 对位台 ---------- */
function compareFilteredMissing() {
  const p = S.compare.plan; if (!p) return [];
  return S.compare.diffFilter === 'math' ? p.missing_standard.filter(isMathCp) : p.missing_standard;
}
function comparePreviewHtml() {
  const c = S.compare;
  const cp = c.previewCp;
  const p = c.plan;
  let left = `<div class="empty"><b>选择待补符号</b><span>从下方差异表里点一行，查看目标库与捐助库的对照。</span></div>`;
  let right = left;
  if (p && cp != null) {
    left = `<div class="pv-title">目标库 · ${esc(shortFontName(p.target))}</div><div class="pv-svg" style="width:100%;flex:1;min-height:0;max-width:210px">${c.viewTarget ? glyphSvg(c.viewTarget, { guides: true }) : `<div class="empty" style="height:100%"><b>${esc(charOf(cp))}</b><span>目标缺失 ${cpHex(cp)}</span></div>`}</div><div class="pv-cap">${cpHex(cp)}</div>`;
    right = `<div class="pv-title">捐助库 · ${esc(shortFontName(p.donor))} → 变换后</div><div class="pv-svg ghost" style="width:100%;flex:1;min-height:0;max-width:210px">${c.viewDonor ? transformedGlyphSvg(c.viewDonor, p.fit.s, p.fit.ox, p.fit.oy, { guides: true }) : `<div class="empty" style="height:100%"><b>${esc(charOf(cp))}</b><span>捐助库没有该字形</span></div>`}</div><div class="pv-cap">s ${p.fit.s.toFixed(4)} · ox ${p.fit.ox.toFixed(1)} · oy ${p.fit.oy.toFixed(1)}</div>`;
  }
  return `<div class="pv-box" id="pvTarget">${left}</div><div class="pv-box" id="pvDonor">${right}</div>`;
}
function compareRowsHtml() {
  const c = S.compare; const p = c.plan;
  if (!p) return '<tr><td colspan="5"><div class="empty"><b>先选择目标库与捐助库</b><span>点击顶部两个路径按钮，然后按「预检」。</span></div></td></tr>';
  const rows = compareFilteredMissing();
  if (!rows.length) return `<tr><td colspan="5"><div class="empty"><b>${c.diffFilter === 'math' ? '数学符号没有缺口' : '没有待补符号'}</b><span>当前库已经包含捐助库能提供的全部标准符号。</span></div></td></tr>`;
  return rows.slice(0, 400).map((cp) => `<tr class="row-btn ${c.previewCp === cp ? 'active' : ''}" data-act="compare-row" data-arg="${cp}">
    <td class="glyph">${esc(charOf(cp))}</td><td class="cp">${cpHex(cp)}</td><td>${isMathCp(cp) ? '<span class="pill">数学符号</span>' : '<span class="pill">符号</span>'}</td><td><span class="pill warn">目标缺失</span></td><td class="cp">${shortFontName(p.donor)}</td>
  </tr>`).join('');
}
function compareFitHtml() {
  const p = S.compare.plan; if (!p) return '<div class="hint">填好两库后点「预检」，会显示共有汉字拟合出的 s / ox / oy。</div>';
  const f = p.fit;
  return `<div class="calib-line"><span class="calib-pill">s <b>${f.s.toFixed(4)}</b></span><span class="calib-pill">ox <b>${f.ox.toFixed(1)}</b></span><span class="calib-pill">oy <b>${f.oy.toFixed(1)}</b></span><span class="calib-pill">共有汉字 <b>${fmt(f.n)}</b></span></div>
    <div class="hint">中位尺寸比 ${f.ratio_med.toFixed(3)}（5%–95%：${f.ratio_lo.toFixed(2)} – ${f.ratio_hi.toFixed(2)}）。所有新增符号按同一个 s/ox/oy 变换；目标库原有条目逐字节保留。</div>`;
}
function comparePreflightHtml() {
  const p = S.compare.plan; if (!p) return '<h4>预检门</h4><div class="hint">预检结果会在这里汇总。</div>';
  const canFill = p.addable.length;
  return `<h4>预检门</h4>
    <dl class="kv">
      <dt>标准符号集</dt><dd>${fmt(p.donor_standard_symbols)} 项（捐助库非汉字 ∩ 白名单区段）</dd>
      <dt>目标缺失</dt><dd>${fmt(p.missing_standard.length)} 项，其中可补 ${fmt(canFill)}，跳过 ${fmt(p.skipped)}</dd>
      <dt>条目数</dt><dd>${fmt(p.target_entries)} → ${fmt(p.entries_after)}</dd>
      <dt>数学符号</dt><dd><b>${p.math_have_before}/${p.math_total}</b> → <b class="ok">${p.math_have_after}/${p.math_total}</b></dd>
      <dt>仍缺数学</dt><dd>${p.still_missing_math.length ? esc(p.still_missing_math.map(charOf).join(' ')) : '无'}</dd>
      <dt>容器头</dt><dd>${S.compare.keepHeader ? '保留目标原头（只换 ZIP）' : `重建明文头 · X ${S.compare.x || p.default_x}`}</dd>
    </dl>
    <div class="hint">预览阶段只显示预检结果，生成后才运行完整的头部/ZIP/原字节校验。</div>`;
}
function renderCompare() {
  const c = S.compare; const p = c.plan;
  const top = `<div class="compare-top">
    <button class="path-btn ${c.target ? 'picked' : ''}" data-act="compare-pick" data-arg="target" title="${esc(c.target)}"><span class="tag">目标</span><span>${esc(c.target ? baseName(c.target) : '选择目标字库…')}</span></button>
    <span class="faint">→</span>
    <button class="path-btn ${c.donor ? 'picked' : ''}" data-act="compare-pick" data-arg="donor" title="${esc(c.donor)}"><span class="tag">捐助</span><span>${esc(c.donor ? baseName(c.donor) : '选择捐助字库…')}</span></button>
    <button class="btn" data-act="compare-plan" ${c.target && c.donor ? '' : 'disabled'}>预检 / 重新标定</button>
    <div class="spacer"></div>
    <button class="btn primary" data-act="compare-fill" ${p && c.out ? '' : 'disabled'}>生成补符号字库并校验</button>
  </div>`;
  const left = `<section class="compare-panel">
    <h4>捐助库</h4>
    <h3>${p ? esc(p.donor_display_name) : '未选择'}</h3>
    <div class="hint" style="margin-bottom:10px">${p ? `${fmt(p.donor_entries)} 条目，其中 ${fmt(p.donor_standard_symbols)} 项进入标准符号集。` : '选择已完成符号补全的字库作为标准来源。'}</div>
    <h4 style="margin-top:14px">补全选项</h4>
    <div class="compare-options">
      <div class="field full"><label>输出文件</label><div class="field-inline"><input class="wide" id="cmpOut" title="${esc(c.out)}" value="${esc(c.out)}" oninput="S.compare.out=this.value"><button class="btn small" data-act="compare-out">选择…</button></div></div>
      <div class="field"><label>字体名</label><input class="input" value="${esc(c.name)}" oninput="S.compare.name=this.value"></div>
      <div class="field"><label>X</label><input class="input mono" type="number" value="${esc(c.x)}" oninput="S.compare.x=this.value"></div>
      <div class="field"><label>作者</label><input class="input" value="${esc(c.author)}" oninput="S.compare.author=this.value"></div>
      <div class="field"><label>比例覆盖 s</label><input class="input mono" placeholder="留空=自动" value="${esc(c.scaleInput)}" oninput="S.compare.scaleInput=this.value"></div>
      <div class="field full"><label>描述</label><input class="input" value="${esc(c.desc)}" oninput="S.compare.desc=this.value"></div>
      <label class="checkbox full"><input type="checkbox" ${c.keepHeader ? 'checked' : ''} onchange="S.compare.keepHeader=this.checked;render()"> 保留目标原容器头（只替换 ZIP，X/名字不变）</label>
    </div>
    <div class="hint" style="margin-top:10px">目标自带的符号一律保留，只追加缺失项；汉字区段永不补入。比例覆盖留空时按共有汉字中位数自动拟合。</div>
  </section>`;
  const center = `<div class="compare-center">
    <div class="preview-pair" id="comparePreview">${comparePreviewHtml()}</div>
    <div class="calib-card"><div id="compareFit">${compareFitHtml()}</div></div>
  </div>`;
  const right = `<section class="compare-panel right">
    <h4>目标库 / 标定</h4>
    <h3>${p ? esc(p.target_display_name) : '未选择'}</h3>
    <div class="hint" style="margin-bottom:10px">${p ? `${fmt(p.target_entries)} 条目，当前数学符号 ${p.math_have_before}/${p.math_total}。` : '选择需要补符号的字库。'}</div>
    <div class="metrics" id="compareTargetInfo">${p ? `<dl class="kv"><dt>目标 X</dt><dd class="mono">${p.target_x}</dd><dt>捐助条目</dt><dd class="mono">${fmt(p.donor_entries)}</dd><dt>可补入</dt><dd class="mono">${fmt(p.addable.length)}</dd><dt>数学覆盖</dt><dd class="mono">${p.math_have_before} → ${p.math_have_after} / ${p.math_total}</dd></dl>` : ''}</div>
  </section>`;
  return `<div class="view compare">${top}
    <div class="compare-main">${left}${center}${right}</div>
    <div class="compare-bottom">
      <div class="diff-panel">
        <div class="diff-head"><span class="eyebrow">差异清单</span><div class="chips"><button class="chip ${c.diffFilter === 'math' ? 'active' : ''}" data-act="compare-filter" data-arg="math">仅数学符号</button><button class="chip ${c.diffFilter === 'all' ? 'active' : ''}" data-act="compare-filter" data-arg="all">全部待补</button></div><span class="spacer"></span><span class="hint">${p ? `${compareFilteredMissing().length} 项` : ''}</span></div>
        <div class="diff-table-wrap"><table class="grid"><thead><tr><th>字符</th><th>码点</th><th>类别</th><th>目标状态</th><th>来源</th></tr></thead><tbody id="compareRows">${compareRowsHtml()}</tbody></table></div>
      </div>
      <div class="preflight" id="comparePreflight">${comparePreflightHtml()}</div>
    </div>
  </div>`;
}
async function loadComparePreview(cp) {
  const c = S.compare; const p = c.plan; if (!p) return;
  c.previewCp = cp; c.viewTarget = null; c.viewDonor = null;
  const preview = $('#comparePreview'); if (preview) preview.innerHTML = comparePreviewHtml();
  try {
    const resD = await call('glyphs', { path: c.donor, cps: [cp] });
    c.viewDonor = resD.views[0] || null;
    if (p.missing_standard.includes(cp) === false) {
      const resT = await call('glyphs', { path: c.target, cps: [cp] });
      c.viewTarget = resT.views[0] || null;
    }
  } catch (e) { toast(e.message, true); }
  if (S.view === 'compare') { const pv = $('#comparePreview'); if (pv) pv.innerHTML = comparePreviewHtml(); }
}
async function loadComparePlan() {
  const c = S.compare; if (!c.target || !c.donor) return;
  setBusy(true, '正在拟合共有汉字并列出差异…');
  c.loading = true;
  try {
    const scale = c.scaleInput.trim() === '' ? null : Number(c.scaleInput);
    const plan = await call('fill_plan', { target: c.target, donor: c.donor, scale: Number.isFinite(scale) ? scale : null });
    c.plan = plan; c.result = null;
    if (!c.name) c.name = plan.default_name;
    if (!c.x) c.x = plan.default_x;
    if (!c.author) c.author = plan.default_author;
    if (!c.desc) c.desc = plan.default_desc;
    if (!c.out) c.out = dirName(c.target) + '\\' + (plan.default_name || 'fill') + '.gfont';
    const rows = compareFilteredMissing();
    const first = rows[0] ?? plan.missing_standard[0] ?? plan.addable[0] ?? null;
    render();
    if (first != null) await loadComparePreview(first);
    else { const pv = $('#comparePreview'); if (pv) pv.innerHTML = comparePreviewHtml(); }
    status(`预检完成：新增 ${fmt(plan.addable.length)} 项，数学符号 ${plan.math_have_before}/${plan.math_total} → ${plan.math_have_after}/${plan.math_total}`);
  } catch (e) { c.plan = null; toast(e.message, true); render(); }
  c.loading = false;
  setBusy(false);
}
async function compareFill() {
  const c = S.compare; const p = c.plan;
  if (!p || !c.out) { toast('请先预检并选择输出文件', true); return; }
  setBusy(true, '正在补全符号并校验…');
  try {
    const scale = c.scaleInput.trim() === '' ? null : Number(c.scaleInput);
    const res = await call('fill', {
      target: c.target, donor: c.donor, out: c.out, name: c.name, x: Number(c.x), author: c.author, desc: c.desc,
      scale: Number.isFinite(scale) ? scale : null, keep_header: c.keepHeader,
    });
    c.result = res;
    addHistory(`补符号 ${baseName(c.out)} · +${fmt(res.report.added)} 项`, true);
    await reloadLibrary(false);
    setBusy(false);
    showFillResult(res);
    render();
    status(`已生成 ${baseName(c.out)} · 数学符号 ${res.verify.math_have}/${res.verify.math_total} · 校验 ${res.verify.gates.filter((g) => g.ok).length}/${res.verify.gates.length}`);
  } catch (e) { setBusy(false); toast(e.message, true); addHistory(`补符号失败 · ${e.message}`, false); }
}
function showFillResult(res) {
  const r = res.report; const v = res.verify;
  S.modal = `<div class="modal"><h3>已生成：${esc(baseName(r.out))}</h3>
    <p class="hint" style="margin:4px 0 12px">${esc(r.target)} ← ${esc(r.donor)}</p>
    <dl class="kv" style="margin-bottom:12px">
      <dt>条目</dt><dd>${fmt(r.entries_before)} → ${fmt(r.entries_after)}（新增 ${fmt(r.added)}，跳过 ${fmt(r.skipped)}）</dd>
      <dt>字体名 / X</dt><dd>${esc(r.name)} / ${r.x}</dd>
      <dt>标定</dt><dd class="mono">s ${r.fit.s.toFixed(4)} · ox ${r.fit.ox.toFixed(1)} · oy ${r.fit.oy.toFixed(1)}（共有汉字 ${fmt(r.fit.n)}）</dd>
      <dt>数学符号</dt><dd>${v.math_have}/${v.math_total}</dd>
      <dt>文件大小</dt><dd>${fmtBytes(r.size)}</dd>
    </dl>
    <div class="gates">${v.gates.map(gateHtml).join('')}</div>
    <div class="modal-actions"><button class="btn" data-act="modal-close">关闭</button><button class="btn primary" data-act="modal-open-work" data-arg="${esc(r.out)}">在工作台打开</button></div>
  </div>`;
  $('#modalRoot').innerHTML = S.modal;
}

/* ---------- 校验 ---------- */
function renderVerify() {
  const v = S.verify; const r = v.report;
  const bar = `<div class="verify-bar">
    <button class="path-btn ${v.product ? 'picked' : ''}" data-act="verify-pick" data-arg="product" title="${esc(v.product)}"><span class="tag">产物</span><span>${esc(v.product ? baseName(v.product) : '选择待校验字库…')}</span></button>
    <button class="path-btn ${v.target ? 'picked' : ''}" data-act="verify-pick" data-arg="target" title="${esc(v.target)}"><span class="tag">基准</span><span>${esc(v.target ? baseName(v.target) : '可选：对照原库…')}</span></button>
    <button class="btn primary" data-act="verify-run" ${v.product ? '' : 'disabled'}>运行校验</button>
    ${v.target ? '<button class="btn small ghost" data-act="verify-clear-target">清除基准</button>' : ''}
    <div class="spacer"></div>
    <button class="btn" data-act="verify-export" ${r ? '' : 'disabled'}>导出 JSON 报告</button>
  </div>`;
  let body;
  if (!r) {
    body = `<div class="verify-card"><div class="empty"><b>${v.loading ? '正在校验…' : '还没有校验结果'}</b><span>${v.loading ? '读取容器头与 ZIP 条目…' : '选择产物字库，可选再选一个基准字库来比对原有条目。'}</span></div></div>`;
  } else {
    const allOk = r.gates.every((g) => g.ok);
    const missing = r.missing_math.map((cp) => `<span class="symbol-chip" title="${cpHex(cp)}">${esc(charOf(cp))}<small>${cp.toString(16).toUpperCase()}</small></span>`).join('');
    body = `<div class="verify-grid">
      <div class="verify-card">
        <h3>${esc(r.display_name || r.product)} <span class="pill ${allOk ? 'ok' : 'danger'}" style="vertical-align:middle">${allOk ? '全部通过' : '有未通过项'}</span></h3>
        <p>${esc(r.product)} · version ${r.version} · ${headerKindLabel(r.header_kind)} · X ${r.x}${r.target ? ` · 基准 ${esc(r.target)}` : ''}</p>
        <div class="metric-grid">
          <div class="stat"><b>${fmt(r.zip_entries)}</b><small>ZIP 条目</small></div>
          <div class="stat"><b>${fmt(r.count_header)}</b><small>头内字符数</small></div>
          <div class="stat"><b>${fmt(r.preview_count)}</b><small>预览记录</small></div>
          <div class="stat"><b>${r.header_residue}</b><small>头残余 B</small></div>
        </div>
        <div class="gates">${r.gates.map(gateHtml).join('')}</div>
      </div>
      <div class="verify-card">
        <h3>覆盖与尺寸</h3>
        <p>数学符号 ${r.math_have}/${r.math_total}${r.originals_kept != null ? ` · 原有条目${r.originals_kept ? '逐字节未改' : '被改动'} · 新增 ${fmt(r.added)}` : ''}</p>
        <div class="metric-grid">
          <div class="stat"><b>${r.math_have}/${r.math_total}</b><small>数学符号覆盖</small></div>
          <div class="stat"><b>${r.sym_over_hanzi != null ? r.sym_over_hanzi.toFixed(3) : '—'}</b><small>符号/汉字高度比</small></div>
          <div class="stat"><b>${r.own_sym_over_hanzi != null ? r.own_sym_over_hanzi.toFixed(3) : '—'}</b><small>原库符号基准</small></div>
          <div class="stat"><b>${r.cjk_added}</b><small>新增汉字（应为 0）</small></div>
        </div>
        <div class="eyebrow" style="margin-top:12px">缺失的数学符号</div>
        <div class="symbol-grid">${missing || '<span class="hint">无缺失，96/96 全部覆盖。</span>'}</div>
        ${r.zip_error ? `<div class="hint danger" style="margin-top:10px">ZIP 错误：${esc(r.zip_error)}</div>` : ''}
      </div>
    </div>`;
  }
  return `<div class="view verify"><div class="verify-layout">${bar}${body}</div></div>`;
}

/* ---------- 覆盖矩阵 ---------- */
function renderCoverage() {
  const c = S.coverage; const m = c.matrix;
  const target = c.target;
  const targetIdx = m ? m.fonts.indexOf(target) : -1;
  let summary = '';
  let table = '<div class="empty"><b>正在扫描字库目录…</b><span>读取每个 .gfont 的 ZIP 码点表。</span></div>';
  if (m) {
    const counts = m.rows.map((r) => r.have.filter(Boolean).length);
    const tRow = targetIdx >= 0 ? m.rows[targetIdx] : null;
    const tHave = tRow ? tRow.have.filter(Boolean).length : 0;
    const stillMissing = tRow ? m.missing.length : 0;
    summary = `<div class="coverage-summary">
      <div class="stat"><b>${fmt(m.fonts.length)}</b><small>扫描字库</small></div>
      <div class="stat"><b>${tRow ? `${tHave}/${m.rows[0].have.length}` : '—'}</b><small>目标库数学覆盖</small></div>
      <div class="stat"><b>${fmt(stillMissing)}</b><small>目标库仍缺</small></div>
      <div class="stat"><b>${fmt(m.missing.filter((x) => x.donors.length).length)}</b><small>可由捐助库补齐</small></div>
    </div>`;
    const head = `<tr><th>符号</th><th>码点</th>${m.fonts.map((f, i) => `<th title="${esc(f)}" class="${i === targetIdx ? 'target' : ''}">${esc(shortFontName(f))}</th>`).join('')}</tr>`;
    const rows = (S.hello?.math_cps || []).map((cp, ri) => `<tr>
      <td class="sym">${esc(charOf(cp))}</td><td class="cp">${cpHex(cp)}</td>
      ${m.rows.map((r, fi) => { const have = r.have[ri]; const isT = fi === targetIdx; return `<td class="${have ? 'have' : 'miss'} ${isT ? 'target' : ''}">${have ? '✓' : '·'}</td>`; }).join('')}
    </tr>`).join('');
    table = `<div class="coverage-table-wrap"><table class="matrix"><thead>${head}</thead><tbody>${rows}</tbody></table></div>`;
  }
  return `<div class="view coverage"><div class="coverage-layout">
    <div class="coverage-bar">
      <span class="eyebrow">数学符号覆盖矩阵</span>
      <span class="mono faint">${esc(S.libraryDir)}</span>
      <div class="spacer" style="flex:1"></div>
      <span class="hint">目标库</span>
      <select class="select" style="width:260px;height:32px" id="covTarget" onchange="onCoverageTarget(this.value)">${m ? m.fonts.map((f) => `<option value="${esc(f)}" ${f === target ? 'selected' : ''}>${esc(shortFontName(f))}</option>`).join('') : '<option>扫描中…</option>'}</select>
      <button class="btn small" data-act="coverage-refresh">重新扫描</button>
    </div>
    ${summary}
    ${table}
  </div></div>`;
}
async function loadCoverage(target) {
  const c = S.coverage; c.loading = true;
  try {
    const dir = S.libraryDir;
    let t = target || c.target;
    const m = await call('coverage', { dir, target: t || null });
    c.matrix = m;
    if (!t && m.fonts.length) {
      t = m.fonts.includes('陈继世6加符号_kvenjoy_1.gfont') ? '陈继世6加符号_kvenjoy_1.gfont' : m.fonts[0];
      c.target = t;
      if (t) c.matrix = await call('coverage', { dir, target: t });
    } else c.target = t;
    if (S.view === 'coverage') render();
  } catch (e) { toast(e.message, true); }
  c.loading = false;
}
async function onCoverageTarget(value) { S.coverage.target = value; await loadCoverage(value); }

/* ---------- 模态框 ---------- */
function closeModal() { S.modal = null; const m = $('#modalRoot'); if (m) m.innerHTML = ''; }
function openMetaModal() {
  const w = S.work; const d = w.data; if (!d) return;
  const plain = d.info.header.kind === 'plain';
  S.modal = `<div class="modal"><h3>编辑元数据</h3><p class="hint" style="margin:4px 0 0">${plain ? '修改名字、作者、描述与 X，另存为新文件；原字库不变。' : '加密容器头只支持修改 X（等长回写）；名称等字段不可改。'}</p>
    <div class="form-grid">
      <div class="field full"><label>字体名</label><input class="input" id="mName" value="${esc(d.display_name)}" ${plain ? '' : 'disabled'}></div>
      <div class="field"><label>作者</label><input class="input" id="mAuthor" value="${esc(d.author)}" ${plain ? '' : 'disabled'}></div>
      <div class="field"><label>X 缩放参考值</label><input class="input mono" id="mX" type="number" value="${d.x || 0}"></div>
      <div class="field full"><label>描述</label><input class="input" id="mDesc" value="${esc(d.desc)}" ${plain ? '' : 'disabled'}></div>
    </div>
    <div class="modal-actions"><button class="btn" data-act="modal-close">取消</button><button class="btn primary" data-act="modal-save-meta">另存为…</button></div>
  </div>`;
  $('#modalRoot').innerHTML = S.modal;
}
function openSampleModal() {
  const w = S.work; const d = w.data; if (!d) return;
  S.modal = `<div class="modal"><h3>导出样张 SVG</h3><p class="hint" style="margin:4px 0 0">按字格步进排版，用当前字库的真实笔画。缺字会画红框。</p>
    <div class="form-grid">
      <div class="field full"><label>文本（每行一句）</label><textarea class="textarea" id="sLines" rows="5">测得 √2 ≈ 1.414  ∠A = 30°  ∓0.5
x² + H₂O  x₁ + x₂ = 3  ½ + ¼
∀ε ∃δ  A ∈ B  A ⊆ C  x ∉ A</textarea></div>
      <div class="field"><label>字格步进</label><input class="input mono" id="sAdv" value="500"></div>
      <div class="field"><label>缩放比例</label><input class="input mono" id="sScale" value="0.16"></div>
    </div>
    <div class="modal-actions"><button class="btn" data-act="modal-close">取消</button><button class="btn primary" data-act="modal-save-sample">选择位置并导出…</button></div>
  </div>`;
  $('#modalRoot').innerHTML = S.modal;
}
async function modalSaveMeta() {
  const w = S.work; const d = w.data; if (!d) return;
  const plain = d.info.header.kind === 'plain';
  const picked = await call('pick_save', { title: '另存为新字库', filter: 'gfont 字库', extensions: ['gfont'], name: (plain ? (baseName(w.path).replace(/\.gfont$/i, '') + '-edited.gfont') : (baseName(w.path).replace(/\.gfont$/i, '') + '-x.gfont')), initial: dirName(w.path) });
  if (!picked.path) return;
  setBusy(true, '正在另存…');
  try {
    const res = await call('save_meta', { path: w.path, out: picked.path, name: $('#mName').value, author: $('#mAuthor').value, desc: $('#mDesc').value, x: Number($('#mX').value) });
    closeModal(); setBusy(false); toast(`已另存 ${baseName(res.out)}`);
    await reloadLibrary(false);
    status(`已另存 ${baseName(res.out)} · ${fmtBytes(res.bytes)}`);
  } catch (e) { setBusy(false); toast(e.message, true); }
}
async function modalSaveSample() {
  const w = S.work;
  const picked = await call('pick_save', { title: '导出样张 SVG', filter: 'SVG 图片', extensions: ['svg'], name: (baseName(w.path).replace(/\.gfont$/i, '') + '-sample.svg'), initial: dirName(w.path) });
  if (!picked.path) { return; }
  setBusy(true, '正在渲染样张…');
  try {
    const lines = $('#sLines').value.split(/\r?\n/).filter((s) => s.length > 0);
    const res = await call('export_sample', { font: w.path, path: picked.path, lines, advance: Number($('#sAdv').value), scale: Number($('#sScale').value) });
    closeModal(); setBusy(false); toast(`已导出样张 ${baseName(res.path)}`); addHistory(`导出样张 ${baseName(res.path)}`, true);
  } catch (e) { setBusy(false); toast(e.message, true); }
}
async function quickExportPreview() {
  const w = S.work; const d = w.data; if (!d) return;
  const list = workFiltered(); const start = w.page * w.pageSize;
  const cps = list.slice(start, start + 48);
  const picked = await call('pick_save', { title: '导出字形预览 SVG', filter: 'SVG 图片', extensions: ['svg'], name: (baseName(w.path).replace(/\.gfont$/i, '') + '-preview.svg'), initial: dirName(w.path) });
  if (!picked.path) return;
  setBusy(true, '正在导出预览…');
  try {
    const res = await call('export_preview', { font: w.path, path: picked.path, cps, cols: 8 });
    setBusy(false); toast(`已导出 ${fmt(res.count)} 个字形预览`); addHistory(`导出字形预览 ${baseName(res.path)}`, true);
  } catch (e) { setBusy(false); toast(e.message, true); }
}

/* ---------- 通用加载 ---------- */
async function reloadLibrary(rerender = true) {
  try {
    const res = await call('scan_dir', { dir: S.libraryDir });
    S.library = res.library;
    if (rerender) render();
  } catch (e) { toast(e.message, true); }
}
async function changeLibrary() {
  const initial = S.libraryDir || '';
  const picked = await call('pick_dir', { title: '选择字库目录（gcodeFonts）', initial });
  if (!picked.path) return;
  setBusy(true, '正在扫描字库…');
  try {
    const res = await call('scan_dir', { dir: picked.path });
    S.libraryDir = res.library_dir; S.library = res.library;
    S.coverage.matrix = null; S.coverage.target = '';
    setBusy(false); render(); toast(`扫描到 ${S.library.length} 个字库`);
    status(`字库目录：${S.libraryDir} · ${S.library.length} 个 .gfont`);
  } catch (e) { setBusy(false); toast(e.message, true); }
}
async function pickGfont(title) {
  const picked = await call('pick_file', { title, filter: 'gfont 字库', extensions: ['gfont'], initial: S.libraryDir });
  return picked.path || null;
}
async function toggleTheme() {
  S.theme = S.theme === 'paper' ? 'celadon' : 'paper';
  try { await call('save_theme', { theme: S.theme }); } catch (e) {}
  render();
}

/* ---------- 事件委托 ---------- */
document.addEventListener('click', async (e) => {
  const el = e.target.closest('[data-act]'); if (!el) return;
  const act = el.dataset.act; const arg = el.dataset.arg || '';
  if (el.tagName === 'INPUT' || el.tagName === 'SELECT' || el.tagName === 'TEXTAREA') return;
  try {
    switch (act) {
      case 'nav': navigate(arg); break;
      case 'toggle-theme': await toggleTheme(); break;
      case 'change-library': await changeLibrary(); break;
      case 'refresh-library': await reloadLibrary(true); toast('已刷新字库列表'); break;
      case 'home-open': if (arg) await openFontPath(arg); break;
      case 'home-pick': { const p = await pickGfont('打开 gfont 字库'); if (p) await openFontPath(p); break; }
      case 'wf-open': { const p = await pickGfont('打开 gfont 字库'); if (p) await openFontPath(p); break; }
      case 'wf-pick-folder': await changeLibrary(); break;
      case 'wf-lib': if (arg) await openFontPath(arg); break;
      case 'wf-refresh': { if (S.work.path) await openFontPath(S.work.path); break; }
      case 'wf-filter': { S.work.filter = arg; S.work.page = 0; updateWorkGrid(); await loadPage(); const chips = $$('.work-side .chip'); chips.forEach((c) => c.classList.toggle('active', c.dataset.arg === arg)); break; }
      case 'wf-page': { const n = workPageCount(); if (arg === 'prev') S.work.page = Math.max(0, S.work.page - 1); else S.work.page = Math.min(n - 1, S.work.page + 1); S.work.selected = null; S.work.stroke = -1; updateWorkGrid(); const list = workFiltered(); const first = list[S.work.page * S.work.pageSize]; if (first != null) { S.work.selected = first; await loadPage(); await loadGlyph(first); updateWorkPreview(); } break; }
      case 'wf-select': { const cp = Number(arg); S.work.selected = cp; S.work.stroke = -1; $$('.glyph-cell').forEach((c) => c.classList.toggle('selected', Number(c.dataset.arg) === cp)); await loadGlyph(cp); updateWorkPreview(); break; }
      case 'wf-stroke': { const i = Number(arg); S.work.stroke = i; updateWorkPreview(); break; }
      case 'wf-prev': case 'wf-next': {
        const list = workFiltered(); if (!list.length || S.work.selected == null) break;
        const idx = list.indexOf(S.work.selected); const ni = act === 'wf-next' ? Math.min(list.length - 1, idx + 1) : Math.max(0, idx - 1);
        if (idx < 0) break; const cp = list[ni];
        S.work.page = Math.floor(ni / S.work.pageSize); S.work.selected = cp; S.work.stroke = -1;
        updateWorkGrid(); await loadPage(); await loadGlyph(cp); updateWorkPreview();
        break;
      }
      case 'wf-export-preview': await quickExportPreview(); break;
      case 'wf-export-sample': openSampleModal(); break;
      case 'wf-meta': openMetaModal(); break;
      case 'wf-quick-x': {
        const w = S.work; const d = w.data; if (!d) break; const nx = Number($('#quickX').value);
        const picked = await call('pick_save', { title: '另存改 X 后的字库', filter: 'gfont 字库', extensions: ['gfont'], name: baseName(w.path).replace(/\.gfont$/i, '') + `-x${nx}.gfont`, initial: dirName(w.path) });
        if (!picked.path) break;
        setBusy(true, '正在另存…');
        try { const res = await call('save_meta', { path: w.path, out: picked.path, name: d.display_name, author: d.author, desc: d.desc, x: nx }); setBusy(false); toast(`已另存 ${baseName(res.out)}`); await reloadLibrary(false); status(`已另存 ${baseName(res.out)}`); } catch (err) { setBusy(false); toast(err.message, true); }
        break;
      }
      case 'wiz-pick': {
        const w = S.wizard;
        if (arg === 'all') { const p = await call('pick_file', { title: '选择 hanzi-writer all.json', filter: 'JSON 数据', extensions: ['json'] }); if (p.path) { w.allJson = p.path; w.stats = null; w.statsKey = ''; render(); loadWizardStats(); } }
        else if (arg === 'base') { const p = await pickGfont('选择基底 gfont'); if (p) { w.base = p; w.stats = null; w.statsKey = ''; render(); loadWizardStats(); } }
        else if (arg === 'out') { const p = await call('pick_save', { title: '选择输出 gfont', filter: 'gfont 字库', extensions: ['gfont'], name: (w.name || 'HANZI') + '.gfont', initial: dirName(w.base) || S.libraryDir }); if (p.path) { w.out = p.path; render(); } }
        break;
      }
      case 'wiz-go': { const n = Number(arg); if (!wizardCan(n)) { toast('先选好 all.json 与基底字库', true); break; } S.wizard.step = n; render(); if (n === 3) loadWizardStats(); break; }
      case 'wiz-next': { const n = S.wizard.step + 1; if (n <= 4 && wizardCan(n)) { S.wizard.step = n; render(); if (n === 3) loadWizardStats(); } break; }
      case 'wiz-prev': { S.wizard.step = Math.max(1, S.wizard.step - 1); render(); break; }
      case 'wiz-build': await wizardBuild(); break;
      case 'wiz-open-work': if (S.wizard.report) await openFontPath(S.wizard.report.out); break;
      case 'compare-pick': {
        const c = S.compare;
        if (arg === 'target') { const p = await pickGfont('选择目标字库'); if (p) { c.target = p; c.plan = null; c.out = ''; c.name = ''; c.x = ''; c.author = ''; c.desc = ''; render(); } }
        else { const p = await pickGfont('选择捐助字库（标准符号来源）'); if (p) { c.donor = p; c.plan = null; render(); } }
        break;
      }
      case 'compare-plan': await loadComparePlan(); break;
      case 'compare-out': {
        const c = S.compare; if (!c.out) { c.out = (dirName(c.target) || S.libraryDir) + '\\' + (c.name || 'fill') + '.gfont'; }
        const p = await call('pick_save', { title: '选择补符号输出文件', filter: 'gfont 字库', extensions: ['gfont'], name: baseName(c.out), initial: dirName(c.out) });
        if (p.path) { c.out = p.path; render(); }
        break;
      }
      case 'compare-filter': { S.compare.diffFilter = arg; const rows = compareFilteredMissing(); S.compare.previewCp = rows[0] ?? null; render(); if (S.compare.previewCp != null) await loadComparePreview(S.compare.previewCp); break; }
      case 'compare-row': { const cp = Number(arg); $$('#compareRows tr').forEach((r) => r.classList.toggle('active', Number(r.dataset.arg) === cp)); await loadComparePreview(cp); break; }
      case 'compare-fill': await compareFill(); break;
      case 'verify-pick': {
        if (arg === 'product') { const p = await pickGfont('选择待校验字库'); if (p) { S.verify.product = p; S.verify.report = null; render(); } }
        else { const p = await pickGfont('选择基准字库（可选）'); if (p) { S.verify.target = p; S.verify.report = null; render(); } }
        break;
      }
      case 'verify-clear-target': S.verify.target = ''; S.verify.report = null; render(); break;
      case 'verify-run': {
        const v = S.verify; if (!v.product) break; setBusy(true, '正在校验字库…'); v.loading = true; render();
        try { v.report = await call('verify', { product: v.product, target: v.target || null }); addHistory(`校验 ${baseName(v.product)} · ${v.report.gates.every((g) => g.ok) ? '通过' : '有未通过项'}`, v.report.gates.every((g) => g.ok)); status(`校验 ${v.report.product}：${v.report.gates.filter((g) => g.ok).length}/${v.report.gates.length} 通过`); } catch (err) { toast(err.message, true); addHistory(`校验失败 · ${err.message}`, false); }
        v.loading = false; setBusy(false); render(); break;
      }
      case 'verify-export': {
        const v = S.verify; if (!v.report) break;
        const p = await call('pick_save', { title: '导出校验 JSON', filter: 'JSON 报告', extensions: ['json'], name: baseName(v.product).replace(/\.gfont$/i, '') + '-verify.json', initial: dirName(v.product) });
        if (p.path) { await call('save_text', { path: p.path, text: JSON.stringify(v.report, null, 2) }); toast(`已导出 ${baseName(p.path)}`); addHistory(`导出校验报告 ${baseName(p.path)}`, true); }
        break;
      }
      case 'coverage-refresh': S.coverage.matrix = null; render(); await loadCoverage(S.coverage.target); break;
      case 'modal-close': closeModal(); break;
      case 'modal-save-meta': await modalSaveMeta(); break;
      case 'modal-save-sample': await modalSaveSample(); break;
      case 'modal-open-work': { const out = arg; closeModal(); await openFontPath(out); break; }
      default: break;
    }
  } catch (err) {
    toast(err && err.message ? err.message : String(err), true);
    console.error(err);
  }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { if (S.modal) closeModal(); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if (S.view === 'work') { const el = $('#workSearch'); if (el) { el.focus(); el.select(); } }
    else if (S.view === 'home') navigate('work');
  }
});

/* ---------- 启动 ---------- */
async function init() {
  try {
    const hello = await call('hello');
    S.hello = hello; S.version = hello.version; S.libraryDir = hello.library_dir; S.library = hello.library; S.theme = hello.theme || 'paper';
    render();
    status(`就绪 · 字库目录 ${S.libraryDir} · ${S.library.length} 个 .gfont`);
    if (!S.library.length) status('字库目录为空：点击顶部目录按钮选择 gcodeFonts 文件夹。');
  } catch (e) {
    render();
    toast('启动失败：' + e.message, true);
    status('启动失败：' + e.message);
  }
}
init();
