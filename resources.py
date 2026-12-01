# -*- coding: utf-8 -*-
"""资源层：字体、程序合成音效、存档读写、窗口图标、PyInstaller 路径。

这一层不依赖 Game，可单独测试。
"""
import json
import os
import sys

import pygame


def _font_path():
    for p in (r"C:\Windows\Fonts\simhei.ttf",
              r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\msyhbd.ttc",
              r"C:\Windows\Fonts\simsun.ttc"):
        if os.path.exists(p):
            return p
    return None


_FONT_FILE = _font_path()


def load_font(size, bold=False):
    if _FONT_FILE:
        try:
            f = pygame.font.Font(_FONT_FILE, size)
            if bold:
                f.set_bold(True)
            return f
        except Exception:
            pass
    try:
        return pygame.font.SysFont("microsoftyahei,simhei,arial", size, bold=bold)
    except Exception:
        return pygame.font.Font(None, size + 4)


class Sfx:
    """程序合成音效；无声卡/无 numpy 时静默降级。"""

    # mixer 默认只有 8 个同时发声通道，中后期同屏爆炸一起响会被静默丢弃。
    # 开到 16 个，并给爆炸 / Boss 保留 2 个专用通道，保证最响的那两下永远有位置。
    CHANNELS = 16
    RESERVED = 2
    LOUD = ("boom", "die")

    def __init__(self):
        self.ok = False
        self.lib = {}
        self.loud_ch = []
        self._loud_i = 0
        try:
            import numpy as np
            self.np = np
            self.sr = 22050
            self.lib["shoot"] = self._tone(880, 0.07, "square", 0.18)
            self.lib["hit"] = self._tone(220, 0.10, "square", 0.22)
            self.lib["boom"] = self._noise(0.28, 0.30)
            self.lib["die"] = self._sweep(520, 90, 0.45, 0.30)
            self.lib["tick"] = self._tone(1320, 0.04, "square", 0.12)
            self.lib["clear"] = self._sweep(400, 1200, 0.40, 0.22)
            self.lib["combo"] = [self._tone(320 * 2 ** (i / 12.0), 0.06, "square", 0.16)
                                 for i in range(13)]
            self._setup_channels()
            self.ok = True
        except Exception:
            self.ok = False

    def _setup_channels(self):
        """扩通道 + 留出专用通道；mixer 没起来时静默跳过。"""
        try:
            if not pygame.mixer.get_init():
                return
            pygame.mixer.set_num_channels(self.CHANNELS)
            pygame.mixer.set_reserved(self.RESERVED)
            self.loud_ch = [pygame.mixer.Channel(i) for i in range(self.RESERVED)]
        except Exception:
            self.loud_ch = []

    def _mk(self, mono, vol):
        np = self.np
        a = np.clip(mono * vol, -1.0, 1.0)
        arr = np.stack([a, a], axis=1)
        arr = np.ascontiguousarray((arr * 32767).astype(np.int16))
        return pygame.sndarray.make_sound(arr)

    def _tone(self, freq, dur, wave, vol):
        np = self.np
        n = max(1, int(self.sr * dur))
        t = np.arange(n) / self.sr
        if wave == "square":
            w = np.sign(np.sin(2 * np.pi * freq * t))
        else:
            w = np.sin(2 * np.pi * freq * t)
        env = np.exp(-np.linspace(0, 5, n))
        return self._mk(w * env, vol)

    def _sweep(self, f0, f1, dur, vol):
        np = self.np
        n = max(1, int(self.sr * dur))
        f = np.linspace(f0, f1, n)
        phase = 2 * np.pi * np.cumsum(f) / self.sr
        w = np.sign(np.sin(phase))
        env = np.exp(-np.linspace(0, 4, n))
        return self._mk(w * env, vol)

    def _noise(self, dur, vol):
        np = self.np
        n = max(1, int(self.sr * dur))
        w = np.random.uniform(-1, 1, n)
        # 一阶 FIR 低通 + 二次平滑，让爆炸更闷（向量化，无 Python 循环）
        w = np.convolve(w, np.array([0.55, 0.45]), mode="same")
        w = np.convolve(w, np.array([0.5, 0.5]), mode="same")
        env = np.exp(-np.linspace(0, 6, n))
        return self._mk(w * env, vol)

    def play(self, name):
        if not self.ok:
            return
        s = self.lib.get(name)
        if not s:
            return
        try:
            if name in self.LOUD and self.loud_ch:
                # 爆炸走专用通道，轮转使用，避免同帧两下发不出来
                ch = self.loud_ch[self._loud_i % len(self.loud_ch)]
                self._loud_i += 1
                ch.play(s)
            else:
                s.play()
        except Exception:
            pass

    def play_combo(self, n):
        """连杀音高：每级 +1 半音，封顶 +12。预生成 Sound，不在运行时变频。"""
        if not self.ok:
            return
        try:
            ladder = self.lib.get("combo")
            if not ladder:
                return
            s = ladder[max(0, min(len(ladder) - 1, int(n)))]
            s.play()
        except Exception:
            pass


