# ie11-mcp

操控 **IE11 浏览器** 的 MCP (Model Context Protocol) 服务器。

官方与社区的浏览器 MCP（playwright-mcp、chrome-devtools-mcp 等）全部依赖 Chromium 生态的 CDP 协议，无法驱动 IE11。本项目用 **Selenium + IEDriverServer** 填补了这个空白，工具命名与 chrome-devtools-mcp 对齐，方便迁移使用。

## 工具列表（21 个）

| 类别 | 工具 |
|---|---|
| 导航/读取 | `navigate` `get_page_info` `get_page_text` |
| 快照/交互 | `take_snapshot` `click` `fill` `fill_form` `select_option` `press_key` |
| 脚本/等待 | `evaluate_script`（ES5）`wait_for_text` |
| 数据 | `read_table` `get_cookies` `add_cookie` `delete_all_cookies` |
| 标签页 | `list_tabs` `switch_tab` `new_tab` `close_tab` |
| 其他 | `screenshot` `close_browser` |

## 安装

前置要求：Windows + IE11 可用（Win10 LTSC 等不受 IE 停用影响的版本）。

```powershell
pip install -i https://mirrors.aliyun.com/pypi/simple/ selenium mcp
```

IEDriverServer 3.150.1 已放在 `driver/` 目录（来源 npmmirror 镜像）。如需换路径：

```powershell
set IE11_DRIVER_PATH=D:\path\to\IEDriverServer.exe
```

## 接入 Claude Code

在项目目录或用户目录的 `.mcp.json` 中添加：

```json
{
  "mcpServers": {
    "ie11": {
      "command": "python",
      "args": ["-m", "ie11_mcp"],
      "cwd": "F:\\Projects\\ie11-mcp"
    }
  }
}
```

或命令行：

```powershell
claude mcp add ie11 -- python -m ie11_mcp
```

> 注意：必须在 `F:\Projects\ie11-mcp` 目录下运行（`cwd` 指定），否则找不到包和驱动。

## 使用模式

```
用户: 打开 xx 内网系统，登录后把表格数据读出来
  → navigate(url)
  → take_snapshot        # 拿到 e1/e2/e3... 元素清单
  → fill_form({e1: "用户名", e2: "密码"})
  → click(e3)
  → wait_for_text("首页")
  → read_table(e7)
```

## 已踩过的坑（重要）

1. **不要设置 `initial_browser_url="about:blank"`** — IELaunchURL 对 about:blank 报 HRESULT 80070002。
2. **PROGRAMW6432 环境变量** — MCP stdio 客户端用白名单裁剪子进程环境变量，`PROGRAMW6432` 不在白名单里，IEDriverServer 启动 IE 就会报 80070002。`browser.py` 里 `_ensure_windows_env()` 已做兜底。
3. **注入的 JS 必须是 ES5** — IE11 不支持箭头函数、let/const、模板字符串。
4. **企业网络下 pypi/GitHub 直连被墙** — pip 用阿里云镜像，IEDriverServer 用 npmmirror 镜像。
5. **IEDriverServer 需要容错开关** — `ignore_protected_mode_settings`、`ignore_zoom_level`（企业环境不改注册表的前提）。
6. **mcp 2.x API 变化** — `FastMCP` 改名 `MCPServer`，低层 `Server` 的装饰器已移除；客户端字段 `serverInfo` → `server_info`。

## 测试

```powershell
python test_smoke.py       # Selenium 直连冒烟测试
python test_e2e.py         # MCP 客户端完整协议链路测试
```
