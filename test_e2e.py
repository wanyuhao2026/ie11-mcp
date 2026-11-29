# -*- coding: utf-8 -*-
"""端到端测试：以 MCP 客户端身份拉起服务器，验证完整协议链路。"""
import asyncio
import re
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PAGE = r"file:///F:/Projects/ie11-mcp/test_page.html"


async def main() -> int:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "ie11_mcp"],
        cwd=r"F:\Projects\ie11-mcp",
    )
    failures = []

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"[init] 服务器: {init.server_info.name} v{init.server_info.version}")

            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            print(f"[list_tools] {len(names)} 个工具: {', '.join(names)}")
            expected = {
                "navigate", "get_page_info", "get_page_text", "take_snapshot",
                "click", "fill", "fill_form", "select_option", "press_key",
                "evaluate_script", "wait_for_text", "read_table", "screenshot",
                "list_tabs", "switch_tab", "new_tab", "close_tab",
                "get_cookies", "add_cookie", "delete_all_cookies", "close_browser",
            }
            missing = expected - set(names)
            if missing:
                failures.append(f"缺少工具: {missing}")

            async def call(tool: str, args: dict | None = None) -> str:
                r = await session.call_tool(tool, args or {})
                return r.content[0].text

            # 1. 导航到本地测试页
            print("[navigate]", await call("navigate", {"url": PAGE}))

            # 2. 页面信息
            print("[get_page_info]\n", await call("get_page_info"))

            # 3. 快照
            snap = await call("take_snapshot")
            print("[take_snapshot]\n", snap)

            def find_uid(snapshot: str, pattern: str) -> str | None:
                for line in snapshot.splitlines():
                    if pattern in line:
                        m = re.match(r"- (\w+)\)", line.strip())
                        if m:
                            return m.group(1)
                return None

            # 4. 按快照 uid 找到表单元素
            uids = {}
            for line in snap.splitlines():
                m = re.match(r"- (\w+)\) input#(\w+)", line.strip())
                if m:
                    uids[m.group(2)] = m.group(1)
            if not {"username", "password"} <= set(uids):
                failures.append(f"快照中未找到表单 uid: {uids}")
            else:
                # 5. 批量填表 + 点登录
                print("[fill_form]", await call("fill_form", {
                    "elements": {
                        uids["username"]: "admin",
                        uids["password"]: "secret123",
                    }
                }))
                btn_uid = find_uid(snap, "btn")
                if btn_uid is None:
                    failures.append("快照中未找到登录按钮 uid")
                else:
                    print("[click]", await call("click", {"uid": btn_uid}))

                # 6. 验证 JS 执行结果
                result = await call("evaluate_script", {
                    "script": "return document.getElementById('result').innerText;"
                })
                print("[evaluate_script]", result)
                if "admin" not in result or "9" not in result:
                    failures.append(f"表单流程结果异常: {result}")

            # 7. 下拉选择
            sel_uid = find_uid(snap, "select#sel")
            if sel_uid is None:
                failures.append("快照中未找到下拉框 uid")
            else:
                print("[select_option]", await call("select_option", {
                    "uid": sel_uid, "value": "b", "by": "value",
                }))

            # 8. 等待文本（页面上存在的文本，应立即命中）
            print("[wait_for_text]", await call("wait_for_text", {
                "text": "测试项 A", "timeout_s": 5,
            }))

            # 9. 读表格
            tbl_uid = find_uid(snap, "table#tbl")
            if tbl_uid is None:
                failures.append("快照中未找到表格 uid")
            else:
                tbl = await call("read_table", {"uid": tbl_uid})
                print("[read_table]", tbl)
                if "测试项 B" not in tbl:
                    failures.append("表格读取内容不完整")

            # 10. 截图
            print("[screenshot]", await call("screenshot"))

            # 11. 错误处理：未知 uid 应返回错误文本而不是崩
            r = await call("click", {"uid": "e999"})
            print("[click 未知uid]", r)
            if "错误" not in r:
                failures.append("未知 uid 未返回友好错误")

            # 12. 关闭浏览器
            print("[close_browser]", await call("close_browser"))

    print()
    if failures:
        print("FAILED:")
        for f in failures:
            print(" -", f)
        return 1
    print("E2E_ALL_OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
