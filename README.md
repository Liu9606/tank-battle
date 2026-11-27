# 坦克大战 Tank Battle

纯 Python + pygame-ce 实现的经典坦克大战，程序化绘制全部美术、程序化合成全部音效，无任何外部素材依赖。

## 直接玩

双击 `dist\坦克大战.exe` 即可。单文件、免安装、无需 Python 环境。

## 操作

| 按键 | 功能 |
|---|---|
| 方向键 / WASD | 移动 |
| 空格 / J | 开火 |
| P | 暂停 |
| R | 重开 |
| Esc | 退出 |

## 规则

- 3 条命起步，基地（底部盾牌）被摧毁即游戏结束
- 每关敌军数量 = `6 + 关卡序号 * 2`（Boss 关减半），全部击毁即过关
- **10 张地图**，通关后循环并继续提升难度
- 砖块可打穿；**钢块需要二级武器才能打碎**（每块 +50 分）
- **草丛**既遮挡视野也影响 AI：躲在草里且距离敌人超过 3 格（96px）时，敌人锁不定你；但在草里开火会暴露 1.2 秒
- **水面**阻挡坦克但子弹可以飞过（可以隔河对射）
- **冰面**（浅蓝斜纹）移速 ×1.35，且松开方向键后会**继续滑行一段**，滑出冰面或撞墙才停
- 击杀得分：普通 100 / 快速 200 / 重装 300 / 狙击 250 / 自爆 180 / Boss 2000

## 敌人类型

| 类型 | 颜色 | 血量 | 特点 |
|---|---|---|---|
| 普通 normal | 灰白 | 1 | 标准移速与射速 |
| 快速 fast | 浅蓝 | 1 | 移速 2.6，最难追 |
| 重装 heavy | 红 | 3 | 慢但耐打 |
| 狙击 sniper | 紫 | 1 | 站定蓄力 0.55 秒后打一发高速弹（speed 12，肉眼几乎躲不掉） |
| 自爆 bomber | 橙 | 2 | 高速直冲，贴近玩家或基地后引信 1.1 秒自爆，清空周围 9 格砖块 |
| Boss boss | 玫红 | 24 | 每 5 关出现，两种形态交替，三阶段递增 |

出兵概率按关卡分档，狙击手从第 4 关开始出现（约 13~15%），自爆兵从第 2 关开始（约 11%）。

## 地形

| 地块 | 挡坦克 | 挡子弹 | 说明 |
|---|---|---|---|
| 砖块 `#` | 是 | 是 | 可打穿；二级武器也打装甲，但砖块一级就能打 |
| 钢块 `@` | 是 | 是 | 只有二级武器（`weapon == 2`）的玩家子弹能打碎，每块 +50 分 |
| 草丛 `G` | 否 | 否 | 遮挡视野，并影响 AI 锁定（见下） |
| 水面 `~` | 是 | **否** | 可以隔河对射，BFS 不穿越 |
| 冰面 `=` | 否 | 否 | 移速 ×1.35，松开方向键后继续滑行 |
| 基地 `B` | 是 | — | 被子弹命中即失败 |

草丛对 AI 的影响限制在三条上，否则敌人在草丛图上会彻底失灵：只在**距离超过 96px（约 3 格）**时才算隐藏，贴脸照样被发现；在草里**开火会暴露 1.2 秒**（枪口火光）；隐藏只影响「锁定玩家」这一个分支，敌人仍会照常去推基地。这样草丛从纯装饰变成了「可以埋伏，但不能无限蹲」的战术地形。

## Boss 战

每 5 关（第 5、10、15… 关）为 Boss 关，杂兵数量减半。Boss 从地图顶部中央 `(6,0)` 进场，进场有 1 秒护盾，血量 24，按血量比例分三阶段（`>0.66` / `>0.33` / 其余），阶段越高射速越快、弹幕越密。血条显示在 HUD 面板内（不在场地上，避免遮挡 Boss 本体），标题带形态名（「BOSS 冲撞型 阶段 2」），击破得 2000 分并必掉一个道具。

Boss 有两种形态，**按关卡交替出场**，外观也不同：

| 关卡 | 形态 | 外观 | 攻击方式 |
|---|---|---|---|
| 第 5 关（第 1 个） | 炮击型 `cannon` | 橙金描边、**双联重炮**、炮塔后方供弹机 | 阶段 1 单发 / 阶段 2 双发并列 / 阶段 3 三发扇形 |
| 第 10 关（第 2 个） | 冲撞型 `charger` | 猩红描边、车头**楔形撞角**、蓄力时前方白色警示带 | 蓄力预警 0.55 秒后朝玩家方向高速突进（速度 ×3.2），命中无护盾玩家直接判死；阶段 3 蓄力更短、冲撞间隔缩短 40% |
| 第 15 关 | 回到炮击型 | 如此循环 | |

