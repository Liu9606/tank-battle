# 变更日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循语义化版本。

---

## [未发布]

### 修复（第十八轮补：CI 上的字体依赖）

- **GitHub Actions 从未通过，原因是测试与基线都依赖系统中文字体。** runner 上没有 SimHei / 微软雅黑：
  - 	est_boss_bar_shows_form_name 断言「两种形态的血条像素不同」，无中文字体时两者都变成同一个缺字方块，必然相等。改为用 spy 字体捕获渲染文本，断言标题里含 BOSS_FORM_LABEL[form] 与「阶段」。顺带发现 pygame.font.Font.render 是只读属性，不能 monkeypatch，必须替换整个 font 对象。
  - aseline.py 的**像素指纹**同样依赖字体，在 ubuntu 上必然与 Windows 上存的基线不同。新增 TANK_FIXED_FONT 环境变量，
esources.load_font 在它开启时直接返回 pygame.font.Font(None, size+4)，aseline.py 默认把它设成 1——像素指纹只反映布局与几何，不再随机器漂移。
  - 取值解析用 
ot in (", 0) 而不是 ool(...)：后者把字符串 0 当真，等于关不掉。

### 测试（第十八轮补）

- 新增 3 条：	est_baseline_uses_environment_independent_font（断言 baseline.py 默认钉字体）、	est_fixed_font_flag_parsing_treats_zero_as_off（三组取值 1 / 0 / " 的解析）、	est_fixed_font_renders_identically_regardless_of_system_fonts（同文本在「无字体 / 有 SimHei」下像素一致）。总数 177 → 180。
- 新增 4 条变异：Boss 血条不写形态名、基线不固定字体、固定字体模式失效、固定字体开关把 '0' 也当真。总数 51 → 55。
- **教训**：断言「渲染结果不同」等于断言了系统字体存在；要断言的是「代码把某个值传下去」。

### 新增（第十八轮：续关 / 窗口 / 焦点）

- **续关**：中途退出（Esc 或关窗口）会把当前关卡、分数、命、武器等级写进
  `save.json` 的 `resume_*` 字段；下次启动在菜单页按 `C` 接着打，代价是扣
  1 条命（`RESUME_LIFE_COST`）。命少于 `RESUME_MIN_LIVES` 时不写续关记录，
  否则续完就死等于白扣。开新局立即作废该记录。
- **窗口可缩放 + F11 全屏**：`set_mode` 改用 `SCALED | RESIZABLE`，内部渲染
  分辨率恒为 608×432，放大交给 SDL，像素风不会被拉伸变糊。无头（dummy 驱动）
  自动退回不带 flag 的普通窗口。
- **失焦自动暂停**：`WINDOWFOCUSLOST` 时若正在 playing 则暂停并压低 BGM；
  菜单页不受影响（那是两种不同界面）。

### 变更

- 中途退出也计入最高分 `best` / `best_level`：分是真打出来的，只是没打到死，
  不该因为退出方式不同就不记账。

### 修复（第十八轮）

- **中途退出丢整局进度**：`K_ESCAPE` 只置 `running = False`，从没调过
  `save_progress()`。实测 5000 分按 Esc 后，`save.json` 的 best 仍是上一次的 7970。
- **续关记录在构造时被自己抹掉**：`__init__` 先读 `self.resume` 后调
  `reset_game()`，而后者会把 `resume` 清成 `None`。改为 reset 之后再读。
- **HUD 少报敌军**：`hud.py` 写死 `min(left, 12)` 又不显示数字，第 15 关实际
  17 个敌人只画 12 个格子。超过 12 改为「×N」文本。
- **切窗口不暂停**：`handle_events` 只处理 `QUIT` / `KEYDOWN`，切出去回来时
  基地已被推平。
- **窗口尺寸固定不可变**：高 DPI 屏上字太小也没法全屏。

### 测试

- pytest 163 → **177 条**（新增 13 条：续关写入 / 续关恢复并扣命 / 命不足
  不给续 / 开新局作废 / 5 组脏续关字段 / 失焦暂停 / 菜单页不误暂停 / F11 逻辑
  分辨率不变 / HUD 不截断）。
- 变异 44 → **51 条**，51/51 全部抓到。其中「全屏切换改渲染分辨率」第一版
  改在 dummy 分支上，测试跑在 dummy 下根本看不见——变异必须改在测试能观察
  到的路径上。

### 修复（第十七轮：自检机器人）

- 机器人朝自家基地开火：`_brick_ahead()` 只看「前方有砖」就开火，子弹打穿砖后
  继续飞进基地；水平方向（与基地同行时打侧翼敌人）同理。12 局真实跑 9 局基地被拆。
- 机器人整局不捡道具：捡道具分支排在「基地警戒」之后，而威胁列表几乎从不为空，
  永远轮不到。改为「3 格内顺手拿 / 9 格外无威胁才绕路」，星与加命放宽到 12 格。
- 机器人卡在基地左侧砖墙前不动：寻路认为砖可通行、保护逻辑又不许打砖，
  于是「要走、不放炮、人不挪」。新增 `_bot_bfs()`（基地邻格砖视为障碍）与
  `_leave_base_line()`（与基地同处一条射击线时垂直挪一格）。
- `test_autopilot_actually_uses_depot` 是假保护：补给站恰在回防必经路上，
  关掉站桩分支也能过。改为断言 `_bot_goal` 必须指向站桩格。

### 测试

- 变异条目 44 条，修好两条因机器人重构失效的锚点（「不再去补给站」「被砖墙
  挡住时不开火」），44/44 全部抓到。


### 新增（第十六轮：打击停顿与击杀反馈）
- 打击停顿（hit-stop）：击杀敌人冻结 75ms、Boss 160ms、玩家阵亡 90ms，
  通过把玩法时间缩放到 6% 实现而不是完全冻结（完全冻结像掉帧）。
- 击杀扩散环：从击杀点向外扩张的描边圆，220ms 内扩到 1.6 格并淡出。
- `HIT_STOP_MERGE` 语义：连杀时停顿取较大者不叠加，避免一波清场变慢动作。

### 修复（第十六轮）
- 扩散环的绘制代码漏写：`kill_ring()` 与 `test_kill_spawns_ring` 都通过，
  但 `render.draw()` 里没有画环的分支，环列表全程是死数据。
  补 `test_kill_ring_is_actually_rendered` 比对有环/无环两帧像素。
- 停顿衰减只在 playing 分支执行，过关界面不消耗导致跨关串味；
  衰减挪进 `_tick_clock`。

### 测试（第十六轮）
- 新增 9 条测试（163 条总数），新增 5 条变异（44 条总数）。


### 新增（第十五轮：弹药库）

- `ARSENAL = 8` 地块（紫色 H）：停 2.2 秒武器直接拉满（满级改 400 分），冷却 20 秒；偶数关专属。
- `validate_levels.py` 强制「一关一种站桩点」。
- 编辑器数字键 8 选择弹药库；`maps/` 与 `levels.py` 同步。
- 自检机器人优先弹药库（缺武器时），其次补给站。

### 变更（第十五轮）

- `physics.py`：`_tick_depot` 重构为 `_tick_station` + `_station_spec` + `_station_kind_at`，`depot_*` 全局改名 `station_*`。
- 站桩总数遥测 `depots=` 改为 `station_total=`。

### 修复（第十五轮）

- 弹药库升武器后死亡掉级未进继承链（复活应为 GRANT-1）：补 `_carry_weapon` 同步。
- `mutate_test.py` 追加脚本误删 `if __name__` guard 导致静默不跑；4 条旧锚点因重构 SKIP 后改锚。

### 测试（第十五轮）

- 新增 8 条（每关有站桩点 / 一关一种 / 弹药库兑换 / 死亡继承链 / 冷却 / 满级换分）；变异 35 → 39 全抓。


### 新增（第十四轮：补给站地形）
- **补给站地块 `D`**：每关一个，开上去**站着不动** 1.5 秒换 4 秒护盾，之后该格冷却 12 秒。
  为什么要求站桩而不是路过就充：路过给护盾等于凭移动顺手拿，玩家不会为它改变路线；
  要求站桩才把「要不要冒险停 1.5 秒」变成真正的决策——尤其在敌人推基地的时候。
  移动与否用「上一帧坐标有没有变」判断而不读按键，这样冰面惯性滑过去也算移动。
- 地块分层再加一层：`DEPOT` 不在 `SOLID`（要能开上去）、不在 `BULLET_BLOCK`（子弹飞过）、
  也不在 `HARD`（BFS 可穿行），三者关系见 README「地形」表。
- 编辑器、`validate_levels.py`、`maps/level_01..15.txt` 全部支持 `D`，校验会检查
  「补给站玩家够不够得着」。
- HUD 不加补给站信息，进度直接画在地块上（见下条修复）。

### 修复（第十四轮）
- **补给站进度条被自己挡住**：原本从格子底部往上长，但坦克 26px 盖住 32px 格子的中间，
  站上去只看得到黄框、看不到充到几成（截图实锤）。改画在格子顶边 3px 的横条上，
  位于车体上沿之外，任何朝向都不会被挡。
- **自检机器人从不去补给站**：`depots=0`，机制等于没被测到。补给站分支原本排在
  「主动清场」之后，而场上几乎永远有敌人，那条分支永远轮不到。提到清场之前在排查
  过程中又挖出两层原因：v1 放清场之后永远轮不到；v2 放到最前面仍 `depots=0`，因为
  **`_bot_goto` 只在「场上有敌人」时才开路**，没有敌人时机器人走到砖墙前就一动不动
  （这个 bug 从第一轮就存在，之前机器人永远有敌人可追，从没暴露）。修掉开路条件后
  才真正走通。试过再加「锁定 3 秒不改主意」，结果机器人被钉在去补给站的路上，
  第 3 关基地就被拆（score 9700 → 2760），已回退。
- **机器人开销路的条件写错了层级**：开路判断写在调用方的 `if enemies and ...` 下面，
  导致「无敌人 → 不开路」这个荒谬组合。移到 `_bot_goto` 内部独立判断。
- **`depot_used` 每关归零导致遥测看不出整局用量**：加 `depot_total` 整局累计并在
  `[TELEMETRY]` 里输出；实测一局 24000 帧能用到 10 次。
- **load_level 拆成三段**：`load_level` → `_load_grid` + `_reset_level_state`，
  `_tick_world` → `_tick_spawner` / `_tick_respawn` / `_tick_level_done`。
  纯搬代码，行为零变化（基线五个场景逻辑 + 像素全匹配）。理由：`_reset_level_state`
  里全是「进关必须归零」的字段，历史上漏过 `_keep_weapon` 与 `depot_cd`，
  挤在一个方法里没法逐个审视。

### 新增（第十三轮：编辑器 + BGM + 分工验证）
- **关卡编辑器 `editor.py`**：可视化画图 + 当场校验 + 导出。数据流改成单向——
  `maps/level_NN.txt`（13 行纯字符）是源数据，`levels.py` 是产物。
  画布支持 7 种地块拖拽绘制、`N`/`P` 换关、`V` 校验、`E` 导出、`Tab` 切真实渲染预览；
  基地格 `(6,12)` 硬编码拒绝改动。校验直接复用 `validate_levels.py` 的判定，不另写一套。
- **背景音乐 `bgm.py`**：A 小调 8 小节循环，BPM=112，numpy 现场合成，每 3 关升 1 个半音（封顶 +4）。
  不做预制 wav 的两条理由：违背「单文件 exe + 零外部资源」；固定循环 15 关听起来一模一样。
- **音效从两种波形扩到四种**：新增三角波（`(2/π)·arcsin(sin φ)`）与锯齿波，每个音头加 4ms 淡入消爆音；
  新增 `_chord()` 多音叠加。枪声改锯齿 880Hz、死亡改三角 520→90Hz 下滑、Boss 登场用增三和弦。
  破钢块与道具拾取拆出独立音色（`steel` / `pick`），此前都复用 `hit`。

### 修复（第十三轮）
- **基地寻路 100% 失败**：`probe_base_bfs.py` 遍历 15 关 × 3 出生点，以基地中心为目标的
  `_bfs_path` **45/45 全部返回空**——基地格是 `HARD`，BFS 根本到不了。后果不是崩溃，
  而是所有把基地当目标的敌人在整张图上游荡（只能靠 `pick_dir` 朝轴硬推）。
  而第十二轮刚把基地权重提到高关卡 34%，等于「每三个敌人有一个在发呆」。
  修法 `ai.py:_approach_cell()`：目标是 `HARD` 时在 radius 1/2/3 圈找最近可行走格，
  四周全是 `HARD` 时退回原目标（返回 `None` 会让 `_bfs_to(start, None)` 崩）。
  修后 0/45 空路径，平均长度 16.6 格。
- **编辑器首次导出写没了 `levels.py`**：第一版 `export_levels` 整个文件重写，
  导完 `CH2TILE` / `ENEMY_SPAWNS` / `cell_xy` 全没了，`import tank` 直接 `ImportError`。
  改为只替换 `LEVELS` 那一块（`re.search(r"^LEVELS = \[.*?^\]\n", ...)`），其余原样保留。
- **出兵强清场把常态误判成事故**：`spawn_enemy()` 原本一次找不到空位就立刻启动三级强清场
  （清砖 + 推走堵路敌人 + 全图随机落点）。第 7 关顶行是全开放走廊，敌人顺着路过出生点时
  出口被临时占住，于是每隔一会儿就凭空消毒一次，`unstick_count` 被刷成假数据
  （soak100 抓到 seed=1222、seed=2887 两轮）。改为 `spawn_enemy(force=False)`，
  常规调用返回 `False`，由调用方累积 `spawn_wait` 到 `SPAWN_WAIT_FORCE=1.5` 秒后才升级。

### 测试（第十三轮）
- 新增 16 条（第 21~23 组）：
  - 基地寻路兜底 3 条，其中 `test_bfs_reaches_cell_next_to_base` 走端到端 `_bfs_path`
    （只测 `_approach_cell` 抓不到「没接上」的回归）。
  - 编辑器 6 条，`test_editor_export_writes_parseable_levels` 断言
    `src.startswith("HEAD = 1")` 且 `rstrip().endswith("TAIL = 2")`——只有这样才能抓「整文件重写」。
  - 音效与 BGM 5 条。
  - 出兵门控 2 条（`test_spawn_waits_before_forcing`、`test_spawn_force_upgrades_after_timeout`）。
- 变异测试 26 → **31 条**，新增：基地目标不再找落脚格、导出器整文件重写、
  BGM 移调不再随关卡上升、游戏结束不停 BGM、常规出兵不再先等直接强清场。
  后两条第一版都漏抓，分别补了端到端断言与 `startswith`/`endswith` 断言。

### 新增（第十二轮：15 关 + 敌人分工）
- **关卡从 10 张扩到 15 张**。新增 5 张全部带地形组合，逼玩家用上冰面滑行、水面隔河对射和草丛埋伏：
  「冰湖」（两行连续冰面 + 中央砖块十字）、「双渠」（上下两道水渠只留中间一口）、
  「钢铁厂」（钢块与冰面交错，破墙路线比直线短）、「沼泽」（水+冰+草混排，任何直线都不通）、
  「最终要塞」（四层同心 + 钢块角封死绕行 + 两条横向冰带）。
  首版「最终要塞」第 0 行写成 `".@@...#...@@."`，把敌人出生点 `(6,0)` 用砖占住，
  被 `validate_levels.py` 拦下；改成 `".@@.......@@."` 后通过。
  现校验输出：15 关全 OK，水格合计 31、冰格合计 65。
- **敌人目标分工**：同波敌人按序号分派 `front` / `left` / `right`（2:1:1）。侧翼包抄点为目标横向偏移 ±2 格；
  包抄点不可达时自动退回正面目标，不让分工把敌人卡死。

### 修复（第十二轮）
- **基地权重难度曲线从未生效**：`_target_pos` 原写法是 `roll = random.random()`（取值 `[0,1)`）
  再累加权重，抽不到就落到列表最后一项（基地）。而两个权重之和在 0.84~1.18 之间浮动，
  于是 `[0.78 + base_w, 1.0)` 这一段全算给基地 —— **基地被选中率恒为 `1 - 0.78 = 0.22`，与关卡完全无关**。
  实测第 1 关、第 4 关、第 8 关、第 15 关都是 22%。
  改为 `roll = random.random() * total` 后实测：第 1 关 7.1%、第 2 关 12.8%、第 4 关 22.3%、
  第 8 关起封顶 33.8%。这也让游戏明显变难（冒烟 12000 帧从 `level=7 score=16630` 变成 `gameover level=5 score=8100`）。

### 测试（第十二轮）
- 新增 7 条（第 21 组「难度曲线与敌人分工」）：权重随关卡上升、抽签仍可复现、
  玩家藏草后基地权重 100%、同波分工分布、侧翼偏移量、包抄点不越界、包抄点不可达时退回正面。
  两条测试第一版写错了，值得记下来：
  - `test_role_offset_moves_target_sideways` 直接三次调用 `_role_target`，但 `_target_pos`
    每次都重新抽签（玩家 vs 基地），三次抽到不同目标，两侧偏移失去可比性 → 把 `_target_pos`
    钉成常量再断言。
  - `test_bfs_path_falls_back_when_role_cell_unreachable` 把基地当目标格，而基地本身是 `HARD`，
    BFS 永远到不了 → 让玩家站在走廊内、并钉死 `_target_pos`，同时先断言「正面目标可达」「包抄点不可达」两条前提。
- 变异测试 24 → **26 条**，新增「目标抽签不归一化（难度曲线失效）」「敌人分工全部退回正面（都挤同一条路）」。

### 修复（第十轮：覆盖层遮罩透光）
- **通关面板被钢块截断**：覆盖层遮罩 alpha 190 时透 25%，第 10 关的钢块
  (176,184,196) 变成 (45,47,50)，正好压在「十关全清 · 基地安然无恙」这一行上，
  把文案截成两段。整层遮罩提到 248（透 3%，钢块压到 (7,7,7)，与背景 (2,2,2) 分不出）。
  试过在文字区另铺一块深色小板，但那块板的边缘会在菜单页留下可见矩形，否决。
- 补 2 条按像素约束的回归测试（`test_overlay_hides_bright_tiles_behind_text`、
  `test_overlay_hides_bright_tiles_on_every_panel`）：断言「最亮地块 + 覆盖层」
  采样值 ≤ 24，不锁 alpha 数值，换实现也能约束。变异清单第 24 条把 alpha 改回 190 必须被抓。

### 新增（第九轮：体检与压力自检）
- **通关结局 `victory`**：第 10 关清空后不再回卷循环，进入独立通关面板
  （最终得分 / 最高纪录 / 按 Enter 再来一轮）。`load_level` 对索引做上下界夹紧。
- `soak100.py`：100 轮压力自检（默认每轮上限 2400 帧）。七类判据：崩溃、卡位兜底计数非零、
  关卡号/生命/武器越界、实体列表异常膨胀、未知状态、过关面板不推进、单帧超 50ms。
- 15 条 pytest（第 19 组「体检轮」）：武器掉级跨死亡、脏存档 8 种形态、
  `safe_int` 脏类型、通关不循环、HUD 关卡号不越界、炸弹不秒 Boss。
- `resources.safe_int()`：统一兜底存档字段解析，包 `TypeError/ValueError/OverflowError` 并夹上下界。

### 变更（第九轮）
- **参数外置补全**：`BOMB_BOSS_DAMAGE = 8` 进 `config.py`。
- **lint 清零**：pyflakes 真实信号 26 → 0。`tank.py` 对外公开名（`Tank`/`Bullet`/`Powerup`/
  `cell_xy`/`ENEMY_SPAWNS`/`PLAYER_SPAWN`/`save_dir`）改用 `import entities as _entities` +
  模块级赋值再导出，避免 from-import 的「imported but unused」。
- `tank.py` 657 → 598 行：删 5 个拆分后无内容的段标题，并把 ≥3 连续空行压成 1 个（去掉 38 行）。

### 修复（第九轮：五个真缺陷）
- **武器掉级失效**：`kill_tank` 只写 `_carry_weapon`（跨关用），`spawn_player` 读 `_keep_weapon`
  （本关复活用），两个变量各记一半 → 二级武器被打死复活回到 0 级。现在两个同时写，
  吃星时也同步 `_keep_weapon`。
- **第 10 关后无限循环**：`load_level` 用 `idx % len(LEVELS)` 取图但关卡号继续累加，
  HUD 显示「关卡 11 / 10」且永远打不完 → 改为最后一关清空进 `victory`。
- **脏存档导致打不开游戏**：`int(x or 0)` 只挡 `None`/`0`，`{"best": "abc"}` 抛 `ValueError`、
  `{"best": Infinity}` 抛 `OverflowError`、`{"best": {}}` 抛 `TypeError`，且这段在 `Game()`
  构造里等于双击闪退 → 统一走 `safe_int()`。
- **炸弹秒杀 Boss**：`P_BOMB` 的 `victims` 把 Boss 也算进去，抽到炸弹等于跳过整场 Boss 战
  → Boss 排除在外，只掉 `BOMB_BOSS_DAMAGE = 8` 血。
- **exe 与源码不一致**：`dist\坦克大战.exe` 比源码旧 29 分钟，第九轮改动全没进包 → 重新打包并核对时间戳。

### 修复（变异测试自身）
- 「mixer 通道数退回默认 8」这条变异在 `run_tests.bat` 里报「漏掉」，单独跑却能抓到。
  根因是 **CPython 的 pyc 失效判据只看「源文件 mtime（整秒）+ 字节数」**，而这条变异
  改的是等长字符串（`CHANNELS = 16` → `CHANNELS = 8`），前一步 pytest 刚写的 `.pyc`
  在同一秒内仍被判为有效，于是加载了旧字节码，变异等于没生效。
  修法：`mutate_test.py` 每次变异前清 `__pycache__`，并对子进程设 `PYTHONDONTWRITEBYTECODE=1`。
  修后 `run_tests.bat` 内也稳定 23/23。

### 新增（第十轮：手感与工程兜底 A–F）
- **A `--windowed` 崩溃兜底**：`console=False` 下 `sys.stdout/stderr` 是 `None`，崩溃完全静默。
  现在在 `import pygame` 之前装兜底：空流替换成 devnull，`sys.excepthook` 追加写
  `%LOCALAPPDATA%\坦克大战\crash.log`。
- **B mixer 通道 8 → 16**：`Sfx.CHANNELS=16`、`RESERVED=2`，`boom`/`die` 走两个专用轮转通道；
  `pre_init` 移到 `pygame.init()` 之前才真正生效（原位置在 init 之后，缓冲一直是默认值）。
- **C 震屏**：从逐帧 `random.uniform` 白噪声改成两路正弦叠加 + 微量噪声，`shake` 改指数衰减。
- **D 连杀音阶**：预生成 13 级方波（基频 320Hz，每级 +1 半音），`play_combo(n)` 按下标取。
- **E 结算等爆炸**：`_request_game_over()` 幂等排队 + `_tick_over_pending()` 倒计时，
  排队期间不判过关。基地被毁后先播完爆炸再弹面板。
- **F 输入缓冲**：0.12 秒的 `INPUT_BUFFER`，格点前的方向键输入不再丢失；
  冷却中按住开火键，冷却一结束立刻打出。

### 修复（第十轮：渲染层污染玩法随机流）
- A–F 落地后行为基线五个场景的**逻辑轨迹**全变。查了五个探针才定位到：`_shake_offset` 用
  模块级 `random` 取噪声，而震屏时长受 E 项影响，于是 `draw()` 消耗随机数的次数变了，
  全局随机流整体错位，敌人 AI 决策跟着全变。**画面效果在悄悄改写玩法随机流。**
- 修法：渲染层用自己的 `self._rng_render = random.Random(20260228)`。
- 补两条测试钉死这条边界：`test_draw_does_not_consume_global_random`（同种子下 draw 前后
  `getstate()` 必须相等）与 `test_draw_is_side_effect_free_for_gameplay_state`。
- 变异测试加第 23 条「震屏噪声退回全局 random」，确保这条规则不会被无意改回。

### 测试（第十轮）
- 11 条 pytest（第 17 组「打击反馈与工程兜底」）：crash.log 路径可写、无流环境不崩、
  mixer 通道数、combo 音阶单调、震屏正弦与指数衰减、震屏不是白噪声、输入缓冲记忆与过期、
  结算延迟到爆炸播完、结算排队幂等。
- 变异测试 15 → **23** 条，涵盖震屏白噪声/线性衰减、结算立即/不幂等、输入缓冲归零、
  combo 单级、mixer 通道退回、渲染偷抽全局随机。

### 新增
- **Boss 双形态**：炮击型（`cannon`）与冲撞型（`charger`）按关卡交替出场。
  冲撞型会蓄力预警后高速突进，命中无护盾玩家直接判死；阶段 3 蓄力更短、冷却更短。
- **Boss 双形态外观区分**（纯程序绘制，不引入图片资源）：炮击型为橙金描边 + 双联重炮 +
  炮塔后方供弹机；冲撞型为猩红描边 + 车头楔形撞角，蓄力时车头前方有闪动的白色警示带。
  HUD 血条标题同时带出形态名（「BOSS 冲撞型 阶段 2」）。
- **草丛影响 AI**：躲在草里且距敌超过 96px（约 3 格）时敌人锁不定玩家；
  在草里开火会暴露 1.2 秒；隐藏只影响「锁定玩家」，敌人仍会照常推基地。
- **冰面惯性滑行**：在冰面上松开方向键后坦克会继续滑行一段（`slide` 逐帧衰减），
  离开冰面或撞墙立刻停住。
- **CI 工作流**（`.github/workflows/ci.yml`）：ubuntu + windows × Python 3.10/3.12 四矩阵，
  跑关卡校验 → pytest → 变异测试 → 还原检查 → 行为基线 → 全关冒烟。
- `smoke_all.py`：全关无头冒烟，每关 600 帧，校验不崩溃且卡位事件不失控。
- `probe_boss_form.py`：脱离游戏流程直接把两种形态的 Boss 摆到同一屏渲染，用于比对外观。
- `LICENSE`（MIT）。

### 变更
- **参数外置**：难度曲线、出兵节奏、子弹速度、Boss 参数、道具效果、兵种属性表
  全部移入 `config.py`。改平衡只需动这一个文件，不用碰逻辑代码。
- **`hud.py` 拆出**：`draw_hud` / `draw_boss_bar` / `draw_overlay` 从 `render.py` 移至独立文件，
  `class RenderMixin(HudMixin)`。`render.py` 364 → 302 行。
- `update()` 拆为节拍方法：`_tick_clock` / `_tick_levelclear` / `_tick_player` /
  `_tick_tank_timers` / `_tick_enemies` / `_tick_world`，调用顺序与原实现逐行一致。
- `TANK_HP` / `TANK_SPEED` / `TANK_COOL` 从 `entities.py` 迁到 `config.py`。
- `Tank.__init__` 补齐 `reveal` / `dash_timer` / `dash_cd` 三个字段（原先只在 `_spawn_boss()` 里赋值，
  渲染层读 `dash_timer` 时直接 `Tank(..., "boss")` 会 AttributeError）。

### 测试
- 新增 11 条 pytest（Boss 双形态、冲撞命中判定、冰面滑行三条、阶段推进），共 70 条。
- 新增 13 条 pytest（Boss 形态标签覆盖、四方向渲染、血条形态名像素比对、草丛隐匿六条、
  隐藏后仍推基地），共 83 条。
- 变异测试从 12 条扩到 15 条，新增 Boss 形态交替、冲撞速度、冰面衰减三个变异。

### 修复
- 变异测试里 `Boss 血量` 与 `连杀倍率` 两条的锚点随参数外置失效，已同步更新到新位置。
- 两条「看着过了其实没测」的测试：`test_charger_boss_actually_dashes` 改为断言速度倍率
  （原先只断言 `dash_timer > 0`，删掉核心逻辑仍会绿）；`test_ice_slide_continues_after_key_release`
  补断言 `0.0 < slide < 1.0`（原先只断言位移，`slide` 归零后仍会绿）。

---

## [1.2.0] — 第六轮

### 变更
- 把 2202 行的 `tank.py` 巨类拆成 9 个模块（`config` / `levels` / `entities` /
  `resources` / `physics` / `spawner` / `ai` / `combat` / `render` / `autopilot`），
  `Game` 只留状态机与编排，**行为零变化**（`baseline.py` 逐帧哈希验证）。
- `validate_levels.py` 改为从 `levels.py` 读关卡数据；`mutate_test.py` 改为多文件定位。

### 新增
- `baseline.py`：5 场景 × 900 帧的行为基线，逐帧逻辑指纹 + 每 60 帧像素指纹。

---

## [1.1.0] — 第五轮

### 新增
- 59 条 pytest 回归网，按历史事故编目（不是按代码模块切分）。
- `mutate_test.py`：12 条变异，验证测试本身能抓住错误。
- `pytest.ini`、`run_tests.bat`。

---

## [1.0.0] — 第四轮

### 新增
- 水面 / 冰面地形，子弹可飞过水面。
- 狙击兵（蓄力预警 + 高速弹）、自爆兵（贴脸点引信 + 范围爆炸）。
- Boss 战：每 5 关一场，三阶段，血量 24。
- 连杀 Combo：3 秒窗口内连续击杀有倍率加成。
- HUD 新增 Boss 血条与连杀条。

---

## [0.3.0] — 第三轮

### 修复
- 两车对顶永久互顶：`pick_dir` 兜底分支只认地形不认车。
- 贴边顶墙：敌人 AI 接入让行与救援。
- 道具落点半格：改到对齐格心，且保证玩家可达。
- 出兵永久停摆：出口全占时三级强清场（清砖 → 推车 → 全图空格）。

### 新增
- `diag_stuck.py` / `diag_powerup.py` / `diag_spawn.py` 三个诊断脚本。
- TELEMETRY 增加 `stuck_events` / `unsticks` / `spawn_forced`。

---

## [0.2.0] — 第二轮

### 新增
- 10 张关卡、道具系统（护盾/加速/强化/炸弹/加命）、BFS 寻路、
  武器升级（双发 / 破钢块）、`save.json` 存档。

---

## [0.1.0] — 第一轮

### 新增
- 单文件 `tank.py`：3 张关卡、敌人 AI、碰撞、音效、HUD、状态机。
- PyInstaller 打包为单文件 exe，程序绘制图标。