def resource_path(name):
    """兼容 PyInstaller 单文件模式（资源被解包到 _MEIPASS）"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def save_dir():
    """存档目录：exe 同级目录，不可写时退回用户目录"""
    if getattr(sys, "frozen", False):
        cands = [os.path.dirname(sys.executable),
                 os.path.join(os.path.expanduser("~"), "坦克大战存档")]
    else:
        cands = [os.path.dirname(os.path.abspath(__file__)),
                 os.path.join(os.path.expanduser("~"), "坦克大战存档")]
    for d in cands:
        try:
            os.makedirs(d, exist_ok=True)
            probe = os.path.join(d, ".w")
            with open(probe, "w", encoding="utf-8") as fp:
                fp.write("1")
            os.remove(probe)
            return d
        except Exception:
            continue
    return None


def safe_int(value, default=0, lo=0, hi=10 ** 9):
    """把存档里的任意脏数据转成安全的非负整数。

    存档是用户能直接看到的文本文件，手改、断电写坏、旧版本遗留都可能塞进
    str / None / dict / inf / 负数。`int(x or 0)` 只能挡住 None 和 0，
    其余会直接抛 ValueError / OverflowError / TypeError —— 而这段代码在
    Game() 构造里，等于整个游戏打不开（实测 {"best": "abc"} 就是必崩）。
    """
    try:
        if isinstance(value, bool):
            return 0
        n = int(float(value))       # 先 float 才能吃 "3.0" 和 numpy 标量
    except (TypeError, ValueError, OverflowError):
        return default
    if n < lo:
        return lo
    if n > hi:
        return hi
    return n


def load_save():
    d = save_dir()
    if not d:
        return {}
    p = os.path.join(d, "save.json")
    try:
        with open(p, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_save(data):
    d = save_dir()
    if not d:
        return
    try:
        with open(os.path.join(d, "save.json"), "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass


def make_window_icon(size=64):
    """程序内绘制窗口图标，不依赖外部 ico"""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    u = size / 32.0
    pygame.draw.rect(s, (26, 26, 32), (0, 0, size, size), border_radius=int(5 * u))
    pygame.draw.polygon(s, (108, 108, 122), [(4 * u, 11 * u), (9 * u, 9 * u), (9 * u, 26 * u), (4 * u, 24 * u)])
    pygame.draw.polygon(s, (108, 108, 122), [(28 * u, 11 * u), (23 * u, 9 * u), (23 * u, 26 * u), (28 * u, 24 * u)])
    pygame.draw.rect(s, (206, 168, 44), (10 * u, 11 * u, 12 * u, 14 * u))
    pygame.draw.rect(s, (248, 236, 132), (10 * u, 11 * u, 12 * u, 14 * u), max(1, int(u)))
    pygame.draw.rect(s, (255, 244, 176), (13 * u, 14.5 * u, 6 * u, 6 * u))
    pygame.draw.rect(s, (255, 244, 176), (14.8 * u, 2.5 * u, 2.4 * u, 13 * u))
    return s
