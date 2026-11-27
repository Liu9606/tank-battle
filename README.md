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
- 每关敌军数量 = `6 + 关卡序号 * 2`，全部击毁即过关
- **10 张地图**，通关后循环并继续提升难度
- 敌人三种：普通（白，1 发）、快速（浅蓝，移速 2.6）、重装（红，3 发）
- 砖块可打穿；**钢块需要二级武器才能打碎**（每块 +50 分）
- 草丛可隐身，坦克开进去会被遮住
- 击杀得分：普通 100 / 快速 200 / 重装 300

## 道具系统

敌人有概率掉落道具（普通 10% / 快速 13% / 重装 30%），存活 14 秒，最后 3 秒闪烁提示。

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
├── tank.py              游戏全部逻辑（单文件）
├── tank.spec            PyInstaller 打包配置
├── build.bat            一键打包脚本
├── make_icon.py         程序化生成 icon.ico
├── validate_levels.py   关卡地图校验（尺寸/基地/出生点/连通性）
├── window_icon.png      窗口图标（打包进 exe）
├── icon.ico             exe 图标
├── save.json            运行时生成的存档
└── dist/
    └── 坦克大战.exe      最终产物
```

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

会检查每张图的行列数、基地位置、玩家/敌人出生点是否为空、以及按「砖块可打穿」判定的连通性。输出形如：

```
关卡 1 [OK] 砖=45 钢= 0 草= 0 空=123
...
结果: 全部通过
```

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

`[TELEMETRY]` 逐项含义：道具掉落数、拾取数、按类型分布、BFS 调用次数、钢块击破数、当前武器等级、累计击杀、历史最高分，以及三个**兜底机制计数**——卡位判定次数、硬救援次数、强清场出兵次数。正常情况下这三项应恒为 0；一旦长期不为 0，说明地图或 AI 参数有问题。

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
- **敌人 AI**：BFS 寻路 + 加权目标选择。目标按「追玩家 0.78 / 冲基地 0.06 + 关卡加成」加权，且缓存 1.2 秒避免路径抖动；BFS 把砖块视为可通行（能打穿），钢块与基地为硬阻挡；正前方有砖块时主动开炮开路。
- **关键约束**：敌人转向必须走 `set_dir()` 做格子对齐，直接赋值 `t.dir` 会漂离通道中线、在 1 格宽迷宫必然卡死。
- **状态机**：`menu` / `playing` / `levelclear` / `gameover`，过关倒计时独立于暂停判定，避免卡死。
- **打包**：PyInstaller onefile + `console=False`，`excludes` 剔除 tkinter/unittest/pydoc 等；**不可排除 `difflib`**，否则 `pygame.font` 在打包后不可用。

## 已知限制

- 音效为极简合成音，非原版音色
- 敌人寻路为单目标 BFS，不做多坦克协同，偶尔仍会同向拥堵（已由 `_yield_dir` 让行缓解，但不会彻底消除）
- 草丛只做视觉遮挡，不改变 AI 判定
- 极端堵路时（三个出口全被封）出兵会退化为全图随机空格，位置不固定
