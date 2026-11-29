# -*- coding: utf-8 -*-
"""判别实验：验证是否是 MCP stdio 环境白名单导致 IELaunchURL 80070002。"""
import os
import subprocess
import sys

from mcp.client.stdio import get_default_environment

SMOKE = r"F:\Projects\ie11-mcp\test_smoke.py"


def run(env: dict, label: str) -> bool:
    e = dict(env)
    r = subprocess.run(
        [sys.executable, SMOKE], env=e, capture_output=True,
        encoding="utf-8", errors="replace", timeout=180,
    )
    out = r.stdout or ""
    ok = "ALL_OK" in out
    print(f"[{label}] {'通过' if ok else '失败'}")
    if not ok:
        for line in (out + "\n" + (r.stderr or "")).splitlines():
            if "失败" in line or "Error" in line or "HRESULT" in line:
                print("   ", line.strip()[:160])
    return ok


# 1. 白名单环境（模拟 MCP stdio 子进程）——预期失败
wl = get_default_environment()
ok_wl = run(wl, "白名单环境")

# 2. 白名单 + 全量补充（父进程全部环境变量）——预期通过
full = dict(wl)
full.update(os.environ)
ok_full = run(full, "白名单+全量环境")

print()
if not ok_wl and ok_full:
    print("结论：确实是环境变量缺失导致。开始二分定位缺失变量。")
    # 差集：父进程有而白名单没有的变量
    missing = {k: v for k, v in os.environ.items() if k not in wl}
    print(f"缺失变量共 {len(missing)} 个:")
    for k in sorted(missing):
        v = missing[k]
        print(f"  {k} = {v[:80]}{'...' if len(v) > 80 else ''}")
    # 逐组测试
    keys = sorted(missing)
    for i in range(0, len(keys), 4):
        group = keys[i:i + 4]
        e = dict(wl)
        for k in group:
            e[k] = missing[k]
        ok = run(e, "补回: " + ", ".join(group))
        if ok:
            print(f"  >>> 找到致病组: {group}")
            # 组内逐个精确定位
            for k in group:
                e = dict(wl)
                e[k] = missing[k]
                ok1 = run(e, f"仅补 {k}")
                if ok1:
                    print(f"  >>>>>> 根因变量: {k} = {missing[k][:120]}")
                    sys.exit(0)
            sys.exit(0)
else:
    print(f"结论与预期不符: 白名单={'通过' if ok_wl else '失败'}, 全量={'通过' if ok_full else '失败'}")
