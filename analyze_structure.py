# -*- coding: utf-8 -*-
"""分析 tank.py 的类/方法边界，为拆分重构做规划。

用法：python analyze_structure.py
"""
import ast
import sys


def span(node):
    """节点覆盖的最后一行（递归取所有子节点的 end_lineno 最大值）。"""
    end = getattr(node, "end_lineno", None) or getattr(node, "lineno", 0) or 0
    for child in ast.iter_child_nodes(node):
        end = max(end, span(child))
    return end


def main(path="tank.py"):
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    print("总行数 %d\n" % len(src.splitlines()))

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            end = span(node)
            print("CLASS %-10s %5d-%5d  %4d 行" % (node.name, node.lineno, end, end - node.lineno + 1))
            methods = []
            for n in node.body:
                if isinstance(n, ast.FunctionDef):
                    e = span(n)
                    methods.append((n.name, n.lineno, e, e - n.lineno + 1))
            methods.sort(key=lambda m: -m[3])
            for name, s, e, ln in methods:
                print("    %-26s %5d-%5d  %4d" % (name, s, e, ln))
            print("    方法数 %d，方法体合计 %d 行\n" % (len(methods), sum(m[3] for m in methods)))
        elif isinstance(node, ast.FunctionDef):
            end = span(node)
            print("FUNC  %-16s %5d-%5d  %4d" % (node.name, node.lineno, end, end - node.lineno + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