冲撞型的突进与炮击是互斥的：冷却期打单发炮，冷却结束进入突进，突进结束后重新冷却。所以它比炮击型更逼玩家走位，而不是更肉。

## 连杀 Combo

3 秒内连续击杀会累积 Combo，得分倍率为 `1 + (combo - 1) × 0.2`，最高 ×2。Combo ≥ 2 时 HUD 出现「连杀 xN」与倒计时进度条，同时场上飘出 `COMBO xN` 字样。

## 道具系统

敌人有概率掉落道具（普通 10% / 快速 13% / 重装 30% / 狙击 28% / 自爆 20% / Boss 100%），存活 14 秒，最后 3 秒闪烁提示。

| 图标 | 名称 | 效果 |
|---|---|---|
| 蓝底圆环 | 护盾 | 8 秒无敌 |
| 绿底竖条 | 加速 | 12 秒移速 ×1.55 |
| 黄底五角星 | 强化 | 武器升 1 级 |
| 红底圆球 | 炸弹 | 立即炸掉场上全部敌人 |
| 粉底十字 | 加命 | 生命 +1（上限 9） |

## 武器等级

| 等级 | 效果 | 视觉 |
|---|---|---|
| 0 | 单发 | 标准炮管 |
| 1 | 双发并列 | 炮塔两侧出现亮点 |
| 2 | 双发 + 击穿钢块 | 炮管加橙色描边 |

捡「强化」升级，死亡掉一级，过关保留。

## 存档

最高分、最高关卡、累计击杀、游玩局数保存在 exe 同目录的 `save.json`（不可写时退回 `~/坦克大战存档/save.json`）。

```json
{
  "best": 3500,
  "best_level": 3,
  "total_kills": 32,
  "runs": 2
}
```

## 项目结构

```
tank-battle/
├── tank.py              入口：Game 主状态机 / 事件 / 主循环（约 456 行）
├── config.py            常量：尺寸 / 地块类型 / 调色板 / 敌人表 / 道具 / 武器
├── levels.py            10 张关卡地图 + 字符映射 + 格子坐标换算
├── resources.py         字体加载、程序合成音效、存档读写、窗口图标
├── entities.py          Tank / Bullet / Powerup 数据类
├── physics.py           碰撞、移动、对顶让行、卡位救援、开火
├── spawner.py           玩家重生、敌人出场选点、出口被堵强清场
├── ai.py                BFS 寻路、目标选择、狙击 / 自爆 / Boss 行为
├── combat.py            子弹命中、击杀结算、道具掉落、粒子
├── render.py            场地绘制（背景 / 地块 / 道具 / 坦克 / 粒子 / 飘字）
├── hud.py               右侧信息栏 / Boss 血条 / 连杀条 / 标题与结束界面
├── autopilot.py         TANK_AUTO 自检机器人（不参与正式玩法）
├── tank.spec            PyInstaller 打包配置
├── build.bat            一键打包脚本
├── make_icon.py         程序化生成 icon.ico
├── validate_levels.py   关卡地图校验（尺寸/基地/出生点/连通性/水域割裂）
├── baseline.py          行为基线快照（重构前后逐帧比对逻辑 + 像素哈希）
├── analyze_structure.py 列出各类/函数起止行与行数（评估拆分工作量）
├── tests/test_core.py   pytest 回归测试（83 条）
├── mutate_test.py       变异测试（15 条，验证回归测试本身有效）
├── run_tests.bat        一键跑完校验 + pytest + 变异测试
├── smoke_all.py         十关冒烟（每关 600 帧，CI 里跑）
├── pytest.ini           pytest 配置
├── .github/workflows/ci.yml  GitHub Actions：4 平台矩阵跑全套检查
├── config.py            常量 + **全部平衡参数**（改数值只动这个文件）
├── LICENSE              MIT
├── CHANGELOG.md         逐轮变更记录
├── diag_stuck.py        卡位诊断（敌人卡死 + 道具不可达）
├── diag_powerup.py      道具掉落点诊断（格心对齐 + 可达性）
├── diag_spawn.py        出兵堵路诊断（三级强清场验证）
├── probe_boss.py        Boss 战验收（三阶段 + 血条 + 击杀）
├── probe_kinds.py       出兵类型分布探针
├── grab.py              真实窗口截图（DPI 感知 + DwmGetWindowAttribute）
├── requirements.txt     运行依赖
├── window_icon.png      窗口图标（打包进 exe）
├── icon.ico             exe 图标
├── save.json            运行时生成的存档
└── dist/
    └── 坦克大战.exe      最终产物
```

