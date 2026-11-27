# -*- coding: utf-8 -*-
"""道具探针：记录每一次掉落的精确坐标、落在哪个格、该格是否玩家可达"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
import tank as G

records = []
_orig_maybe_drop = G.Game.maybe_drop


def patched(self, t):
    before = len(self.powerups)
    _orig_maybe_drop(self, t)
    if len(self.powerups) > before:
        pu = self.powerups[-1]
        cc = int(pu.rect.centerx) // G.TILE
        rr = int(pu.rect.centery) // G.TILE
        p = self.player
        pc = (int(p.cx) // G.TILE, int(p.cy) // G.TILE) if p else None
        reach = _reach(self, pc) if pc else set()
        records.append(dict(lv=self.level + 1, kind=pu.kind,
                            pos=(round(pu.x, 1), round(pu.y, 1)),
                            cell=(cc, rr), player_cell=pc,
                            ok=(cc, rr) in reach,
                            tile=self.grid[rr][cc],
                            tank_pos=(round(t.x, 1), round(t.y, 1)),
                            tank_cell=(int(t.cx) // G.TILE, int(t.cy) // G.TILE)))
    return


G.Game.maybe_drop = patched


def _reach(game, start):
    if start is None:
        return set()
    seen = {start}
    st = [start]
    while st:
        c, r = st.pop()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (c + dc, r + dr)
            if 0 <= n[0] < G.COLS and 0 <= n[1] < G.ROWS and n not in seen:
                if game.grid[n[1]][n[0]] not in (G.STEEL, G.BASE):
                    seen.add(n)
                    st.append(n)
    return seen


def main():
    pygame.init()
    frames = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    game = G.Game()
    game.reset_game()
    game.state = "playing"
    game.god = True
    for _ in range(frames):
        game._smoke_input()
        game.update(1.0 / G.FPS)
        if game.state != "playing":
            game.reset_game()
            game.load_level(game.level + 1)
            game.state = "playing"
            game.god = True
    bad = [r for r in records if not r["ok"]]
    print("掉落总数 %d，不可达 %d" % (len(records), len(bad)))
    for r in bad[:15]:
        print("  [不可达] 第%d关 %s pos=%s 格%s 玩家格%s 落点地块码=%d 敌人格%s"
              % (r["lv"], r["kind"], r["pos"], r["cell"], r["player_cell"],
                 r["tile"], r["tank_cell"]))
    for r in records[:10]:
        print("  [正常] 第%d关 %s pos=%s 格%s 可达=%s 敌人格%s"
              % (r["lv"], r["kind"], r["pos"], r["cell"], r["ok"], r["tank_cell"]))
    pygame.quit()


if __name__ == "__main__":
    main()
