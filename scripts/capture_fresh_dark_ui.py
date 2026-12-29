# -*- coding: utf-8 -*-
"""Capture 5 crisp live screenshots of the new 4-page Sidebar SOC Dark Mode app.py:
1) fig_ui_claucle_xai.png      - Page 1 (Quet URL): claucle.com (89%) + expanded XAI
2) fig_ui_vietcombank_auto.png - Page 1 (Quet URL): vietcombank.com.vn (5.3%, low)
3) fig_ui_dark_dashboard.png   - Page 1 (Quet URL): Netflix-startingpage-clone (100%, 3 layers)
4) fig_ui_dark_charts.png      - Page 2 (Bieu do Truc quan): 4 KPIs + 4 SOC Dark Mode charts (1,780 web)
5) fig_ui_tab6_benchmark.png   - Page 4 (Tang 3 & Phan hoi): Benchmark 24 ca + Active Learning queue
"""

import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

REPO = Path(r"C:\Users\Lenovo\Downloads\do_an_hoc_may-main\do_an_hoc_may-main")
FIG_DIR = REPO / "docs" / "report_figures"
PORT = 8521
URL = f"http://127.0.0.1:{PORT}"


def wait_for_server(timeout_s=45):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(URL + "/_stcore/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def wait_settled(page):
    time.sleep(1.8)
    page.wait_for_function(
        """() => {
            const hasSpinner = !!document.querySelector('[data-testid="stSpinner"]');
            const hasStop = Array.from(document.querySelectorAll('button')).some(
                b => (b.innerText || '').trim() === 'Stop'
            );
            return !hasSpinner && !hasStop;
        }""",
        timeout=60000,
    )
    time.sleep(1.2)


def scan_url(page, target_url: str, open_expander: bool = False):
    inp = page.locator('input[type="text"]').first
    inp.click()
    inp.fill("")
    inp.fill(target_url)
    page.get_by_role("button", name="Phân tích URL").click()
    wait_settled(page)
    if open_expander:
        exp = page.locator("summary").filter(has_text="Xem phân tích kỹ thuật chuyên sâu").first
        if exp.count() > 0:
            if exp.locator("xpath=..").get_attribute("open") is None:
                exp.click()
                time.sleep(1.0)


def click_nav(page, label_substring: str):
    item = page.locator('section[data-testid="stSidebar"] label').filter(has_text=label_substring).first
    item.click()
    wait_settled(page)


def main():
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.port",
            str(PORT),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=str(REPO),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        if not wait_for_server():
            raise RuntimeError("Streamlit server did not start in time")
        print("Streamlit server ready on", URL)

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1.5)
            page = context.new_page()
            page.goto(URL, wait_until="networkidle", timeout=45000)
            wait_settled(page)

            # 1. claucle.com + expanded XAI
            print("Capturing 1/5: fig_ui_claucle_xai.png ...")
            scan_url(page, "https://claucle.com", open_expander=True)
            page.evaluate("window.scrollTo(0, 220)")
            time.sleep(0.6)
            page.screenshot(path=str(FIG_DIR / "fig_ui_claucle_xai.png"))

            # Close expander
            exp = page.locator("summary").filter(has_text="Xem phân tích kỹ thuật chuyên sâu").first
            if exp.count() > 0 and exp.locator("xpath=..").get_attribute("open") is not None:
                exp.click()
                time.sleep(0.4)

            # 2. vietcombank.com.vn (Low risk)
            print("Capturing 2/5: fig_ui_vietcombank_auto.png ...")
            page.evaluate("window.scrollTo(0, 0)")
            scan_url(page, "https://www.vietcombank.com.vn", open_expander=False)
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.6)
            page.screenshot(path=str(FIG_DIR / "fig_ui_vietcombank_auto.png"))

            # 3. Netflix-startingpage-clone (3-layer 100%)
            print("Capturing 3/5: fig_ui_dark_dashboard.png ...")
            page.evaluate("window.scrollTo(0, 0)")
            scan_url(page, "https://aryan-agrawal88.github.io/Netflix-startingpage-clone", open_expander=False)
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.6)
            page.screenshot(path=str(FIG_DIR / "fig_ui_dark_dashboard.png"))

            # 4. Page 2: Biểu đồ Trực quan (4 KPIs + 4 Dark Mode live charts)
            print("Capturing 4/5: fig_ui_dark_charts.png ...")
            click_nav(page, "Biểu đồ Trực quan")
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.8)
            page.screenshot(path=str(FIG_DIR / "fig_ui_dark_charts.png"))

            # 5. Page 4: Tầng 3 & Phản hồi
            print("Capturing 5/5: fig_ui_tab6_benchmark.png ...")
            click_nav(page, "Tầng 3 & Phản hồi")
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.8)
            page.screenshot(path=str(FIG_DIR / "fig_ui_tab6_benchmark.png"))

            browser.close()
        print("All 5 fresh sidebar SOC Dark Mode screenshots captured successfully!")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
