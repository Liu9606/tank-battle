# 变更日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循语义化版本。

---

## [未发布]

### 新增
- **Boss 双形态**：炮击型（`cannon`）与冲撞型（`charger`）按关卡交替出场。
  冲撞型会蓄力预警后高速突进，命中无护盾玩家直接判死；阶段 3 蓄力更短、冷却更短。
- **冰面惯性滑行**：在冰面上松开方向键后坦克会继续滑行一段（`slide` 逐帧衰减），
  离开冰面或撞墙立刻停住。
- **CI 工作流**（`.github/workflows/ci.yml`）：ubuntu + windows × Python 3.10/3.12 四矩阵，
  跑关卡校验 → pytest → 变异测试 → 还原检查 → 行为基线 → 十关冒烟。
- `smoke_all.py`：十关无头冒烟，每关 600 帧，校验不崩溃且卡位事件不失控。
- `LICENSE`（MIT）。

### 变更
- **参数外置**：难度曲线、出兵节奏、子弹速度、Boss 参数、道具效果、兵种属性表
  全部移入 `config.py`。改平衡只需动这一个文件，不用碰逻辑代码。
- `update()` 拆为节拍方法：`_tick_clock` / `_tick_levelclear` / `_tick_player` /
  `_tick_tank_timers` / `_tick_enemies` / `_tick_world`，调用顺序与原实现逐行一致。
- `TANK_HP` / `TANK_SPEED` / `TANK_COOL` 从 `entities.py` 迁到 `config.py`。

### 测试
- 新增 11 条 pytest（Boss 双形态、冲撞命中判定、冰面滑行三条、阶段推进），共 70 条。
- 变异测试从 12 条扩到 15 条，新增 Boss 形态交替、冲撞速度、冰面衰减三个变异。

### 修复
- 变异测试里 `Boss 血量` 与 `连杀倍率` 两条的锚点随参数外置失效，已同步更新到新位置。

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
