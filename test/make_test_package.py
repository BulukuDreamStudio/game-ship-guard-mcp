#!/usr/bin/env python3
"""造一个像样的 HTML5 游戏测试包，用来真测 audit_game_build / package_game_zip。

故意埋了四类问题：
1. index.html 引用了不存在的 assets/missing-boss.png（断链）
2. assets/bgm.wav 约 23MB（默认 20MB 上限会超重）
3. node_modules / .git / __pycache__ / .vscode / .DS_Store / .env（垃圾档）
4. 其余素材和代码都是真的：图片是能打开的 PNG，wav 是能播的音频，js 是能玩的游戏

用法：python test/make_test_package.py [输出目录]
默认输出到 ./test/sample-game
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path


def write_png(path: Path, width: int, height: int, pixel) -> None:
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0
        for x in range(width):
            r, g, b, a = pixel(x, y)
            raw += bytes((r, g, b, a))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def write_wav(path: Path, seconds: int, sample_rate: int = 44100) -> None:
    one_sec = bytearray()
    for i in range(sample_rate):
        # 220Hz 正弦 + 一点泛音，听起来像低音铺底
        v = 0.35 * math.sin(2 * math.pi * 220 * i / sample_rate) + 0.15 * math.sin(
            2 * math.pi * 440 * i / sample_rate
        )
        one_sec += struct.pack("<h", int(v * 12000))
    frames = bytes(one_sec) * seconds
    header = (
        b"RIFF"
        + struct.pack("<I", 36 + len(frames))
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16)
        + b"data"
        + struct.pack("<I", len(frames))
    )
    path.write_bytes(header + frames)


INDEX_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>星港守卫 Star Harbor</title>
  <link rel="stylesheet" href="css/style.css" />
  <link rel="icon" href="assets/icon.png" />
</head>
<body>
  <div id="hud">
    <span id="score">0</span>
    <button id="mute">♪</button>
  </div>
  <canvas id="game"></canvas>
  <div id="start">
    <h1>星港守卫</h1>
    <p>拖动飞船，自动开火。守住星港 60 秒。</p>
    <button id="play">开始</button>
  </div>
  <img id="boss" src="assets/missing-boss.png" alt="boss" hidden />
  <audio id="bgm" src="assets/bgm.wav" loop preload="auto"></audio>
  <script src="js/game.js"></script>
</body>
</html>
"""

STYLE_CSS = """:root { color-scheme: dark; }
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; background: #05060f; overflow: hidden;
  font-family: -apple-system, "PingFang SC", system-ui, sans-serif; }
#game { display: block; width: 100vw; height: 100vh; touch-action: none;
  background: url("../assets/background.png") center/cover no-repeat; }
#hud { position: fixed; inset: 0 0 auto 0; display: flex; justify-content: space-between;
  padding: calc(8px + env(safe-area-inset-top)) 14px 8px; pointer-events: none; }
#score { font-size: 22px; font-weight: 700; color: #7ef0ff; letter-spacing: 1px; }
#mute { pointer-events: auto; width: 44px; height: 44px; border-radius: 22px;
  border: 1px solid #2b3a55; background: rgba(10, 18, 32, .7); color: #7ef0ff; font-size: 18px; }
#start { position: fixed; inset: 0; display: grid; place-content: center; gap: 12px;
  text-align: center; background: radial-gradient(circle at 50% 40%, #12224a, #05060f 70%); }
#start.hidden { display: none; }
#start h1 { margin: 0; font-size: 34px; color: #eaf6ff; letter-spacing: 4px; }
#start p { margin: 0; color: #8fa6c4; font-size: 14px; }
#play { margin: 10px auto 0; width: 160px; height: 48px; border: 0; border-radius: 24px;
  background: linear-gradient(#39d0ff, #1a7ad9); color: #04121f; font-size: 17px; font-weight: 700; }
"""

