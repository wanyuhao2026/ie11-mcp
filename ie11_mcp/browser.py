# -*- coding: utf-8 -*-
"""IE11 浏览器封装层：Selenium + IEDriverServer。

注意：所有注入到 IE 的 JavaScript 必须是 ES5 语法
（无箭头函数、无 let/const、无模板字符串），IE11 不支持 ES6。
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchElementException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.ie.options import Options
from selenium.webdriver.ie.service import Service

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
DRIVER_PATH = os.environ.get(
    "IE11_DRIVER_PATH", str(_PROJECT_ROOT / "driver" / "IEDriverServer.exe")
)
DRIVER_LOG = str(_PROJECT_ROOT / "iedriver.log")
SCREENSHOT_DIR = _PROJECT_ROOT / "screenshots"

# 快照脚本：遍历可交互元素，生成唯一 CSS 路径（ES5）
_SNAPSHOT_JS = r"""
function cssPath(el) {
    var parts = [];
    while (el && el.nodeType === 1 && el !== document.documentElement && el !== document.body) {
        var tag = el.tagName.toLowerCase();
        if (el.id) { parts.unshift('#' + el.id); break; }
        var parent = el.parentNode;
        if (parent) {
            var sibs = parent.children, cnt = 0, idx = 0;
            for (var i = 0; i < sibs.length; i++) {
                if (sibs[i].tagName === el.tagName) { cnt++; if (sibs[i] === el) idx = cnt; }
            }
            if (cnt > 1) { tag += ':nth-of-type(' + idx + ')'; }
        }
        parts.unshift(tag);
        el = el.parentNode;
    }
    return parts.join('>');
}
var out = [];
var nodes = document.querySelectorAll(
    'a[href], button, input, select, textarea, table, [onclick], img'
);
for (var i = 0; i < nodes.length && i < 500; i++) {
    var el = nodes[i];
    var rec = {
        path: cssPath(el),
        tag: el.tagName.toLowerCase(),
        id: el.id || '',
        name: el.getAttribute('name') || '',
        type: (el.getAttribute('type') || '').toLowerCase(),
        value: '',
        checked: false,
        text: '',
        placeholder: el.getAttribute('placeholder') || '',
        alt: el.getAttribute('alt') || '',
        options: null
    };
    try {
        if (typeof el.value !== 'undefined' && el.value !== null) {
            rec.value = String(el.value).substring(0, 100);
        }
    } catch (e) {}
    if (rec.type === 'password') { rec.value = '***'; }
    if (rec.type === 'checkbox' || rec.type === 'radio') { rec.checked = !!el.checked; }
    var t = '';
    try { t = el.innerText || el.textContent || ''; } catch (e) {}
    rec.text = t.replace(/\s+/g, ' ').substring(0, 80);
    if (el.tagName === 'SELECT') {
        var opts = [];
        for (var j = 0; j < el.options.length; j++) {
            opts.push(el.options[j].value + '=' + el.options[j].text);
        }
        rec.options = opts;
    }
    out.push(rec);
}
return out;
"""


def _ensure_windows_env() -> None:
    """兜底补齐 MCP stdio 子进程可能被裁剪的关键环境变量。

    MCP 客户端 (如 Claude Code) 用环境变量白名单拉起本服务器,
    白名单里没有 PROGRAMW6432 等变量; 而 IEDriverServer 通过
    IELaunchURL 启动 IE 时依赖 PROGRAMW6432 定位 64 位程序目录,
    缺失时报 HRESULT 80070002 (系统找不到指定的文件)。
    只补缺失的变量, 绝不覆盖已存在的值。
    """
    drive = os.environ.get("SYSTEMDRIVE", "C:")
    defaults = {
        "PROGRAMW6432": drive + "\\Program Files",
        "PROGRAMFILES": drive + "\\Program Files",
        "PROGRAMFILES(X86)": drive + "\\Program Files (x86)",
        "COMMONPROGRAMW6432": drive + "\\Program Files\\Common Files",
        "COMMONPROGRAMFILES": drive + "\\Program Files\\Common Files",
        "COMMONPROGRAMFILES(X86)": drive + "\\Program Files (x86)\\Common Files",
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)


class IE11Browser:
    """封装一个常驻的 IE11 Selenium 会话，供 MCP 工具调用。"""

    def __init__(self) -> None:
        self._driver: webdriver.Ie | None = None
        self.registry: dict[str, str] = {}  # uid -> CSS 选择器

    # ------------------------------------------------------------------
    # 会话管理
    # ------------------------------------------------------------------
    @property
    def driver(self) -> webdriver.Ie:
        if self._driver is None:
            self._start()
        return self._driver  # type: ignore[return-value]

    def _start(self) -> None:
        if not Path(DRIVER_PATH).exists():
            raise RuntimeError(f"未找到 IEDriverServer.exe: {DRIVER_PATH}")
        _ensure_windows_env()
        opts = Options()
        # 企业环境容错开关：绕过 Protected Mode / 缩放检查，无需改注册表
        opts.ignore_protected_mode_settings = True
        opts.ignore_zoom_level = True
        opts.native_events = False
        # 注意: 不要设置 initial_browser_url="about:blank",
        # IELaunchURL 对 about:blank 会报 HRESULT 80070002 (系统找不到指定的文件)
        service = Service(executable_path=DRIVER_PATH, log_output=DRIVER_LOG)
        self._driver = webdriver.Ie(service=service, options=opts)

    def close(self) -> str:
        if self._driver is not None:
            try:
                self._driver.quit()
            except WebDriverException:
                pass
            self._driver = None
            self.registry = {}
            return "IE 浏览器已关闭"
        return "IE 浏览器本就未启动"

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _find(self, uid: str):
        path = self.registry.get(uid)
        if path is None:
            raise ValueError(f"未知元素 uid: {uid}，请先调用 take_snapshot 获取当前页面的元素列表")
        try:
            return self.driver.find_element(By.CSS_SELECTOR, path)
        except NoSuchElementException:
            # 页面可能已变化，注册表失效
            self.registry = {}
            raise ValueError(
                f"元素 {uid} ({path}) 在页面上已不存在，页面可能已刷新，请重新 take_snapshot"
            )

    def _js(self, script: str):
        return self.driver.execute_script(script)

    # ------------------------------------------------------------------
    # 导航与读取
    # ------------------------------------------------------------------
    def navigate(self, url: str, timeout_s: float = 30.0) -> str:
        if not url:
            raise ValueError("url 不能为空")
        if "://" not in url:
            url = "https://" + url
        self.registry = {}
        self.driver.get(url)
        # 轮询等待 readyState=complete
        end = time.time() + timeout_s
        while time.time() < end:
            try:
                if self._js("return document.readyState") == "complete":
                    break
            except WebDriverException:
                pass
            time.sleep(0.3)
        time.sleep(0.5)  # 留给页面上的脚本初始化
        return f"已导航到: {self.driver.current_url}\n标题: {self.driver.title}"

    def get_page_info(self) -> dict[str, Any]:
        d = self.driver
        info = {
            "url": d.current_url,
            "title": d.title,
            "ready_state": self._js("return document.readyState"),
            "tabs": len(d.window_handles),
            "current_tab": d.current_window_handle,
        }
        return info

    def get_page_text(self, max_chars: int = 20000) -> str:
        text = self._js("return document.body ? document.body.innerText : ''") or ""
        if len(text) > max_chars:
            text = text[:max_chars] + f"\n...(已截断，共 {len(text)} 字符)"
        return text

    # ------------------------------------------------------------------
    # 快照（uid 注册表）
    # ------------------------------------------------------------------
    def take_snapshot(self) -> str:
        recs = self._js(_SNAPSHOT_JS) or []
        info = self.get_page_info()
        self.registry = {}
        lines = [f"页面: {info['title']}", f"URL: {info['url']}"]
        if not recs:
            lines.append("(页面上没有可交互元素)")
        for i, r in enumerate(recs):
            uid = f"e{i + 1}"
            self.registry[uid] = r["path"]
            desc = r["tag"]
            if r["id"]:
                desc += f"#{r['id']}"
            if r["name"]:
                desc += f" name={r['name']}"
            if r["type"] and r["tag"] in ("input", "button"):
                desc += f" type={r['type']}"
            parts = [f"- {uid}) {desc}"]
            label = r["text"] or r["alt"] or r["placeholder"]
            if label:
                parts.append(f'"{label}"')
            if r["tag"] == "img" and r["alt"]:
                parts.append(f"alt={r['alt']}")
            if r["tag"] in ("input", "textarea") and r["type"] not in ("checkbox", "radio", "button", "submit"):
                if r["value"]:
                    parts.append(f"值={r['value']}")
            if r["type"] in ("checkbox", "radio"):
                parts.append("已勾选" if r["checked"] else "未勾选")
            if r["options"] is not None:
                parts.append("选项: [" + ", ".join(r["options"]) + f"] 当前={r['value']}")
            lines.append(" ".join(parts))
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def click(self, uid: str) -> str:
        el = self._find(uid)
        try:
            self._js(
                "var el = document.querySelector(%s);"
                "if (el && el.scrollIntoView) { el.scrollIntoView(false); }"
                "return true;" % json.dumps(self.registry[uid])
            )
        except WebDriverException:
            pass
        try:
            el.click()
        except WebDriverException:
            # 原生点击被遮挡时回退到 JS 点击
            self._js(
                "var el = document.querySelector(%s); if (el) { el.click(); } return true;"
                % json.dumps(self.registry[uid])
            )
        time.sleep(0.5)
        return f"已点击 {uid}"

    def fill(self, uid: str, value: str) -> str:
        path = self.registry[uid]
        try:
            el = self._find(uid)
            el.clear()
            el.send_keys(value)
        except WebDriverException:
            # 只读输入框等场景：JS 赋值兜底
            self._js(
                "var el = document.querySelector(%s);"
                "if (el) { el.value = %s; } return true;"
                % (json.dumps(path), json.dumps(value))
            )
        # 触发 change/blur，兼容依赖这些事件的遗留系统
        self._js(
            "var el = document.querySelector(%s);"
            "if (el) {"
            "  var e1 = document.createEvent('Event'); e1.initEvent('change', true, true); el.dispatchEvent(e1);"
            "  var e2 = document.createEvent('Event'); e2.initEvent('blur', true, true); el.dispatchEvent(e2);"
            "}"
            "return true;" % json.dumps(path)
        )
        return f"已填写 {uid}"

    def fill_form(self, elements: dict[str, str]) -> str:
        results = []
        for uid, value in elements.items():
            self.fill(uid, value)
            results.append(uid)
        return f"已填写 {len(results)} 个元素: {', '.join(results)}"

    def select_option(self, uid: str, value: str, by: str = "value") -> str:
        path = self.registry.get(uid)
        if path is None:
            raise ValueError(f"未知元素 uid: {uid}，请先 take_snapshot")
        js = (
            "var el = document.querySelector(%s);"
            "if (!el) { return 'NOT_FOUND'; }"
            "for (var i = 0; i < el.options.length; i++) {" % json.dumps(path)
        )
        if by == "value":
            js += "if (el.options[i].value == %s) {" % json.dumps(value)
        elif by == "text":
            js += "if (el.options[i].text == %s) {" % json.dumps(value)
        else:  # index
            js += "if (i == %s) {" % json.dumps(value)
        js += (
            "el.selectedIndex = i;"
            "var e = document.createEvent('Event'); e.initEvent('change', true, true);"
            "el.dispatchEvent(e); return el.options[i].text; } }"
            "return 'NOT_FOUND';"
        )
        result = self._js(js)
        if result == "NOT_FOUND":
            raise ValueError(f"下拉框 {uid} 中未找到选项 (by={by}, value={value})")
        return f"已选择 {uid}: {result}"

    def press_key(self, key: str, uid: str | None = None) -> str:
        from selenium.webdriver.common.keys import Keys

        norm = key.strip().lower().replace("_", "").replace(" ", "")
        special = {
            attr.lower().replace("_", ""): getattr(Keys, attr)
            for attr in dir(Keys)
            if attr.isupper() and not attr.startswith("_")
        }
        if norm in special:
            target = self._find(uid) if uid else self.driver.switch_to.active_element
            target.send_keys(special[norm])
            return f"已按键: {key}"
        # 不是特殊键名，直接当文本输入
        target = self._find(uid) if uid else self.driver.switch_to.active_element
        target.send_keys(key)
        return f"已输入文本: {key}"

    # ------------------------------------------------------------------
    # 脚本执行与等待
    # ------------------------------------------------------------------
    def evaluate_script(self, script: str) -> str:
        """执行 ES5 JavaScript。脚本需要用 return 返回结果。"""
        try:
            result = self._js(script)
        except WebDriverException as e:
            raise ValueError(f"脚本执行失败: {e.msg}")
        if result is None:
            return "(脚本无返回值)"
        try:
            return json.dumps(result, ensure_ascii=False, indent=2, default=str)
        except (TypeError, ValueError):
            return str(result)

    def wait_for_text(self, text: str, timeout_s: float = 10.0) -> str:
        end = time.time() + timeout_s
        while time.time() < end:
            try:
                found = self._js(
                    "return document.body ? document.body.innerText.indexOf(%s) >= 0 : false;"
                    % json.dumps(text)
                )
                if found:
                    return f"已检测到文本: {text}"
            except WebDriverException:
                pass
            time.sleep(0.3)
        raise TimeoutError(f"等待文本超时 ({timeout_s}s): {text}")

    # ------------------------------------------------------------------
    # 表格读取
    # ------------------------------------------------------------------
    def read_table(self, uid: str) -> str:
        path = self.registry.get(uid)
        if path is None:
            raise ValueError(f"未知元素 uid: {uid}，请先 take_snapshot")
        rows = self._js(
            "var el = document.querySelector(%s);"
            "if (!el || !el.rows) { return null; }"
            "var rows = [];"
            "for (var i = 0; i < el.rows.length; i++) {"
            "  var r = []; var cells = el.rows[i].cells;"
            "  for (var j = 0; j < cells.length; j++) { r.push(cells[j].innerText); }"
            "  rows.push(r);"
            "}"
            "return rows;" % json.dumps(path)
        )
        if rows is None:
            raise ValueError(f"{uid} 不是表格元素或表格为空")
        return json.dumps(rows, ensure_ascii=False, indent=1)

    # ------------------------------------------------------------------
    # 标签页
    # ------------------------------------------------------------------
    def list_tabs(self) -> str:
        current = self.driver.current_window_handle
        lines = []
        for i, h in enumerate(self.driver.window_handles):
            mark = " [当前]" if h == current else ""
            lines.append(f"标签 {i + 1}{mark}: 句柄 {h}")
        return "\n".join(lines) if lines else "没有打开的标签页"

    def switch_tab(self, index: int) -> str:
        handles = self.driver.window_handles
        if not (1 <= index <= len(handles)):
            raise ValueError(f"标签序号越界: {index}（共 {len(handles)} 个）")
        self.driver.switch_to.window(handles[index - 1])
        self.registry = {}
        return f"已切换到标签 {index}: {self.driver.title}"

    def new_tab(self, url: str = "about:blank") -> str:
        old = self.driver.window_handles
        self._js(f"window.open({json.dumps(url)}, '_blank'); return true;")
        time.sleep(1.0)
        new_handles = self.driver.window_handles
        for h in new_handles:
            if h not in old:
                self.driver.switch_to.window(h)
                self.registry = {}
                return f"已打开新标签页: {url}"
        raise RuntimeError("打开新标签页失败（可能被弹出窗口拦截器拦截）")

    def close_tab(self) -> str:
        remaining = [h for h in self.driver.window_handles if h != self.driver.current_window_handle]
        self.driver.close()
        if remaining:
            self.driver.switch_to.window(remaining[0])
        self.registry = {}
        return f"已关闭当前标签页，剩余 {len(remaining)} 个"

    # ------------------------------------------------------------------
    # Cookie
    # ------------------------------------------------------------------
    def get_cookies(self) -> str:
        return json.dumps(self.driver.get_cookies(), ensure_ascii=False, indent=2)

    def add_cookie(self, cookie: dict[str, Any]) -> str:
        if "name" not in cookie or "value" not in cookie:
            raise ValueError("cookie 必须包含 name 和 value 字段")
        self.driver.add_cookie(cookie)
        return f"已添加 cookie: {cookie['name']}"

    def delete_all_cookies(self) -> str:
        self.driver.delete_all_cookies()
        return "已删除全部 cookie"

    # ------------------------------------------------------------------
    # 截图
    # ------------------------------------------------------------------
    def take_screenshot(self, file_path: str | None = None) -> str:
        if file_path:
            p = Path(file_path)
        else:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            p = SCREENSHOT_DIR / f"ie11_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        self.driver.save_screenshot(str(p))
        return f"截图已保存: {p.resolve()}"


# ------------------------------------------------------------------
# 全局单例：MCP 进程内共享同一个 IE 会话
# ------------------------------------------------------------------
_browser = IE11Browser()


def get_browser() -> IE11Browser:
    return _browser
