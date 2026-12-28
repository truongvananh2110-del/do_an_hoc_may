"""Offline tests. The full integration cases use local MiniLM and Chromium."""
import importlib.util
import unittest
from unittest.mock import patch
from urllib.error import URLError

from src import layer3 as l3
from src import layer2_inspector as web
from src.visual import candidates, similarity


def report():
    return web.Layer2Report(url="https://example.org/", hostname="example.org", http_status=200,
                            resolved_ip="192.0.2.1", html_length=200, ssl_valid=True, layer2_ml_prob=.02)


def view():
    return dict(assets=0, text="Sample", sensitive=0, actions=[], png=b"")


class TestPolicy(unittest.TestCase):
    def test_no_page(self):
        with patch.object(l3, "snapshot") as render:
            r = report()
            r.fetch_error = "missing"
            res = l3.inspect_layer3(r, .93, .93, .47)
            self.assertEqual(res.score, .93)
            self.assertTrue(res.error)
            render.assert_not_called()

    def test_timeout_and_block_page(self):
        r = report()
        r.snapshot_html = "<p>Test</p>"
        with patch.object(l3, "snapshot", side_effect=TimeoutError):
            self.assertEqual(l3.inspect_layer3(r, .15, .19, .47).score, .19)
        data = dict(view(), text="Verify you are human")
        self.assertTrue(l3.assess(data, r, .15, .19, .47).error)

    def test_assets(self):
        html = '<img src="/a.png"><img src="https://elsewhere.invalid/a"><script src="http://example.org/b"></script>'
        self.assertEqual(candidates("https://example.org/", html), {"https://example.org/a.png":"image"})
        self.assertFalse(candidates("http://example.org/", html))
        self.assertFalse(candidates("https://user@example.org/", html))

    def test_private_redirect(self):
        with patch.object(web, "_check_dns", return_value=("127.0.0.1", True)):
            with self.assertRaises(URLError):
                web._PublicRedirect().redirect_request(None,None,302,"",{},"https://example.org/")

    def test_signature(self):
        self.assertEqual(similarity("ab34", "ab34"), 1.)
        self.assertEqual(similarity("0f", "f0"), 0.)
        self.assertEqual(similarity(None, None), 0.)

    @patch.object(l3, "identify", return_value={"google": (.99,.10)})
    def test_logo_requires_context(self, mock):
        r = report()
        r.url = "https://google.com.example.org/"
        self.assertEqual(l3.assess(view(), r, .10, .05, .47).score, .05)
        sensitive = dict(view(), sensitive=1)
        self.assertGreaterEqual(l3.assess(sensitive, r, .10, .05, .47).score, .47)
        r.url = "https://www.google.com/"
        r.hostname = "www.google.com"
        self.assertEqual(l3.assess(sensitive, r, .10, .05, .47).score, .05)
        self.assertEqual(l3.assess(view(), r, .94, .82, .47).score, .82)

    @patch.object(l3, "identify", return_value={})
    @patch.object(l3, "intent", side_effect=ImportError)
    def test_encoder_unavailable(self, enc, vis):
        res = l3.assess(view(), report(), .13, .22, .47)
        self.assertIsNone(res.semantic)
        self.assertEqual(res.score, .22)


@unittest.skipUnless((l3.MODELS / "minilm/model_quint8_avx2.onnx").exists(), "Run scripts/setup_layer3.py")
class TestIntegration(unittest.TestCase):
    def test_safety_guidance_and_pressure(self):
        self.assertFalse(l3.intent("Tuyệt đối không chia sẻ mã OTP hoặc mật khẩu cho bất kỳ ai.")[1])
        self.assertFalse(l3.intent("Learn how to protect your account and avoid scams.")[1])
        self.assertFalse(l3.intent("Cảnh báo lừa đảo yêu cầu bạn xác minh ngay hoặc tài khoản sẽ bị khóa.")[1])
        self.assertTrue(l3.intent("Hãy xác minh ngay để tài khoản của bạn không bị khóa.")[1])

    @unittest.skipUnless(importlib.util.find_spec("playwright"), "Install Playwright")
    def test_rendered_field(self):
        r = report()
        r.snapshot_html = """<p>Please verify your account immediately to avoid suspension.</p>
        <input type=password hidden disabled>
        <script>setTimeout(()=>{let e=document.createElement('input');
        e.type='password'; e.disabled=true; document.body.append(e)},100)</script>"""
        res = l3.inspect_layer3(r, .15, .06, .47, fetch_assets=False)
        self.assertFalse(res.error, res.error)
        self.assertEqual(res.sensitive, 1)
        self.assertGreaterEqual(res.score, .47)
        self.assertTrue(res.png)


if __name__ == "__main__":
    unittest.main()