GAME_JS = """// 星港守卫：一个能真玩的小游戏（拖动移动，自动开火）
const canvas = document.getElementById('game');
const ctx = canvas.getContext('2d');
const scoreEl = document.getElementById('score');
const startPanel = document.getElementById('start');
const bgm = document.getElementById('bgm');

let W = 0, H = 0, dpr = Math.min(window.devicePixelRatio || 1, 2);
function resize() {
  W = window.innerWidth; H = window.innerHeight;
  canvas.width = W * dpr; canvas.height = H * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
window.addEventListener('resize', resize);
resize();

const state = {
  running: false, score: 0, t: 0,
  player: { x: 0, y: 0, r: 16, cool: 0 },
  bullets: [], enemies: [], particles: [],
};

function reset() {
  state.score = 0; state.t = 0; state.bullets = []; state.enemies = []; state.particles = [];
  state.player.x = W / 2; state.player.y = H - 120;
  scoreEl.textContent = '0';
}

function spawn() {
  const edge = Math.random() * W;
  state.enemies.push({ x: edge, y: -30, vy: 70 + Math.random() * 60, r: 14, hp: 1 });
}

function burst(x, y, color) {
  for (let i = 0; i < 8; i++) {
    const a = (Math.PI * 2 * i) / 8;
    state.particles.push({ x, y, vx: Math.cos(a) * 90, vy: Math.sin(a) * 90, life: 0.5, color });
  }
}

function update(dt) {
  state.t += dt;
  const p = state.player;
  p.cool -= dt;
  if (p.cool <= 0) { p.cool = 0.18; state.bullets.push({ x: p.x, y: p.y - 18, vy: -520 }); }

  if (Math.random() < dt * 0.9) spawn();

  state.bullets.forEach(b => (b.y += b.vy * dt));
  state.bullets = state.bullets.filter(b => b.y > -20);

  state.enemies.forEach(e => (e.y += e.vy * dt));
  for (const e of state.enemies) {
    for (const b of state.bullets) {
      if (b.dead) continue;
      if (Math.hypot(b.x - e.x, b.y - e.y) < e.r + 4) {
        b.dead = true; e.hp -= 1;
        if (e.hp <= 0) { e.dead = true; state.score += 10; scoreEl.textContent = state.score; burst(e.x, e.y, '#ff9f43'); }
      }
    }
    if (!e.dead && Math.hypot(e.x - p.x, e.y - p.y) < e.r + p.r) {
      e.dead = true; state.score = Math.max(0, state.score - 5); scoreEl.textContent = state.score; burst(e.x, e.y, '#ff4757');
    }
  }
  state.bullets = state.bullets.filter(b => !b.dead);
  state.enemies = state.enemies.filter(e => !e.dead && e.y < H + 40);

  state.particles.forEach(pt => { pt.x += pt.vx * dt; pt.y += pt.vy * dt; pt.life -= dt; });
  state.particles = state.particles.filter(pt => pt.life > 0);
}

function draw() {
  ctx.clearRect(0, 0, W, H);
  const p = state.player;
  ctx.save();
  ctx.translate(p.x, p.y);
  ctx.fillStyle = '#7ef0ff';
  ctx.beginPath(); ctx.moveTo(0, -20); ctx.lineTo(14, 16); ctx.lineTo(-14, 16); ctx.closePath(); ctx.fill();
  ctx.restore();

  ctx.fillStyle = '#ffe066';
  state.bullets.forEach(b => ctx.fillRect(b.x - 2, b.y - 10, 4, 14));

  ctx.fillStyle = '#ff6b81';
  state.enemies.forEach(e => { ctx.beginPath(); ctx.arc(e.x, e.y, e.r, 0, Math.PI * 2); ctx.fill(); });

  state.particles.forEach(pt => {
    ctx.globalAlpha = Math.max(pt.life * 2, 0);
    ctx.fillStyle = pt.color;
    ctx.fillRect(pt.x, pt.y, 3, 3);
  });
  ctx.globalAlpha = 1;
}

let last = 0;
function loop(now) {
  const dt = Math.min((now - last) / 1000 || 0, 0.05);
  last = now;
  if (state.running) update(dt);
  draw();
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);

function moveTo(x, y) { state.player.x = x; state.player.y = y - 40; }
canvas.addEventListener('pointermove', e => moveTo(e.clientX, e.clientY));
canvas.addEventListener('pointerdown', e => moveTo(e.clientX, e.clientY));

document.getElementById('play').addEventListener('click', () => {
  startPanel.classList.add('hidden');
  reset();
  state.running = true;
  bgm.volume = 0.35;
  bgm.play().catch(() => {});  // iOS 需要用户手势后才能播放
});

document.getElementById('mute').addEventListener('click', () => {
  bgm.muted = !bgm.muted;
});
"""


