# -*- coding: utf-8 -*-
"""pytest 全局配置：为 CI 暴露失败明细。

背景：GitHub Actions 的 job 日志接口要求授权（匿名请求 403），
但 workflow command（`::error::`）是公开可读的 annotation。
所以这里把每条失败的测试名与错误摘要打成 annotation——
不改 `.github/workflows/ci.yml` 也能让外部看到「到底哪条红了」。
"""
import os

# SDL 的 dummy 驱动必须在 import pygame 之前生效。CI 里 job 级 env 已经设了，
# 本地单跑 pytest 时靠这里兜住，免得因为「没显示器」而假失败。
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")


def _escape(text):
    """GitHub annotation 转义：% 优先，然后 \r\n 变成分隔符。"""
    return (str(text).replace("%", "%25")
                     .replace("\r", "")
                     .replace("\n", "%0A"))


def pytest_runtest_logreport(report):
    """失败即打 annotation，格式带文件与行号，GitHub 会挂在 diff 上。"""
    if not report.failed:
        return
    name = report.nodeid
    head = (report.longreprtext or "").strip().splitlines()
    # 只取最后几行：完整 traceback 太长，annotation 里会被截断
    detail = " | ".join(ln.strip() for ln in head[-4:] if ln.strip())
    if not detail:
        detail = "（无输出）"
    line = getattr(report, "lineno", 0) or 0
    print("::error file=tests/test_core.py,line=%d,title=%s::%s" % (
        line, _escape(name), _escape(detail)))
