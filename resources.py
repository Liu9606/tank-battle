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

# 有些场合需要「字形与环境无关」：行为基线的像素指纹就是。
# 系统里装了哪个中文字体（SimHei / 微软雅黑 / 一个都没有的 CI runner）
# 会让同样的文字画出完全不同的像素，于是像素哈希随机器变，
# 看起来像「重构改了画面」。置这个环境变量后统一用 pygame 自带字体。
_FIXED_FONT = os.environ.get("TANK_FIXED_FONT", "") not in ("", "0")


def load_font(size, bold=False):
    if _FIXED_FONT:
        return pygame.font.Font(None, size + 4)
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
            self.lib["shoot"] = self._tone(880, 0.07, "saw", 0.14, decay=8.0)
            self.lib["hit"] = self._tone(220, 0.10, "saw", 0.20, decay=6.0)
            self.lib["boom"] = self._noise(0.34, 0.30, decay=5.0, lp=3)
            self.lib["die"] = self._sweep(520, 90, 0.45, 0.28, wave="tri", decay=3.5)
            self.lib["tick"] = self._tone(1320, 0.04, "tri", 0.11, decay=9.0)
            self.lib["clear"] = self._chord([523.25, 659.25, 783.99, 1046.50],
                                            0.55, 0.20, wave="tri", decay=3.0)
            self.lib["boss"] = self._chord([130.81, 155.56, 196.00],
                                           0.7, 0.24, wave="saw", decay=2.2)
            self.lib["pick"] = self._sweep(640, 1180, 0.14, 0.16, wave="tri", decay=5.0)
            self.lib["steel"] = self._tone(340, 0.09, "square", 0.15, decay=10.0)
            self.lib["combo"] = [self._tone(320 * 2 ** (i / 12.0), 0.06, "tri", 0.15,
                                            decay=7.0)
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

    def _tone(self, freq, dur, wave, vol, decay=5.0, attack=0.004):
        """单音。wave 支持 sine / square / tri / saw。

        早期只有 square：方波在 880Hz 上谐波极密，听起来像「哔」而不是「枪声」，
        而且所有音效都是方波，打完一局耳朵里全是同一块音色。加 tri（三角波，
        谐波按 1/n² 衰减，比方波柔和）和 saw（锯齿，谐波最丰富，适合做撞击）。
        """
        np = self.np
        n = max(1, int(self.sr * dur))
        t = np.arange(n) / self.sr
        ph = 2 * np.pi * freq * t
        if wave == "square":
            w = np.sign(np.sin(ph))
        elif wave == "tri":
            # 用 arcsin(sin) 生成三角波：比手写分段线性干净，也没有相位跳变
            w = (2 / np.pi) * np.arcsin(np.sin(ph))
        elif wave == "saw":
            w = 2 * ((freq * t) % 1.0) - 1.0
        else:
            w = np.sin(ph)
        env = np.exp(-np.linspace(0, decay, n))
        if attack > 0:
            # 起始 4ms 淡入，去掉数字合成的爆音（波形从 0 突然跳起会咔一下）
            a = max(1, int(self.sr * attack))
            env[:a] *= np.linspace(0.0, 1.0, a)
        return self._mk(w * env, vol)

    def _sweep(self, f0, f1, dur, vol, wave="square", decay=4.0):
        np = self.np
        n = max(1, int(self.sr * dur))
        f = np.linspace(f0, f1, n)
        phase = 2 * np.pi * np.cumsum(f) / self.sr
        if wave == "tri":
            w = (2 / np.pi) * np.arcsin(np.sin(phase))
        elif wave == "sine":
            w = np.sin(phase)
        else:
            w = np.sign(np.sin(phase))
        env = np.exp(-np.linspace(0, decay, n))
        a = max(1, int(self.sr * 0.004))
        env[:a] *= np.linspace(0.0, 1.0, a)
        return self._mk(w * env, vol)

    def _noise(self, dur, vol, decay=6.0, lp=2):
        """噪声（爆炸）。lp 是低通级数：级数越多越闷。

        老版固定 2 级低通，听起来像「噗」。现在 3 级 + 缓慢衰减，
        低频尾巴更长，接近炮弹出膛的闷响；再叠一点低频正弦当冲击感。
        """
        np = self.np
        n = max(1, int(self.sr * dur))
        w = np.random.uniform(-1, 1, n)
        for _ in range(lp):
            w = np.convolve(w, np.array([0.55, 0.45]), mode="same")
        # 叠一个下滑的低频正弦当「冲击」：纯噪声没有音高，听不出力度
        t = np.arange(n) / self.sr
        thump = 0.45 * np.sin(2 * np.pi * np.linspace(90, 40, n) * t)
        env = np.exp(-np.linspace(0, decay, n))
        return self._mk((w * 0.8 + thump) * env, vol)

    def _chord(self, freqs, dur, vol, wave="tri", decay=3.0):
        """多音叠加，用来做过关/Boss 出现的和弦，比单音扫频有分量。"""
        np = self.np
        n = max(1, int(self.sr * dur))
        t = np.arange(n) / self.sr
        out = np.zeros(n)
        for f in freqs:
            ph = 2 * np.pi * f * t
            if wave == "tri":
                out += (2 / np.pi) * np.arcsin(np.sin(ph))
            elif wave == "square":
                out += np.sign(np.sin(ph))
            else:
                out += np.sin(ph)
        out /= max(1, len(freqs))
        env = np.exp(-np.linspace(0, decay, n))
        a = max(1, int(self.sr * 0.006))
        env[:a] *= np.linspace(0.0, 1.0, a)
        return self._mk(out * env, vol)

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