## 模块分层

`Game` 由六个 mixin 拼成，`tank.py` 只留状态机与主循环。依赖方向是单向的，下层不认识上层：

```
tank.py  Game(RenderMixin, AIMixin, AutopilotMixin, PhysicsMixin, SpawnMixin, CombatMixin)
   │      状态机 / 事件 / update 编排
   ├── render.py       ← hud, levels, config
   │     └── hud.py    ← levels, config（信息栏 / Boss 血条 / 覆盖层）
   ├── ai.py           ← entities, levels, config
   ├── autopilot.py    ←（纯逻辑，靠 self 上的方法）
   ├── physics.py      ← levels, config
   ├── spawner.py      ← entities, levels, config
   └── combat.py       ← entities, levels, config
                         config.py  ← 无依赖（最底层）
                         levels.py  ← config
                         entities.py ← config
                         resources.py ← 无依赖
```

`hud.py` 单独存在的理由：那一块是「一行一行往下摆」的布局代码，行高互相牵制，历史上改过三遍才不重叠（Boss 血条盖住本体 → 搬进 HUD；血条挤掉剩余敌军 → 改动态行高；剩余敌军压住底部提示 → 提示区改从底边往上排）。所有行高常量集中在一个 150 行的文件里，比埋在 300 行的场地绘制里好改。

拆分过程是纯机械搬运，八个阶段每步都用 `baseline.py check` + pytest 双向验证「行为零变化」。只有 `import` 是新写的代码。`hud.py` 这次专门做了合并回原文件的对照：把三个方法贴回 `render.py` 跑基线，结果与拆分后逐字节一致。

## 从源码运行

```powershell
python -m pip install pygame-ce
python tank.py
```

## 重新打包

```powershell
.\build.bat
```

或手动：

```powershell
python make_icon.py
python -m PyInstaller --noconfirm --clean tank.spec
```

> 打包前若 exe 正在运行会报 `PermissionError`，先关闭游戏或 `Stop-Process -Name 坦克大战`。

## 关卡校验

改动地图后先跑校验，避免出生点被堵或区域不连通：

```powershell
python validate_levels.py
```

会检查每张图的行列数、基地位置、玩家/敌人出生点是否为空、以及按「砖块可打穿、水钢不可渡」判定的连通性；新增水域割裂地图检查（可达格低于 55% 判失败）。输出形如：

```
关卡  5 [OK] 砖=49 钢= 7 草=18 水= 0 冰=10 空= 84
...
水格合计 10，冰格合计 10
结果: 全部通过
```

## 回归测试

```powershell
python -m pytest          # 83 条，约 12 秒
python mutate_test.py     # 变异测试，验证这些测试真的能抓 bug
run_tests.bat             # 一键跑完：关卡校验 → pytest → 变异测试
```

测试不是按「覆盖率」写的，每条都锁定一个**曾经真实出现过的问题**或一条**结构性约束**。

| 分组 | 覆盖内容 | 对应历史问题 |
|---|---|---|
| 关卡数据 | 10 张图行列数、字符合法、基地位置、出生点不被占、全图连通 | 第 4/6/7/10 关出生点被堵、区域割裂 |
| 地块三层分类 | 水挡车不挡子弹、砖挡子弹不挡 BFS、钢三者全挡 | 加水时若沿用单一 SOLID，会出现坦克开进河 / 子弹打不过河 |
| set_dir 对齐 | 转向吸附格子中线、目标格被占时不硬吸 | 敌人绕过 set_dir 直接赋值 dir，在 1 格通道必然卡死 |
| BFS | 绕开钢块、穿砖块、无路返回空 | 砖块被当成硬阻挡会让敌人「不会进攻」 |
| 出兵 | 狙击手在高关卡必须出现、第 1 关不出重装、各关出兵总数 | 嵌套 elif 里 heavy 阈值盖住 sniper 阈值，`sniper_shots` 恒为 0 |
| 狙击兵 | 引信锁存（对不上轴也要继续蓄力）、子弹高速 | 蓄力被「必须持续对轴」衰减打断，一发都打不出 |
| 自爆兵 | 贴脸点引信、爆炸清砖、被击毁提前引爆不递归 | 提前引爆时若再调 kill_tank 会无限递归 |
| Boss | 每 5 关出场、血量、三阶段推进、击杀计分 | — |
| Combo | 倍率递增、超时清零 | — |
| 卡位兜底 | 让行（含重装不让）、硬救援、三出口全堵仍能出兵 | 两车对顶死锁、`pending_spawns` 卡在 91 永不出兵 |
| 道具 | 落点对齐格心、站在格上真能捡到、五种效果 | `Powerup(t.x+2, t.y+2)` 落在半格，玩家擦边捡不到 |
| 武器 | 二级破钢、零级不破钢、死亡掉一级 | — |
| 状态机 | 过关倒计时不被暂停判定吞掉、基地被毁结束 | 倒计时写在 `if paused: return` 之后，过关界面卡死 |
| 长跑 | 10 关各跑 600 帧不崩、10 关各跑 900 帧兜底计数为 0 | — |

