"""Short-lived Chromium worker. Render only bytes supplied by the parent."""
import base64
import json
import os
import secrets
import sys
from threading import Timer
from urllib.parse import urldefrag

from playwright.sync_api import sync_playwright, Error

CSP = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' https:; "
       "style-src 'unsafe-inline' https:; img-src data: https:; form-action 'none'; "
       "object-src 'none'; connect-src 'none'; frame-src 'none'; worker-src 'none'; base-uri 'none'")

# Capture native DOM APIs before any untrusted page script runs so inline JS
# cannot spoof querySelectorAll, innerText, getBoundingClientRect, or RegExp.
INIT_HOOK_TEMPLATE = r"""(() => {
  const call = Function.prototype.call;
  const qsa = Document.prototype.querySelectorAll;
  const rect = Element.prototype.getBoundingClientRect;
  const getAttr = Element.prototype.getAttribute;
  const styleOf = window.getComputedStyle;
  const round = Math.round;
  const reTest = RegExp.prototype.test;
  const strSlice = String.prototype.slice;
  const getInnerText = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'innerText')?.get;
  const getInputType = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'type')?.get;
  const getInputName = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'name')?.get;
  const getInputPlaceholder = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'placeholder')?.get;
  const getInputAuto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'autocomplete')?.get;
  const getInputForm = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'form')?.get;
  const getElId = Object.getOwnPropertyDescriptor(Element.prototype, 'id')?.get;
  const getFormAction = Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, 'action')?.get;
  const sensitiveRe = /pass(?:word|wd|code)|pwd|mật\s*khẩu|pin[-_ ]?code|otp|one[-_ ]?time[-_ ]?code|cc-number|cc-csc|card[-_ ]?(?:number|no)|cvv|cvc|security.code|verification.code|mã xác (?:thực|minh)|số thẻ/i;
  const logoRe = /logo|wordmark/i;

  const isVisible = e => {
    const b = call.call(rect, e), s = styleOf(e);
    return b.width > 2 && b.height > 2 && s.visibility === 'visible' && +s.opacity > 0;
  };

  const collect = () => {
    const rawInputs = call.call(qsa, document, 'input');
    const sensitive = [];
    const actions = [];
    const maxInputs = rawInputs.length < 150 ? rawInputs.length : 150;
    for (let i = 0; i < maxInputs; i++) {
      const e = rawInputs[i];
      if (!isVisible(e)) continue;
      const typ = getInputType ? call.call(getInputType, e) : '';
      const meta = [
        getInputName ? call.call(getInputName, e) : '',
        getInputPlaceholder ? call.call(getInputPlaceholder, e) : '',
        getInputAuto ? call.call(getInputAuto, e) : '',
        getElId ? call.call(getElId, e) : '',
        call.call(getAttr, e, 'aria-label') || '',
      ].join(' ');
      if (typ === 'password' || call.call(reTest, sensitiveRe, meta)) {
        sensitive.push(e);
        if (actions.length < 10) {
          const frm = getInputForm ? call.call(getInputForm, e) : null;
          actions.push(frm && getFormAction ? (call.call(getFormAction, frm) || '') : '');
        }
      }
    }

    const rawGraphics = call.call(qsa, document, 'img,svg,canvas,[class*="logo" i]');
    const graphics = [];
    const maxGraphics = rawGraphics.length < 180 ? rawGraphics.length : 180;
    for (let i = 0; i < maxGraphics; i++) {
      const e = rawGraphics[i];
      if (!isVisible(e)) continue;
      const b = call.call(rect, e);
      const x = round(b.x), y = round(b.y), w = round(b.width), h = round(b.height);
      if (x >= 0 && y >= 0 && y < 440 && w >= 24 && w < 540 && h >= 18 && h < 240 && x + w <= 1280 && y + h <= 800) {
        const name = [
          call.call(getAttr, e, 'alt') || '',
          getElId ? call.call(getElId, e) : '',
          call.call(getAttr, e, 'class') || '',
          call.call(getAttr, e, 'aria-label') || '',
        ].join(' ');
        graphics.push({box: [x, y, w, h], logo: call.call(reTest, logoRe, name)});
      }
    }
    graphics.sort((a, b) => (+b.logo) - (+a.logo));
    if (graphics.length > 18) graphics.length = 18;

    const bodyText = document.body && getInnerText ? (call.call(getInnerText, document.body) || '') : '';
    return {
      text: call.call(strSlice, bodyText, 0, 64000),
      sensitive: sensitive.length,
      graphics,
      actions,
    };
  };

  Object.defineProperty(window, "__TOKEN__", {
    value: Object.freeze(collect),
    writable: false,
    configurable: false,
    enumerable: false,
  });
})();"""


def render(data):
    with sync_playwright() as p:
        for channel in ("chrome", "msedge", None):
            try:
                browser = p.chromium.launch(
                    channel=channel, chromium_sandbox=True, headless=True, timeout=4500,
                    args=["--disable-background-networking", "--disable-extensions",
                          "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-quic",
                          "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
                break
            except Error:
                if channel is None:
                    raise
        try:
            context = browser.new_context(
                viewport={"width": 1280, "height": 800}, service_workers="block",
                accept_downloads=False, offline=True, permissions=[], reduced_motion="reduce")
            page = context.new_page()
            page.set_default_timeout(3500)
            served = False

            def reply(route):
                nonlocal served
                request = route.request
                url = urldefrag(request.url).url
                if not served and request.resource_type == "document" and request.frame == page.main_frame:
                    served = True
                    return route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                         headers={"Content-Security-Policy": CSP},
                                         body=data["html"])
                asset = data["assets"].get(url)
                if asset and request.resource_type == asset[0] and request.method == "GET":
                    return route.fulfill(content_type=asset[1], body=base64.b64decode(asset[2]))
                return route.abort()

            token = "__pt_snap_" + secrets.token_hex(12)
            page.add_init_script(INIT_HOOK_TEMPLATE.replace("__TOKEN__", token))
            context.route("**/*", reply)
            page.goto(data["url"], wait_until="domcontentloaded")
            page.wait_for_timeout(550)
            result = page.evaluate(f"() => window['{token}']()")
            # Catch delayed DOM-injection phishing kits (e.g., setTimeout > 550ms)
            if not result.get("sensitive") and len((result.get("text") or "").strip()) < 300:
                page.wait_for_timeout(700)
                result = page.evaluate(f"() => window['{token}']()")
            result["png"] = base64.b64encode(page.screenshot(timeout=2600)).decode("ascii")
            return result
        finally:
            browser.close()


if __name__ == "__main__":
    # A stalled script can block page.evaluate beyond Playwright's normal timeouts.
    deadline = Timer(18, os._exit, args=(124,))
    deadline.daemon = True
    deadline.start()
    try:
        print(json.dumps(render(json.loads(sys.stdin.buffer.read()))))
    except Exception as exc:
        print(json.dumps({"error": type(exc).__name__ + ": " + str(exc).splitlines()[0][:120]}))
    finally:
        deadline.cancel()
