# -*- coding: utf-8 -*-
"""生成程序图标 icon.ico（多尺寸，程序绘制，无需外部素材）"""
import os
import pygame

SIZES = [16, 24, 32, 48, 64, 128, 256]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")

C_MAIN = (206, 168, 44)
C_TOP = (248, 236, 132)
C_DARK = (26, 26, 32)
C_TRACK = (108, 108, 122)
C_TURRET = (255, 244, 176)


def draw(size):
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))
    u = size / 32.0

    # 底色圆角方块
    pygame.draw.rect(s, C_DARK, (0, 0, size, size), border_radius=int(5 * u))

    # 履带（外八字梯形，避免读成方块）
    pygame.draw.polygon(s, C_TRACK, [
        (4 * u, 11 * u), (9 * u, 9 * u), (9 * u, 26 * u), (4 * u, 24 * u)])
    pygame.draw.polygon(s, C_TRACK, [
        (28 * u, 11 * u), (23 * u, 9 * u), (23 * u, 26 * u), (28 * u, 24 * u)])
    step = max(1, int(2.4 * u))
    for y in range(int(10 * u), int(26 * u), step):
        pygame.draw.line(s, (46, 46, 54), (4 * u, y), (9 * u, y), max(1, int(u)))
        pygame.draw.line(s, (46, 46, 54), (23 * u, y), (28 * u, y), max(1, int(u)))

    # 车体（略窄于履带间距，形成层次）
    pygame.draw.rect(s, C_MAIN, (10 * u, 11 * u, 12 * u, 14 * u))
    pygame.draw.rect(s, C_TOP, (10 * u, 11 * u, 12 * u, 14 * u), max(1, int(u)))

    # 炮塔
    pygame.draw.rect(s, C_TURRET, (13 * u, 14.5 * u, 6 * u, 6 * u))

    # 炮管：朝上，明显细于车体
    pygame.draw.rect(s, C_TURRET, (14.8 * u, 2.5 * u, 2.4 * u, 13 * u))

    return s


def main():
    pygame.init()
    pygame.display.set_mode((1, 1), pygame.HIDDEN)
    imgs = [draw(s) for s in SIZES]
    big = imgs[-1]
    # pygame 的 save 只写单尺寸；用 Pillow 合成多尺寸 ico
    try:
        from PIL import Image
        tmp = "_icon_256.png"
        pygame.image.save(big, tmp)
        img = Image.open(tmp)
        img.save(OUT, format="ICO", sizes=[(s, s) for s in SIZES])
        os.remove(tmp)
        print("icon.ico 已生成:", OUT)
    except Exception as e:
        print("多尺寸合成失败(%s)，退化为单尺寸 128" % e)
        pygame.image.save(imgs[-2], OUT)
        print("icon.ico 已生成(单尺寸):", OUT)
    pygame.quit()


if __name__ == "__main__":
    main()