### 变异测试

`mutate_test.py` 会故意把源码改成「错误但语法合法」的版本，跑对应测试，期望**至少一个测试失败**。如果改坏了测试还全绿，说明这条测试是假保护。

当前结果：**15/15 个变异全部被抓住**。

```
[抓到] 水混进 BULLET_BLOCK          2 failed
[抓到] 去掉 set_dir 的格子对齐       1 failed
[抓到] 砖块变成 HARD                 2 failed
[抓到] 狙击手阈值被 heavy 盖住       1 failed
[抓到] 狙击引信改回衰减式            1 failed
[抓到] 自爆兵爆炸不再清砖            1 failed
[抓到] Boss 血量砍到 4               1 failed
[抓到] 连杀倍率取消                  1 failed
[抓到] 让行逻辑关掉                  1 failed
[抓到] 道具落点回到半格              1 failed
[抓到] 二级武器不再破钢块            1 failed
[抓到] 道具炸弹不再清场              1 failed
```

> 变异测试的价值在于「测试也会骗人」。第一版 `test_sniper_charge_latches_and_fires` 里我把玩家放在狙击兵正下方（同列），于是「对轴」条件天然成立，把引信改回衰减式测试照样过——改法是让玩家挪到别的列，并先断言 `not _aims_at_target()`，变异才被抓到。

## 行为基线（重构用）

改代码结构、但要求「行为绝对不变」时用它。83 条 pytest 只能证明「测过的还测得过」，抓不到没测到的角落；基线跑的是**逐帧全量状态 + 像素双哈希**。

```powershell
python baseline.py save     # 改动前存基线
# ... 动代码 ...
python baseline.py check    # 不一致直接退出码 1，并指出是逻辑还是像素变了
```

5 个场景（种子/关卡/帧数）：`(101,L1) (202,L3) (303,L5) (404,L9) (505,L10)`，各 900 帧，含 Boss 关与密林关。每条记录三层指纹：

| 层 | 内容 | 能抓什么 |
|---|---|---|
| 逻辑轨迹 | 每帧编码分数/生命/出兵余量/连杀/坦克坐标血量护盾/子弹/道具/整张地图 → SHA256 | 任何玩法行为变化 |
| 渲染像素 | 每 60 帧抓一次 `screen` 像素 → SHA256 | 只改绘制、不改逻辑的改动 |
| 统计概要 | score / dropped / bfs / stuck / combo / boss / sniper / bomber | 定位是哪一类量变了 |

输出形如：

```
seed101_L0     逻辑=30a9cd984eeb 像素=0374a519ba92 score=680 dropped=0 sniper=0 boss=0
...
[一致] 5 个场景：逻辑轨迹 + 渲染像素全部匹配
```

两个已知陷阱（都真的踩过）：

- 坦克排序键不能用 `id()`，跨进程不固定 → 用 `(kind, round(x,2), round(y,2))`
- 基线会受 `save.json` 影响：`Game()` 构造时读存档，HUD 会画「最高分」→ 跑长跑就改写存档、像素哈希跟着漂。所以 `run_scenario` 里构造后立刻把 `best/best_level/total_kills/runs` 归零

## 自检（开发用）

游戏内置无头自检与环境变量开关，用于回归验证：

```powershell
$env:SDL_VIDEODRIVER='dummy'; $env:SDL_AUDIODRIVER='dummy'
$env:TANK_GOD='1'          # 玩家常驻护盾，方便长跑
$env:TANK_SMOKE='20000'    # 无头跑 20000 帧后输出状态并退出
$env:TANK_LEVEL='9'        # 可选，直接从第 9 关开始（逐关验收地图）
python tank.py
```

