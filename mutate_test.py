# -*- coding: utf-8 -*-
"""变异测试：故意破坏源码，验证 pytest 是否真能抓住。

做法：对每次变异，把目标文件的某一段替换成"错误但语法合法"的版本，
跑指定测试子集，期望**至少一个测试失败**。如果变异后测试仍全绿，
说明这条测试是假保护。

拆分模块后每个变异带目标文件名，锚点找错文件会直接 SKIP 报出来。

运行：python mutate_test.py
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

# (说明, 目标文件, 原文, 替换成, pytest -k 表达式)
MUTATIONS = [
    ("水混进 BULLET_BLOCK（坦克能隔河互射变成子弹被河挡住）",
     "config.py",
     "BULLET_BLOCK = (BRICK, STEEL, BASE)",
     "BULLET_BLOCK = (BRICK, STEEL, BASE, WATER)",
     "water or steel_is_hardest"),
    ("去掉 set_dir 的格子对齐（第一轮最贵的 bug）",
     "physics.py",
     "target = round((tank.y - ALIGN) / TILE) * TILE + ALIGN",
     "target = tank.y",
     "set_dir"),
    ("砖块变成 HARD（BFS 不敢穿砖墙，敌人不会进攻）",
     "config.py",
     "HARD = (STEEL, BASE, WATER)",
     "HARD = (BRICK, STEEL, BASE, WATER)",
     "brick or bfs"),
    ("狙击手阈值被 heavy 盖住（历史实锤：sniper_shots=0）",
     "spawner.py",
     "elif roll < 0.40:",
     "elif roll < 0.0:",
     "sniper_appears"),
    ("狙击引信改回衰减式（一发都打不出）",
     "ai.py",
     "if t.charge > 0:",
     "if t.charge > 0 and self._aims_at_target(t):",
     "sniper_charge_latches"),
    ("自爆兵爆炸不再清砖",
     "ai.py",
     "self.grid[rr][cc] = EMPTY",
     "pass",
     "bomber_explosion_clears"),
    ("Boss 血量砍到 4（三阶段失效）",
     "config.py",
     "BOSS_HP = 24",
     "BOSS_HP = 4",
     "boss_spawns_and_has_high_hp"),
    ("连杀倍率取消",
     "combat.py",
     "mult = 1.0 + min(COMBO_CAP - 1.0, (self.combo - 1) * COMBO_STEP)",
     "mult = 1.0",
     "combo_multiplies"),
    ("Boss 形态不再交替（第 10 关也出炮击型）",
     "ai.py",
     "t.form = BOSS_FORMS[boss_index % len(BOSS_FORMS)]",
     't.form = "cannon"',
     "boss_form_alternates"),
    ("冲撞型 Boss 不再真的冲刺（只留名字）",
     "ai.py",
     "            t.dash_timer -= dt\n            t.speed = t.base_speed * BOSS_CHARGE_SPEED_MULT",
     "            t.dash_timer -= dt\n            t.speed = t.base_speed",
     "charger_boss_actually_dashes"),
    ("冰面惯性滑行关掉（slide 直接清零）",
     "physics.py",
     "        tank.slide = max(0.0, tank.slide - ICE_SLIDE_DECAY * dt)",
     "        tank.slide = 0.0",
     "ice_slide_continues"),
    ("让行逻辑关掉（对顶死锁回归）",
     "physics.py",
     "        other = self.tank_blocking(tank, tank.dir)\n        if other is None:\n            return None",
     "        other = self.tank_blocking(tank, tank.dir)\n        if True:\n            return None",
     "yield_dir or tank_blocking"),
    ("道具落点回到原始坐标偏移（半格 bug）",
     "combat.py",
     "self.powerups.append(Powerup(x + 5, y + 5, kind))",
     "self.powerups.append(Powerup(t.x + 2, t.y + 2, kind))",
     "powerup_drops_on_cell_center"),
    ("二级武器不再破钢块",
     "combat.py",
     'if b.power >= 2 and b.owner == "player":',
     'if b.power >= 99 and b.owner == "player":',
     "level2_weapon_breaks_steel"),
    ("道具炸弹不再清场",
     "combat.py",
     'victims = [t for t in self.tanks if t.alive and t.kind not in ("player", "boss")]',
     "victims = []",
     "bomb_powerup_clears or bomb_still_clears"),
    # --- 第九轮 A–F：打击反馈与工程兜底 ---
    ("震屏退回白噪声（每帧独立重掷，没有连续方向）",
     "render.py",
     "        t = getattr(self, \"_t_now\", 0.0) * SHAKE_OSC_SPEED",
     "        t = random.uniform(0, 6.28)",
     "shake_offset_is_smooth"),
    ("震屏改成线性衰减（末尾突然停住）",
     "tank.py",
     "            self.shake = max(0.0, self.shake - self.shake * SHAKE_DECAY * dt - 0.02 * dt)",
     "            self.shake = max(0.0, self.shake - dt * 6)",
     "shake_decays"),
    ("基地被毁立刻弹结算（爆炸被面板盖住）",
     "tank.py",
     "        self._request_game_over(\"基地被摧毁\", OVER_DELAY_BASE)",
     "        self.game_over(\"基地被摧毁\")",
     "game_over_is_deferred or base_destroyed_ends_game"),
    ("结算排队不幂等（每帧重新排队，永远不结算）",
     "tank.py",
     "        if self.state == \"gameover\" or self._over_pending is not None:\n            return",
     "        if self.state == \"gameover\":\n            return",
     "over_pending_is_idempotent"),
    ("输入缓冲窗口设成 0（等于没有缓冲）",
     "config.py",
     "INPUT_BUFFER = 0.12",
     "INPUT_BUFFER = 0.0",
     "input_buffer"),
    ("combo 音阶只生成 1 级（音高永远不变）",
     "resources.py",
     "                                 for i in range(13)]",
     "                                 for i in range(1)]",
     "combo_ladder"),
    ("mixer 通道数退回默认 8（高潮期音效被丢弃）",
     "resources.py",
     "    CHANNELS = 16",
     "    CHANNELS = 8",
     "mixer_has_enough_channels"),
    # 第九轮那条漂移事故：旧 draw() 借全局 random，画面效果能改玩法结果。
    # 变异把震屏噪声打回全局 random，test_draw_does_not_consume_global_random
    # 必须立刻红。这是本仓库最该守住的一条边界。
    ("震屏噪声退回全局 random（渲染开始扰动玩法随机流）",
     "render.py",
     "        rng = self._rng_render",
     "        import random as _gr; rng = _gr",
     "draw_does_not"),
    # 第十轮那条视觉事故：遮罩 alpha 190 时第 10 关钢块正好压在通关文案上，
    # 「十关全清 · 基地安然无恙」被灰方块截成两段。测试按像素约束，不锁 alpha 数值。
    ("覆盖层遮罩调回 190（钢块透出来截断通关文案）",
     "hud.py",
     "        overlay.fill((0, 0, 0, 248))",
     "        overlay.fill((0, 0, 0, 190))",
     "overlay_hides"),
    # 第十二轮：基地权重归一化。退回「roll 不乘 total」的老写法后，
    # 基地被选中率恒为 1-0.78=22%，难度曲线失效，第 1 关和第 15 关一样。
    ("目标抽签不归一化（难度曲线失效）",
     "ai.py",
     "        roll = random.random() * total",
     "        roll = random.random()",
     "base_weight"),
    # 第十二轮：敌人分工。全塞成 front 之后所有车盯同一个点，
    # 会在单格通道里排成一列互相顶。
    ("敌人分工全部退回正面（都挤同一条路）",
     "spawner.py",
     '        t.role = ("front", "left", "front", "right")[self.spawn_role_i % 4]',
     '        t.role = "front"',
     "spread_roles"),
    # 第十三轮：基地兜底。目标是 HARD 时不找落脚点，BFS 直接返回空路径，
    # 所有「想推基地」的敌人在整张图上失去寻路能力。
    ("基地目标不再找落脚格（BFS 对基地永远返回空）",
     "ai.py",
     "            goal = self._approach_cell(tx, ty)",
     "            goal = (min(COLS - 1, max(0, int(tx) // TILE)),\n"
     "                    min(ROWS - 1, max(0, int(ty) // TILE)))",
     "reaches_cell_next_to_base"),
    # 第十三轮：导出器只改 LEVELS 块。整文件重写会把 CH2TILE / cell_xy 冲掉。
    ("导出器整文件重写（冲掉 CH2TILE 与 cell_xy）",
     "editor.py",
     "    if m:\n"
     "        new_src = old[:m.start()] + block_src + old[m.end():]\n"
     "    else:\n"
     "        new_src = HEADER + block_src + TAIL",
     "    new_src = HEADER + block_src + TAIL",
     "export_writes_parseable"),
    # 第十三轮：BGM 移调。退回不随关卡变化后，15 关听起来完全一样。
    ("BGM 移调不再随关卡上升（15 关一个调）",
     "bgm.py",
     "        t = min(MAX_TRANSPOSE, max(0, level // 3))",
     "        t = 0",
     "transpose_rises"),
    # 第十三轮：游戏结束停 BGM。不停就会在结算画面继续放进行曲。
    ("游戏结束不停 BGM（结算画面还在放进行曲）",
     "tank.py",
     '        if getattr(self, "bgm", None) is not None:\n'
     '            self.bgm.stop()\n'
     '        self.best = max(self.best, self.score)',
     '        self.best = max(self.best, self.score)',
     "game_over_stops_music"),
    # 第十三轮：出兵延迟强清场。取消门控后，开阔图上敌人顺路经过出口
    # 就会被当成「出口堵死」，每次都要推走一辆车（soak 里表现为 unsticks 虚高）。
    ("常规出兵不再先等、直接强清场（路过出口被误判成堵死）",
     "spawner.py",
     "        if not force:\n            return False",
     "        if False:\n            return False",
     "spawn_waits_before_forcing"),
    # 第十四轮：补给站。三处「削弱机制但不报错」的变异——都只在特定玩法路径
    # 上表现出来，靠肉眼打一局基本看不出来。
    # 第十五轮重写了 _tick_station：站桩判定抽成 _station_kind_at/_station_spec，
    # moved 判定并入 kind is None，所以旧的锚点行不再存在，四条变异同步改锚点。
    ("补给站路过就充能（不需要站桩，机制退化成白送护盾）",
     "physics.py",
     "        kind = None if moved else self._station_kind_at(c, r)",
     "        kind = self._station_kind_at(c, r)",
     "depot_does_not_charge_while_moving"),
    ("补给站充能后不给护盾（充了个寂寞）",
     "physics.py",
     "            tank.shield = max(tank.shield, DEPOT_SHIELD_TIME)",
     "            tank.shield = max(tank.shield, 0.0)",
     "depot_charges_only_after_full_time"),
    ("补给站不进冷却（原地连点可以无限刷护盾）",
     "physics.py",
     "        self.station_cd[(c, r)] = cooldown",
     "        self.station_cd[(c, r)] = 0.0",
     "depot_goes_on_cooldown or depot_recharges_after_cooldown"),
    ("补给站离开后进度不清零（来回蹭两下就充能）",
     "physics.py",
     "        if kind is None or self.station_cd.get((c, r), 0.0) > 0:\n            tank.station_charge = 0.0\n            return",
     "        if kind is None or self.station_cd.get((c, r), 0.0) > 0:\n            tank.station_charge = tank.station_charge\n            return",
     "depot_resets_when_player_leaves"),
    # 第十四轮补：把补给站从自检机器人的决策里摘掉。这类「机制还在但没人走」
    # 的变异最隐蔽——所有单元测试都绿，只有端到端跑一局才看得出 depots 恒为 0。
    # 第十五轮改双列表后锚点同步更新（ready_depot/ready_arsenal）。
    ("自检机器人不再去补给站（机制在但没人走那条路）",
     "autopilot.py",
     "        if (want_depot or want_arsenal) and not threats:",
     "        if False and (want_depot or want_arsenal) and not threats:",
     "autopilot_actually_uses_depot"),
    # 第十四轮补：机器人在无敌人时不再开砖墙。历史上 `_bot_goto` 的开路判断
    # 写在调用方的「有敌人」条件下面，没有敌人时机器人会卡死在砖墙前。
    ("机器人被砖墙挡住时不再开火（会干站着）",
     "autopilot.py",
     "        if self._brick_ahead(p):\n            if not self._shot_hits_base(p):\n                self.fire(p)\n            return True",
     "        if False:\n            if not self._shot_hits_base(p):\n                self.fire(p)\n            return True",
     "bot_opens_brick_while_navigating"),
    # 第十五轮：弹药库。第二类站桩点，换的是武器而非护盾。
    ("弹药库站桩不升武器（站了个寂寞）",
     "physics.py",
     "            if tank.weapon < ARSENAL_WEAPON_GRANT:",
     "            if False:",
     "arsenal_grants_weapon"),
    ("弹药库不进冷却（原地连站刷武器）",
     "physics.py",
     "        self.station_cd[(c, r)] = cooldown",
     "        self.station_cd[(c, r)] = 0.0",
     "arsenal_goes_on_cooldown"),
    # 第十六轮：打击停顿与击杀扩散环。
    # 停顿是"反馈"不是"判定"：变异掉它不会崩，只会让击杀失去重量感。
    ("击杀不触发停顿（打中敌人毫无反馈）",
     "combat.py",
     "            self._request_hit_stop(HIT_STOP_KILL)",
     "            self._request_hit_stop(0)",
     "kill_triggers_hit_stop"),
    ("扩散环不生成（击杀只剩爆炸没有扩散）",
     "combat.py",
     '        self.rings.append({"x": x, "y": y, "life": KILL_RING_TIME,',
     '        self.rings.append({"x": x, "y": y, "life": 0.0,',
     "kill_spawns_ring"),
    ("停顿期间世界不减速（停顿形同虚设）",
     "tank.py",
     "            dt = dt * HIT_STOP_SCALE",
     "            dt = dt * 1.0",
     "does_not_freeze_world_completely"),
    ("停顿不衰减（卡住不归零，变成永久冻结）",
     "tank.py",
     "            self.hit_stop = max(0.0, self.hit_stop - dt)",
     "            self.hit_stop = max(1.0, self.hit_stop - dt)",
     "hit_stop_times_out"),
    # 第十六轮补的渲染测试：数据进了列表但没画出来，只断言列表长度的测试抓不到。
    ("扩散环进了列表但没画到屏幕上",
     "render.py",
     "        for rg in self.rings:",
     "        for rg in []:",
     "actually_rendered"),
    # 第十八轮：退出丢进度 / 续关不扣命 / 失焦不暂停 / HUD 截断敌军数。
    ("中途退出不写续关进度（整局凭空消失）",
     "tank.py",
     "        try:\n            # 中途退出也该算进最高纪录：这一局打出来的分是真的，",
     "        try:\n            return\n            # 中途退出也该算进最高纪录：这一局打出来的分是真的，",
     "quit_writes_resume_progress"),
    ("续关不扣命（可以无限续关刷进度）",
     "tank.py",
     "        self.lives = max(1, r[\"lives\"] - RESUME_LIFE_COST)",
     "        self.lives = max(1, r[\"lives\"])",
     "resume_restores_state_and_costs_one_life"),
    ("开新局不作废续关记录（菜单永远提示按 C 继续）",
     "tank.py",
     "        self.resume = None\n        self._carry_weapon = 0",
     "        self._carry_weapon = 0",
     "resume_is_dropped_after_starting_new_game"),
    ("失去焦点不自动暂停（回来时基地已经没了）",
     "tank.py",
     "                if self.state == \"playing\" and not self.paused:",
     "                if False:",
     "focus_lost_auto_pauses"),
    ("剩余敌军超过 12 时直接截断（HUD 少报敌军数）",
     "hud.py",
     "        if left <= 12:",
     "        if True:",
     "hud_enemy_count_is_not_truncated"),
    ("全屏切换时改渲染分辨率（像素风被拉伸变糊）",
     "tank.py",
     "            self.screen = pygame.display.set_mode(\n                (WIN_W, WIN_H), self._display_flags(self.fullscreen))",
     "            self.screen = pygame.display.set_mode(\n                (WIN_W * 2, WIN_H * 2), self._display_flags(self.fullscreen))",
     "fullscreen_toggle_keeps_logical_resolution"),
    ("窗口标志漏掉 SCALED（拉大窗口时像素画被重排而不是缩放）",
     "tank.py",
     "        return pygame.SCALED | pygame.RESIZABLE",
     "        return pygame.RESIZABLE",
     "display_flags_use_scaled"),
    ("Boss 血条标题不写形态名（只能靠颜色猜是哪种 Boss）",
     "hud.py",
     '        form_name = BOSS_FORM_LABEL.get(getattr(b, "form", "cannon"), "")',
     '        form_name = ""',
     "boss_bar_shows_form_name"),
    # 第十八轮补：基线字体必须与环境无关。
    # 2026-12-04 的 CI 就是被这个挡住——runner 没有中文字体，
    # 同一段文字画出不同像素，像素指纹随机器变化。
    ("基线不再固定字体（CI 上没有中文字体，像素哈希必然不同）",
     "baseline.py",
     'os.environ.setdefault("TANK_FIXED_FONT", "1")',
     'os.environ.setdefault("TANK_FIXED_FONT", "0")',
     "baseline_uses_environment_independent_font or fixed_font_flag_parsing"),
    ("固定字体模式失效（仍然优先用系统字体）",
     "resources.py",
     "    if _FIXED_FONT:\n        return pygame.font.Font(None, size + 4)",
     "    if False:\n        return pygame.font.Font(None, size + 4)",
     "fixed_font_renders_identically"),
    ("固定字体开关把 '0' 也当真（关不掉，CI 上照样漂移）",
     "resources.py",
     '_FIXED_FONT = os.environ.get("TANK_FIXED_FONT", "") not in ("", "0")',
     '_FIXED_FONT = bool(os.environ.get("TANK_FIXED_FONT"))',
     "fixed_font_flag_parsing"),
]


def purge_pycache():
    """清掉 __pycache__。

    变异是把源码改成另一个**等长**的字符串（例如 CHANNELS = 16 -> CHANNELS = 8），
    而 CPython 判断 .pyc 是否过期只看「源文件 mtime（整秒）+ 字节数」。
    如果上一轮 pytest 刚写过 pyc，变异又发生在同一秒内、长度又没变，
    解释器就认为缓存有效、直接加载旧字节码 —— 变异等于没生效，测试自然抓不到。
    这个坑真实踩过一次：run_tests.bat 里 mixer 那条变异报「漏掉」，
    单独跑 mutate_test.py 却能抓到，差别就是前面那一步 pytest 留下的缓存。
    """
    for base, dirs, _files in os.walk(ROOT):
        if "__pycache__" in dirs:
            shutil.rmtree(os.path.join(base, "__pycache__"), ignore_errors=True)
            dirs.remove("__pycache__")


def run_pytest(expr):
    purge_pycache()
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("SDL_AUDIODRIVER", "dummy")
    cmd = [sys.executable, "-m", "pytest", "tests", "-q", "-k", expr]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    originals = {}   # path -> 原始内容
    baks = {}        # path -> 备份文件
    results = []
    try:
        for desc, fname, old, new, expr in MUTATIONS:
            path = os.path.join(ROOT, fname)
            if path not in originals:
                bak = path + ".mutbak"
                shutil.copy2(path, bak)
                baks[path] = bak
                originals[path] = open(path, encoding="utf-8").read()
            src = originals[path]
            if old not in src:
                results.append((desc, "SKIP", "锚点未找到（%s）" % fname))
                continue
            with open(path, "w", encoding="utf-8") as f:
                f.write(src.replace(old, new, 1))
            code, out = run_pytest(expr)
            status = "MISSED" if code == 0 else "KILLED"
            tail = [ln for ln in out.strip().splitlines() if ln.strip()][-1][:90]
            results.append((desc, status, tail))
            with open(path, "w", encoding="utf-8") as f:
                f.write(src)
    finally:
        for path, bak in baks.items():
            shutil.copy2(bak, path)
            os.remove(bak)

    print("\n=== 变异测试结果 ===")
    killed = 0
    for desc, status, tail in results:
        mark = {"KILLED": "[抓到]", "MISSED": "[漏掉]", "SKIP": "[跳过]"}[status]
        print("%-8s %s" % (mark, desc))
        if status == "KILLED":
            killed += 1
    print("\n有效性：%d/%d 个变异被测试抓住" % (killed, len(results)))
    return 0 if killed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())