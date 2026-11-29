# -*- coding: utf-8 -*-
r"""IE11 MCP 服务器入口：注册工具并通过 stdio 启动。

用法:
    python -m ie11_mcp
    set IE11_DRIVER_PATH=D:\path\to\IEDriverServer.exe && python -m ie11_mcp
"""
from __future__ import annotations

import asyncio

from mcp.server.mcpserver import MCPServer

from .browser import get_browser

server = MCPServer("ie11-mcp", version="0.1.0")


async def _call(fn, /, *args, **kwargs) -> str:
    """在工作线程里执行同步 Selenium 调用，并把可预期错误转成文本。"""
    try:
        return await asyncio.to_thread(fn, *args, **kwargs)
    except (ValueError, TimeoutError) as e:
        return f"错误: {e}"
    except Exception as e:  # noqa: BLE001
        return f"工具执行失败: {type(e).__name__}: {e}"


@server.tool(name="navigate", description="导航到指定 URL。支持 http/https/file 协议，自动等待页面加载完成。")
async def navigate(url: str, timeout_s: float = 30.0) -> str:
    """导航到指定 URL，等待加载完成。"""
    return await _call(get_browser().navigate, url, timeout_s)


@server.tool(name="get_page_info", description="获取当前页面信息：URL、标题、readyState、标签页数量。")
async def get_page_info() -> str:
    info = await _call(get_browser().get_page_info)
    if isinstance(info, dict):
        return "\n".join(f"{k}: {v}" for k, v in info.items())
    return str(info)


@server.tool(name="get_page_text", description="读取当前页面的可见文本内容（innerText）。")
async def get_page_text(max_chars: int = 20000) -> str:
    return (await _call(get_browser().get_page_text, max_chars)) or "(页面无文本)"


@server.tool(name="take_snapshot", description="扫描页面可交互元素（链接/按钮/输入框/下拉框等），生成带 uid 的元素列表。后续交互工具用 uid 引用元素。")
async def take_snapshot() -> str:
    return await _call(get_browser().take_snapshot)


@server.tool(name="click", description="点击快照中的元素（uid）。被遮挡时自动回退 JS 点击。")
async def click(uid: str) -> str:
    return await _call(get_browser().click, uid)


@server.tool(name="fill", description="向输入框/文本域填写内容，并触发 change/blur 事件（兼容遗留系统）。")
async def fill(uid: str, value: str) -> str:
    return await _call(get_browser().fill, uid, value)


@server.tool(name="fill_form", description="一次填写多个表单元素。elements 为 uid 到值的映射。")
async def fill_form(elements: dict[str, str]) -> str:
    return await _call(get_browser().fill_form, elements)


@server.tool(name="select_option", description="选择下拉框选项。by 可为 value/text/index。")
async def select_option(uid: str, value: str, by: str = "value") -> str:
    return await _call(get_browser().select_option, uid, value, by)


@server.tool(name="press_key", description="按键。支持特殊键名（Enter/Tab/Escape/Backspace/ArrowDown 等）或普通文本。可选 uid 指定目标元素，缺省为当前焦点元素。")
async def press_key(key: str, uid: str | None = None) -> str:
    return await _call(get_browser().press_key, key, uid)


@server.tool(name="evaluate_script", description="在页面中执行 ES5 JavaScript（IE11 不支持 ES6：无箭头函数/let/const/模板字符串），需 return 返回结果。")
async def evaluate_script(script: str) -> str:
    return await _call(get_browser().evaluate_script, script)


@server.tool(name="wait_for_text", description="轮询等待页面出现指定文本（IE 无 CDP 事件，采用轮询实现）。")
async def wait_for_text(text: str, timeout_s: float = 10.0) -> str:
    return await _call(get_browser().wait_for_text, text, timeout_s)


@server.tool(name="read_table", description="读取 HTML 表格内容，按行列返回 JSON。")
async def read_table(uid: str) -> str:
    return await _call(get_browser().read_table, uid)


@server.tool(name="screenshot", description="截取当前页面 PNG 截图，返回保存路径。")
async def take_screenshot(file_path: str | None = None) -> str:
    return await _call(get_browser().take_screenshot, file_path)


@server.tool(name="list_tabs", description="列出所有打开的标签页。")
async def list_tabs() -> str:
    return await _call(get_browser().list_tabs)


@server.tool(name="switch_tab", description="切换到指定序号的标签页（从 1 开始）。")
async def switch_tab(index: int) -> str:
    return await _call(get_browser().switch_tab, index)


@server.tool(name="new_tab", description="打开新标签页。")
async def new_tab(url: str = "about:blank") -> str:
    return await _call(get_browser().new_tab, url)


@server.tool(name="close_tab", description="关闭当前标签页。")
async def close_tab() -> str:
    return await _call(get_browser().close_tab)


@server.tool(name="get_cookies", description="读取当前站点的全部 cookie。")
async def get_cookies() -> str:
    return await _call(get_browser().get_cookies)


@server.tool(name="add_cookie", description="添加 cookie（常用于恢复登录态）。cookie 至少含 name/value，可选 domain/path/expires 等。")
async def add_cookie(cookie: dict) -> str:
    return await _call(get_browser().add_cookie, cookie)


@server.tool(name="delete_all_cookies", description="删除当前站点全部 cookie。")
async def delete_all_cookies() -> str:
    return await _call(get_browser().delete_all_cookies)


@server.tool(name="close_browser", description="关闭 IE 浏览器并结束会话。")
async def close_browser() -> str:
    return await _call(get_browser().close)


def main() -> None:
    try:
        asyncio.run(server.run_stdio_async())
    except KeyboardInterrupt:
        pass
    finally:
        get_browser().close()


if __name__ == "__main__":
    main()
