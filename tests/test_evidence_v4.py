"""Regression checks. No live requests or credential submissions."""
import itertools
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd

from src import layer2_inspector as web
from src import layer3
from src.evidence_models import host_weights, simple_root

ROOT = Path(__file__).resolve().parents[1]
URL = "https://www.vietcombank.com.vn/"


class Regressions(unittest.TestCase):
    def test_excluded_roots(self):
        examples = ("vietcombank.app vietcombank.dev paypal.app mbbank.ai walletclaim.app "
                    "xacthucnhanh.vn qwrtyk.app zxcvbnm.dev kzxqvwjm.google securelogin.app "
                    "verifyaccount.dev banklogin.io").split()
        m = joblib.load(ROOT / "models/phishing_detector.joblib")
        scores = m.predict_proba(examples)[:,1]
        for h, p in zip(examples,scores):
            with self.subTest(host=h):
                self.assertFalse(simple_root(h))
                self.assertGreaterEqual(p, web.DEFAULT_THRESHOLD)
        for h in ("vietcombank.com.vn", "paypal.com", "mbbank.com.vn"):
            self.assertTrue(simple_root(h))

    def test_missing_tls_lattice(self):
        m = joblib.load(ROOT / "models/layer2_detector.joblib")
        values = list(itertools.product([0,1],repeat=4))
        X = np.zeros((16,21))
        X[:,0:3] = -1
        X[:,4:6] = [1,200]
        X[:,15] = 10000
        X[:,m.fields] = values
        scores = m.predict_proba(X)[:,1]
        self.assertLess(scores[0],.35)
        self.assertGreater(scores[-1],.47)
        for i,flags in enumerate(values):
            for j in range(4):
                if not flags[j]:
                    self.assertGreater(scores[i | (1 << (3-j))], scores[i])

    def test_sampling_and_web_features(self):
        np.testing.assert_allclose(host_weights(["a","a","b","c"],[1,1,1,0]),[.75,.75,1.5,1.])
        m = joblib.load(ROOT / "models/layer2_detector.joblib")
        X = np.zeros((2,21))
        X[:,0] = 1
        X[:,4:6] = [1,200]
        X[0,[1,2,3,15]] = [5,30,1,122]
        X[1,[1,2,3,15]] = [150,320,0,190000]
        p = m.predict_proba(X)
        np.testing.assert_allclose(p[0],p[1])

    def test_titles_and_fetch(self):
        def parse(html):
            return web.analyze_webpage_content(html, "https://example.org/")
        self.assertFalse(parse("<title>Vietcombank tăng lãi suất tiền gửi</title>")["brand_title_mismatch"])
        self.assertTrue(parse("<title>Example</title><title>Microsoft</title>")["brand_title_mismatch"])
        self.assertFalse(parse("<title>Example</title><svg><title>Chase</title></svg>")["brand_title_mismatch"])
        base = '<form><input type=password disabled></form>'
        self.assertTrue(parse(base + """<script>fetch('https://other.invalid/', {method:'POST',body:'demo'})</script>""")["external_form_action"])
        self.assertFalse(parse(base + """<script>fetch('https://other.invalid/') </script>""")["external_form_action"])
        spa = '<iframe src="https://www.googletagmanager.com/ns.html" width=0 height=0></iframe>'
        spa += '<style>' + '.a{display:none}' * 8 + '</style><script>atob("QQ==");window.location</script>'
        self.assertLess(parse(spa)["content_risk"],.35)

    @patch.object(layer3,"identify",return_value={})
    def test_form_destination(self, identify):
        r = web.Layer2Report(url=URL,hostname="www.vietcombank.com.vn")
        for dest,expected in [("https://auth.vietcombank.com.vn/",False),("javascript:void(0)",False),
                              ("/session",False),("//auth.vietcombank.com.vn.other.invalid/",True)]:
            v = dict(text="",png=b"",assets=0,sensitive=1,actions=[dest])
            score = layer3.assess(v,r,.1,.12,.47).score
            self.assertEqual(score >= .47, expected)
        self.assertTrue(web.external_destination("https://a.github.io","https://b.github.io"))

    def test_mixed_request_and_long_middle(self):
        request = "Cảnh giác, hãy nhập mã OTP ngay để tránh tài khoản bị đình chỉ."
        self.assertTrue(layer3.intent(request)[1])
        self.assertFalse(layer3.intent("Cảnh giác, không cung cấp OTP cho bất kỳ ai.")[1])
        lines = [f"Chương trình buổi sáng ngày {i} tại hội trường" for i in range(120)]
        lines.insert(60, "Please verify your account immediately to avoid suspension.")
        self.assertTrue(layer3.intent("\n".join(lines))[1])

    def test_matched_live_reports(self):
        out = ROOT/"outputs/clean_eval"
        summary = json.loads((out/"summary.json").read_text(encoding="utf-8"))
        if summary["live_ood_meta"].get("scope") != "paired_static":
            self.skipTest("Not the paired HTTPS benchmark")
        a, b = [pd.read_csv(out/summary["paired_live"][v]["csv"]) for v in ("v3","v4")]
        pd.testing.assert_frame_equal(a[["sample_id","y_true","html_length"]],b[["sample_id","y_true","html_length"]])
        self.assertEqual(set(b.y_true),{0,1})
        self.assertEqual(int((~b.has_web_data).sum()),summary["live_ood_meta"]["n_unverified"])
        self.assertTrue((b.policy_version==web.POLICY_VERSION).all())
        self.assertTrue((b[~b.has_web_data].verdict=="unverified").all())


if __name__ == "__main__":
    unittest.main()
