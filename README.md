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

- 3 条命，基地（底部盾牌）被摧毁即游戏结束
- 每关敌军数量 = `8 + 关卡序号 * 2`，全部击毁即过关
- 三张地图循环，通关后难度递增
- 敌人三种：普通（白）、快速（浅蓝，移速快）、重装（红色，需 3 发）
- 砖块可打穿，钢块需强化弹（本版本钢块不可破坏），草丛可隐身
- 击杀得分：普通 100 / 快速 200 / 重装 300

## 项目结构

```
tank-battle/
├── tank.py            游戏全部逻辑（单文件，约 1160 行）
├── tank.spec          PyInstaller 打包配置
├── build.bat          一键打包脚本
├── make_icon.py       程序化生成 icon.ico
├── window_icon.png    窗口图标（打包进 exe）
├── icon.ico           exe 图标
└── dist/
    └── 坦克大战.exe    最终产物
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

## 自检（开发用）

游戏内置无头自检与环境变量开关，用于回归验证：

```powershell
$env:SDL_VIDEODRIVER='dummy'; $env:SDL_AUDIODRIVER='dummy'
$env:TANK_GOD='1'          # 玩家常驻护盾，方便长跑
$env:TANK_SMOKE='20000'    # 无头跑 20000 帧后输出状态并退出
python tank.py
```

输出形如：

```
[SMOKE] frames=20000 state=playing level=9 score=22300 lives=3 tanks=3 bullets=0 enemies_left=18 reason='第 9 关'
```

截图开关：

```powershell
$env:TANK_SHOT='shots'; $env:TANK_SHOT_FRAMES='1,300,1800'
```

## 实现要点

- **渲染**：全部图形由 `pygame.draw` 程序绘制——砖块逐行错缝、钢块四边高光、坦克履带条纹 + 炮塔 + 炮管、护盾旋转环、爆炸粒子、得分飘字。无一张贴图。
- **音效**：`numpy` 实时合成方波/噪声，做包络与低通滤波（用 `np.convolve` 向量化，避免 Python 循环拖慢帧率），失败时静默降级不崩溃。
- **碰撞**：坦克走格子对齐（`ALIGN` 偏移），子弹按 `dt` 分步推进避免高速穿透。
- **敌人 AI**：加权目标选择（追玩家 0.78 / 冲基地 0.22 + 关卡加成），带对轴判定才开火、避免同向叠射，射速与冷却按类型区分。
- **状态机**：`menu` / `playing` / `levelclear` / `gameover`，过关倒计时独立于暂停判定，避免卡死。
- **打包**：PyInstaller onefile + `console=False`，`excludes` 剔除 tkinter/unittest/pydoc 等；**不可排除 `difflib`**，否则 `pygame.font` 在打包后不可用。

## 已知限制

- 钢块不可被任何子弹摧毁（原版有强化弹机制，本简化版未实现）
- 无存档、无最高分持久化（最高分仅在本次运行内有效）
- 音效为极简合成音，非原版音色