输出形如：

```
[SMOKE] frames=16000 state=playing level=5 score=7700 lives=4 tanks=5 bullets=1 enemies_left=2 reason='第 5 关'
[TELEMETRY] dropped=8 picked=4 by_kind={'shield': 1, 'life': 1, 'bomb': 1, 'star': 1} bfs=3288 steel_breaks=0 weapon=1 kills=55 best=1500 stuck_events=0 unsticks=0 spawn_forced=0
```

`[TELEMETRY]` 逐项含义：道具掉落数、拾取数、按类型分布、BFS 调用次数、钢块击破数、当前武器等级、累计击杀、历史最高分，以及三个**兜底机制计数**——卡位判定次数、硬救援次数、强清场出兵次数；末段三项为本轮新增战斗统计：`max_combo` 最高连杀、`boss` Boss 击杀数、`sniper_shots` 狙击弹发射数、`bomber_expl` 自爆次数。正常情况下兜底三项应恒为 0；一旦长期不为 0，说明地图或 AI 参数有问题。

截图开关：

```powershell
$env:TANK_SHOT='shots'; $env:TANK_SHOT_FRAMES='1,300,1800'
```

逐关验收（10 张地图各自能否正常加载运行）：

```powershell
foreach ($i in 1..10) {
  $env:TANK_LEVEL = "$i"; $env:TANK_SMOKE='2500'; $env:TANK_GOD='1'
  python tank.py
}
```

## 卡位诊断脚本

三个独立脚本，都不改游戏源码，直接 import tank 后构造场景或逐帧采样：

| 脚本 | 用法 | 检查什么 |
|---|---|---|
| `diag_stuck.py` | `python diag_stuck.py 5000` | 逐关跑，检测「敌人连续 2 秒不动」与「道具存活 6 秒仍不可达」，命中时打印现场格子图 |
| `diag_powerup.py` | `python diag_powerup.py 8000` | 拦截 `maybe_drop`，记录每次掉落坐标、所在格、是否落在格心、玩家 BFS 能否到达 |
| `diag_spawn.py` | `python diag_spawn.py` | 人为把三个敌人出口堵死（砖块 / 友军 / 恒堵），验证出兵不会永久停摆 |

三项都通过时输出 `汇总：敌人卡死事件 0 起，道具不可达事件 0 起` 与 `全部通过：堵路不再导致关卡无法结束`。

## 防卡位的设计约束

| 约束 | 为什么 |
|---|---|
| 敌人转向只能走 `set_dir()` | 它负责格子对齐；直接赋 `t.dir` 会让坦克漂离通道中线，1 格宽通道里必卡 |
| `pick_dir` 兜底分支必须同时查地块**和**别的坦克 | 只查地块时两车对顶会互相认为"能走"，永久互顶 |
| 道具落点必须对齐格心且玩家可达 | 原始坐标 +2 偏移会落在半格，玩家擦边撞不上 |
| 出兵失败必须有兜底 | 三个出口全占时 `return False` 会让 `pending_spawns` 永不归零，关卡打不完 |
| 硬救援必须带冷却（`t.rescue_cd`） | 救援失败时坦克仍然 `stuck > 1.2`，没有冷却会每帧重复计数并把 `stuck_events` 刷成假数据 |
| 道具带吸附（34px 内靠近玩家） | 视觉上 22px 的道具在 32px 格子里偏一点就捡不到，玩家会觉得"明明压上去了" |

## 实现要点

- **渲染**：全部图形由 `pygame.draw` 程序绘制——砖块逐行错缝、钢块四边高光、坦克履带条纹 + 炮塔 + 炮管、护盾旋转环、爆炸粒子、得分飘字、道具图标。无一张贴图。
- **音效**：`numpy` 实时合成方波/噪声，做包络与低通滤波（用 `np.convolve` 向量化，避免 Python 循环拖慢帧率），失败时静默降级不崩溃。
- **碰撞**：坦克走格子对齐（`ALIGN` 偏移），子弹按 `dt` 分步推进避免高速穿透。
- **敌人 AI**：BFS 寻路 + 加权目标选择。目标按「追玩家 0.78 / 冲基地 0.06 + 关卡加成」加权，且缓存 1.2 秒避免路径抖动；BFS 把砖块视为可通行（能打穿），钢块、水面与基地为硬阻挡；正前方有砖块时主动开炮开路。
- **关键约束**：敌人转向必须走 `set_dir()` 做格子对齐，直接赋值 `t.dir` 会漂离通道中线、在 1 格宽迷宫必然卡死。
- **地块分层**：`SOLID`（挡坦克，含水）、`HARD`（挡 BFS，含水钢基地）、`BULLET_BLOCK`（挡子弹，**不含水**）三者分离，所以子弹能飞过河而坦克不能。
- **状态机**：`menu` / `playing` / `levelclear` / `gameover`，过关倒计时独立于暂停判定，避免卡死。
- **打包**：PyInstaller onefile + `console=False`，`excludes` 剔除 tkinter/unittest/pydoc 等；**不可排除 `difflib`**，否则 `pygame.font` 在打包后不可用。