def build_clean(out: Path) -> None:
    """干净的对照组：没有断链、没有垃圾档、体积小，audit 应该返回 ok = true。"""
    out.mkdir(parents=True, exist_ok=True)
    (out / "css").mkdir(exist_ok=True)
    (out / "js").mkdir(exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)
    (out / "index.html").write_text(
        INDEX_HTML.replace('  <img id="boss" src="assets/missing-boss.png" alt="boss" hidden />\n', ""),
        encoding="utf-8",
    )
    (out / "css" / "style.css").write_text(STYLE_CSS, encoding="utf-8")
    (out / "js" / "game.js").write_text(GAME_JS, encoding="utf-8")

    def sprite(x, y):
        cx, cy = x % 64, y % 64
        d = math.hypot(cx - 32, cy - 32)
        palette = [(126, 240, 255), (255, 224, 102), (255, 107, 129), (160, 255, 190)]
        r, g, b = palette[x // 64]
        return (r, g, b, 0 if d > 30 else 255)

    write_png(out / "assets" / "sprites.png", 256, 64, sprite)

    def stars(x, y):
        return (255, 255, 255, 255) if (x * 7 + y * 13) % 97 < 4 else (8 + y // 12, 12 + y // 9, 40 + y // 5, 255)

    write_png(out / "assets" / "background.png", 512, 512, stars)

    def icon(x, y):
        return (57, 208, 255, 255) if math.hypot(x - 32, y - 32) < 26 else (5, 6, 15, 255)

    write_png(out / "assets" / "icon.png", 64, 64, icon)
    write_wav(out / "assets" / "bgm.wav", seconds=8)
    print(f"干净对照包已生成：{out}")


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "css").mkdir(exist_ok=True)
    (out / "js").mkdir(exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)

    (out / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (out / "css" / "style.css").write_text(STYLE_CSS, encoding="utf-8")
    (out / "js" / "game.js").write_text(GAME_JS, encoding="utf-8")

    # 精灵图：256x64，四个 64x64 格子
    def sprite(x, y):
        cx, cy = x % 64, y % 64
        d = math.hypot(cx - 32, cy - 32)
        cell = x // 64
        palette = [(126, 240, 255), (255, 224, 102), (255, 107, 129), (160, 255, 190)]
        r, g, b = palette[cell]
        alpha = 0 if d > 30 else 255
        return (r, g, b, alpha)

    write_png(out / "assets" / "sprites.png", 256, 64, sprite)

    def stars(x, y):
        n = (x * 7 + y * 13) % 97
        if n < 4:
            return (255, 255, 255, 255)
        return (8 + y // 12, 12 + y // 9, 40 + y // 5, 255)

    write_png(out / "assets" / "background.png", 512, 512, stars)

    def icon(x, y):
        d = math.hypot(x - 32, y - 32)
        return (57, 208, 255, 255) if d < 26 else (5, 6, 15, 255)

    write_png(out / "assets" / "icon.png", 64, 64, icon)

    write_wav(out / "assets" / "bgm.wav", seconds=261)  # 约 23MB，故意超过 20MB 上限

    # ---- 以下是故意埋的垃圾档 ----
    nm = out / "node_modules" / "fake-lib"
    nm.mkdir(parents=True, exist_ok=True)
    (nm / "package.json").write_text('{"name":"fake-lib","version":"0.0.1"}\n', encoding="utf-8")
    (nm / "index.js").write_text("module.exports = {};\n", encoding="utf-8")
    (nm / "README.md").write_text("placeholder\n", encoding="utf-8")

    git = out / ".git"
    git.mkdir(exist_ok=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git / "config").write_text('[core]\n\trepositoryformatversion = 0\n', encoding="utf-8")

    pyc = out / "__pycache__"
    pyc.mkdir(exist_ok=True)
    (pyc / "build.cpython-310.pyc").write_bytes(b"\x00\x01\x02fake pyc" * 20)

    vs = out / ".vscode"
    vs.mkdir(exist_ok=True)
    (vs / "settings.json").write_text('{"editor.tabSize": 2}\n', encoding="utf-8")

    (out / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1fake-ds-store")
    (out / ".env").write_text("API_KEY=demo-not-a-real-key\n", encoding="utf-8")

    print(f"测试包已生成：{out}")


if __name__ == "__main__":
    here = Path(__file__).parent
    if len(sys.argv) > 1:
        build(Path(sys.argv[1]))
    else:
        build(here / "sample-game")
        build_clean(here / "sample-game-clean")
