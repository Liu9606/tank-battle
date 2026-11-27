import os, random
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
import pygame
pygame.init()
import tank as G
g = G.Game()
for lv in range(10):
    g.reset_game(); g.load_level(lv)
    cnt = {}
    for i in range(4000):
        x,y = G.cell_xy(6,0)
        g._do_spawn(x,y)
        t = g.tanks[-1]
        cnt[t.kind] = cnt.get(t.kind,0)+1
    tot = sum(cnt.values())
    print("lv%2d" % (lv+1), {k: "%.0f%%"%(v*100.0/tot) for k,v in sorted(cnt.items())})
