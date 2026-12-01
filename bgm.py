# -*- coding: utf-8 -*-
"""背景音乐：程序合成的循环 BGM。

设计取舍（为什么不是「预制一首 30 秒的 wav 循环播放」）：

- 预制音频要 base64 塞进源码或额外打包文件，前者撑爆 tank.py，后者让 exe
  多一个必须随包分发的资源，而本项目一直坚持「单文件 exe + 零外部资源」。
- 更重要的原因是**音乐要跟关卡一起变调**。用一个固定 wav 循环，15 关听起来
  一模一样；而按关卡实时推算音高，同一段动机在第 1 关和第 15 关是两个情绪。

做法：把 8 小节写成「音名 + 时值」的序列，运行时按关卡移调（每 3 关升 1 个
半音，封顶 +4），再用 resources.Sfx 的合成函数拼成若干个短 AudioBuffer，
按小节顺序混音。每小节的音在构造时预生成，播放时只剩 blit + play 的开销。

节拍取 112 BPM：比走路慢、比心跳快，正好盖住坦克履带的节奏感，
又不至于像进行曲那样催人。

线程模型：mixer 的 music 通道由 pygame 自己的混音线程驱动，我们只负责
在每小节结束时计算下一小节该播什么，全部在主线程的 tick() 里完成。
"""
import math
import random

import pygame

# 音名 → 频率（A4 = 440Hz，十二平均律）
_NOTE_BASE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6,
              "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def note_hz(name, octave):
    """把 'A' + 4 换成 440.0 Hz。"""
    semi = _NOTE_BASE[name] + (octave - 4) * 12
    return 440.0 * (2.0 ** (semi / 12.0))


# 主题动机：低音线（每小节一个根音）+ 主旋律（8 分音符网格，None = 休止）
# 用 A 小调：A-C-D-E，天然的「紧张但不喧闹」，适合当背景而不是主角。
BASS_LINE = [
    ("A", 2), ("A", 2), ("F", 2), ("G", 2),
    ("A", 2), ("A", 2), ("C", 3), ("G", 2),
]

MELODY = [
    # 第 1 小节：主音起，往下走
    [("A", 4, 2), ("C", 5, 1), ("B", 4, 1), ("A", 4, 2)],
    # 第 2 小节：重复，尾部留白
    [("A", 4, 2), ("E", 4, 1), ("F", 4, 1), (None, 0, 4)],
    # 第 3 小节：上行到 F
    [("F", 4, 2), ("A", 4, 1), ("C", 5, 1), ("D", 5, 2)],
    # 第 4 小节：回落
    [("C", 5, 2), ("B", 4, 1), ("A", 4, 1), ("G", 4, 2)],
    # 第 5 小节：变奏，密度提高
    [("A", 4, 1), ("A", 4, 1), ("C", 5, 1), ("D", 5, 1), ("E", 5, 2)],
    # 第 6 小节：冲高
    [("E", 5, 2), ("D", 5, 1), ("C", 5, 1), ("B", 4, 2)],
    # 第 7 小节：C 大调色彩
    [("C", 5, 2), ("E", 5, 1), ("G", 5, 1), ("E", 5, 2)],
    # 第 8 小节：回到主音，接回开头
    [("D", 5, 1), ("C", 5, 1), ("B", 4, 2), ("A", 4, 2)],
]

BPM = 112
BEATS_PER_BAR = 4
# 每 3 关移调 +1 半音，封顶 +4（再高就刺耳了）
MAX_TRANSPOSE = 4


