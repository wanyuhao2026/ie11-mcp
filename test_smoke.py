# -*- coding: utf-8 -*-
"""IEDriverServer 3.150.1 + Selenium 4.49 兼容性冒烟测试（本地页面版）"""
import time

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.ie.options import Options
from selenium.webdriver.ie.service import Service

DRIVER_PATH = r"F:\Projects\ie11-mcp\driver\IEDriverServer.exe"
PAGE = r"file:///F:/Projects/ie11-mcp/test_page.html"

opts = Options()
opts.ignore_protected_mode_settings = True
opts.ignore_zoom_level = True
opts.native_events = False

print("[1] 启动 IE ...", flush=True)
service = Service(executable_path=DRIVER_PATH, log_output="iedriver.log")
driver = webdriver.Ie(service=service, options=opts)
try:
    driver.get(PAGE)
    print("[2] 导航成功, 标题:", driver.title, flush=True)

    # 文本读取
    para = driver.find_element(By.ID, "para").text
    print("[3] 段落内容:", para, flush=True)

    # 表单填写 + 点击
    driver.find_element(By.ID, "username").send_keys("admin")
    driver.find_element(By.ID, "password").send_keys("secret123")
    driver.find_element(By.ID, "btn").click()
    time.sleep(0.5)
    result = driver.find_element(By.ID, "result").text
    print("[4] 表单交互结果:", result, flush=True)
    assert "admin" in result and "9" in result, "表单结果不符"

    # 下拉选择
    sel = driver.find_element(By.ID, "sel")
    from selenium.webdriver.support.ui import Select
    Select(sel).select_by_value("b")
    print("[5] 下拉选择成功", flush=True)

    # 表格读取
    rows = driver.find_elements(By.CSS_SELECTOR, "#tbl tr")
    print("[6] 表格行数:", len(rows), "| 第二行:",
          rows[1].text, flush=True)

    # 截图
    driver.save_screenshot(r"F:\Projects\ie11-mcp\smoke.png")
    print("[7] 截图已保存", flush=True)

    print("ALL_OK", flush=True)
finally:
    driver.quit()
    print("[8] IE 已关闭", flush=True)
