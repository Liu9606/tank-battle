import os
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
import pygame
pygame.init()
import tank as G
g = G.Game()
g.reset_game(); g.load_level(4)   # 第 5 关 = Boss 关
g.state = "playing"
print("boss_level=", g.boss_level, "pending=", g.pending_spawns)
kinds = {}
boss_seen = False
for f in range(3600):
    g._smoke_input()
    g.update(1/60)
    for t in g.tanks:
        if t.alive and t.kind not in ("player",):
            kinds[t.kind] = kinds.get(t.kind,0)+1
        if t.kind == "boss":
            boss_seen = True
            if f % 300 == 0:
                print("f=%d boss hp=%d/%d phase=%s pos=(%.1f,%.1f)" % (f, t.hp, t.max_hp, getattr(t,"phase",1), t.cx, t.cy))
    if f % 300 == 0:
        print("f=%d state=%s level=%d score=%d combo=%d alive=%d" % (f, g.state, g.level+1, g.score, g.combo, sum(1 for t in g.tanks if t.alive and t.kind!="player")))
print("boss_seen=", boss_seen, "boss_killed=", g.boss_killed)
print("kind帧数:", kinds)
print("max_combo=", g.max_combo, "stuck=", g.stuck_events, "unstk=", g.unstick_count, "spawn_forced=", g.spawn_events)