class Bgm:
    """循环背景音乐。没有 mixer / numpy 时静默降级，不抛异常。"""

    def __init__(self, sfx):
        self.ok = False
        self.sfx = sfx
        self.np = getattr(sfx, "np", None)
        self.sr = getattr(sfx, "sr", 22050)
        self.bars = []          # 每个小节一个 Sound（已按当前移调生成）
        self.bar_bpm = BPM
        self.transpose = 0
        self.started = False
        self.paused = False
        self.ch = None
        self.timer = 0.0        # 距下一小节还剩多少秒
        self.bar_i = 0
        self.bar_len = 0.0
        self._cache = {}        # (transpose) -> bars
        try:
            if not sfx.ok or self.np is None:
                return
            if not pygame.mixer.get_init():
                return
            self.ch = pygame.mixer.Channel(getattr(sfx, "RESERVED", 2))
            self.ok = True
        except Exception:
            self.ok = False

    # -- 合成 ------------------------------------------------------------
    def _bar_seconds(self):
        return BEATS_PER_BAR * 60.0 / self.bar_bpm

    def _render_bar(self, idx, transpose):
        """把第 idx 小节的低音 + 旋律合成一个 Sound。"""
        np = self.np
        dur = self._bar_seconds()
        n = max(1, int(self.sr * dur))
        buf = np.zeros(n, dtype=np.float64)

        def add(freq, start, length, vol, wave):
            if freq is None or length <= 0:
                return
            i0 = int(start * self.sr)
            ln = int(length * self.sr)
            if i0 >= n or ln <= 0:
                return
            ln = min(ln, n - i0)
            t = np.arange(ln) / self.sr
            ph = 2 * np.pi * freq * t
            if wave == "tri":
                w = (2 / np.pi) * np.arcsin(np.sin(ph))
            elif wave == "square":
                w = np.sign(np.sin(ph))
            elif wave == "saw":
                w = 2 * ((freq * t) % 1.0) - 1.0
            else:
                w = np.sin(ph)
            env = np.exp(-np.linspace(0, 3.0, ln))
            a = max(1, int(self.sr * 0.005))
            env[:a] *= np.linspace(0.0, 1.0, a)
            # 尾部 8ms 淡出，避免小节之间出现咔哒声
            f = min(ln, max(1, int(self.sr * 0.008)))
            env[-f:] *= np.linspace(1.0, 0.0, f)
            buf[i0:i0 + ln] += w * env * vol

        # 低音：每小节一个长音，占满整小节，音量压到很低（背景不抢戏）
        if idx < len(BASS_LINE):
            bn, bo = BASS_LINE[idx]
            add(note_hz(bn, bo) * (2.0 ** (transpose / 12.0)),
                0.0, dur * 0.95, 0.10, "tri")
            # 低八度补一层，让低频更实
            add(note_hz(bn, bo) / 2 * (2.0 ** (transpose / 12.0)),
                0.0, dur * 0.95, 0.05, "sine")

        # 旋律：按 8 分音符推进
        if idx < len(MELODY):
            beat = dur / (BEATS_PER_BAR * 2.0)     # 一个 8 分音符的时长
            pos = 0.0
            for item in MELODY[idx]:
                nname, noct, beats = item
                if nname is None:
                    pos += beat * beats
                    continue
                f = note_hz(nname, noct) * (2.0 ** (transpose / 12.0))
                add(f, pos, beat * beats * 0.92, 0.16, "tri")
                pos += beat * beats

        a = np.clip(buf, -1.0, 1.0)
        arr = np.stack([a, a], axis=1)
        arr = np.ascontiguousarray((arr * 32767).astype(np.int16))
        return pygame.sndarray.make_sound(arr)

    def _bars_for(self, transpose):
        if transpose in self._cache:
            return self._cache[transpose]
        bars = [self._render_bar(i, transpose) for i in range(len(MELODY))]
        self._cache[transpose] = bars
        return bars

    # -- 控制 ------------------------------------------------------------
    def set_level(self, level):
        """关卡变化时移调。只记下目标移调，真正的合成推迟到 start()。

        为什么不在 set_level 里直接合成：tests/ 与 soak100.py 会反复
        `Game()` + `load_level()`，每次合成 8 小节等于白白吃掉几十毫秒；
        而它们在无头环境里根本不播音乐。
        """
        if not self.ok:
            return
        t = min(MAX_TRANSPOSE, max(0, level // 3))
        if t == self.transpose:
            return
        self.transpose = t
        self.bars = []          # 让下一次 start/tick 重新取

    def start(self):
        if not self.ok or self.started:
            return
        try:
            if not self.bars:
                self.bars = self._bars_for(self.transpose)
            self.started = True
            self.bar_i = 0
            self.bar_len = self._bar_seconds()
            self.timer = self.bar_len
            self.ch.play(self.bars[0])
        except Exception:
            self.ok = False

    def stop(self):
        if not self.ok:
            return
        try:
            self.ch.stop()
        except Exception:
            pass
        self.started = False

    def set_paused(self, paused):
        """暂停时压音量而不是停播：突然静音比压低更突兀。"""
        if not self.ok or not self.started:
            return
        self.paused = paused
        try:
            self.ch.set_volume(0.25 if paused else 1.0)
        except Exception:
            pass

    def tick(self, dt):
        """每帧调用：到点了就接上下一小节。"""
        if not self.ok or not self.started or self.paused:
            return
        self.timer -= dt
        if self.timer > 0:
            return
        # 落后太多（掉帧/后台挂起）时不要补播一串，直接对齐到现在
        self.bar_len = self._bar_seconds()
        self.timer = self.bar_len
        if not self.bars:
            # 移调后小节还没生成（set_level 故意推迟合成）
            try:
                self.bars = self._bars_for(self.transpose)
            except Exception:
                self.ok = False
                return
        self.bar_i = (self.bar_i + 1) % max(1, len(self.bars))
        try:
            self.ch.play(self.bars[self.bar_i])
        except Exception:
            pass