## 已修复的设计陷阱（本轮踩到的）

| 陷阱 | 现象 | 原因与修法 |
|---|---|---|
| 狙击手永远不出生 | 跑了 9000 帧 `sniper_shots=0` | 出兵概率写成嵌套 `elif`，高关卡 heavy 阈值涨到 0.36 盖住了 sniper 的 0.32 → 改为分等级的三档互不重叠阈值 |
| 狙击手一发打不出 | `charge` 永远归零 | 原逻辑要求"持续对轴才累加、否则衰减"，而敌人一直在移动 → 改为引信锁存：一旦开始蓄力就必打到 0.55 |
| Boss 血条盖住 Boss | 进场瞬间看不见本体 | 原本画在场地顶部 `(ox+40, oy+10)`，正好压在从 `(6,0)` 进场的 Boss 上 → 移进 HUD 面板 |
| HUD 内容重叠 | 剩余敌军盖住底部操作提示 | 固定行高累加会超出 → 改为按实际行数推进 + 底部提示从底边往上独立排布 |
| 渲染层读了不存在的字段 | `AttributeError: 'Tank' object has no attribute 'dash_timer'` | `_draw_boss_form` 直接读 `t.dash_timer` 判断蓄力，而该字段只在 `_spawn_boss()` 里赋值，直接 `Tank(..., "boss")` 就炸 → 把 `dash_timer` / `dash_cd` 移进 `Tank.__init__` |

## 已知限制

- 音效为极简合成音，非原版音色
- 敌人寻路为单目标 BFS，不做多坦克协同，偶尔仍会同向拥堵（已由 `_yield_dir` 让行缓解，但不会彻底消除）
- 草丛遮挡只影响「远距离是否锁定玩家」，不阻挡子弹，也不影响子弹判定
- 极端堵路时（三个出口全被封）出兵会退化为全图随机空格，位置不固定
- Boss 两种形态只换描边颜色与车头形状（双联炮管 / 楔形撞角），没有换贴图

## 调平衡

所有可调数值都在 `config.py` 的「平衡参数」一节，按功能分了七组（每关敌人数量 / 出兵节奏 / 敌人开火 / 子弹 / 特殊敌人 / Boss / 地形 / 玩家 / 卡位兜底），每行都带注释说明含义。改完跑一遍：

```powershell
python validate_levels.py     # 关卡数据没被改坏
python -m pytest -q           # 逻辑没被改坏
python baseline.py check      # 行为轨迹是否符合预期（改了数值就会报不一致，属于正常）
```

如果改数值是**有意**的，用 `python baseline.py save` 重存基线；如果是无意的，`check` 会直接告诉你哪个场景漂了。

## 持续集成

`.github/workflows/ci.yml` 在 ubuntu 与 windows 上各跑 Python 3.10 / 3.12，共四个组合：

| 步骤 | 作用 |
|---|---|
| `validate_levels.py` | 10 张地图尺寸、基地位置、出生点、连通性、水域割裂 |
| `pytest -q` | 83 条回归测试 |
| `mutate_test.py` | 15 条变异，确认测试真能抓错 |
| 还原检查 | `git status --porcelain` 确认变异测试没留下脏改动 |
| `baseline.py check` | 行为指纹比对（仅 ubuntu + 3.12，像素哈希对 SDL 版本敏感） |
| `smoke_all.py` | 十关各跑 600 帧，卡位事件不得失控 |

CI 的关键前提是两个环境变量必须在 `import pygame` 之前生效：`SDL_VIDEODRIVER=dummy` 与 `SDL_AUDIODRIVER=dummy`，否则无显示器的 runner 上 `pygame.init()` 会失败。它们写在 workflow 的 `env:` 里，作用于整个 job。
