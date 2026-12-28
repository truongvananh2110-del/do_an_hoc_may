"""Offline acceptance tests for the deployed models and parser."""
import json
from pathlib import Path
import unittest

import joblib
import numpy as np

from src import layer2_inspector as web
from src.features import canonicalize_url_for_ml as canonical, extract_url_features

ROOT = Path(__file__).resolve().parents[1]


class ParserTests(unittest.TestCase):
    def analyze(self, html):
        return web.analyze_webpage_content(html, "https://example.org/report")

    def test_action_variants(self):
        for action in ("//evil.com", "HTTPS://evil.com", "https://evil.com"):
            with self.subTest(action=action):
                result = self.analyze(f'<form action="{action}"><input type="password" disabled></form>')
                self.assertTrue(result["external_form_action"])
                self.assertGreaterEqual(result["content_risk"], web.DEFAULT_THRESHOLD)

    def test_form_association_and_base(self):
        self.assertFalse(self.analyze('<form action="/login"><input type=password></form>'
                                      '<form action="//other.invalid"></form>')["external_form_action"])
        self.assertTrue(self.analyze('<base href="https://other.invalid/">'
                                     '<form action="submit" id=x></form>'
                                     '<input type=password form=x>')["external_form_action"])
        self.assertFalse(self.analyze('<form action="//example.org"><input type=password></form>')["external_form_action"])

    def test_brand_boundaries(self):
        self.assertFalse(self.analyze("<title>Purchase Guide</title>")["brand_title_mismatch"])
        self.assertTrue(self.analyze("<title>Chase – Sign in</title>")["brand_title_mismatch"])
        self.assertTrue(self.analyze("<title>Microsoft</title>")["brand_title_mismatch"])

    def test_authority_normalization(self):
        for u in ("example.org.", "https://example.org:443/", "http://EXAMPLE.ORG.:80",
                  "example.org:443", "HTTPS://WWW.example.org.:443"):
            self.assertEqual(canonical(u), "example.org")
            self.assertEqual(extract_url_features(u), extract_url_features("example.org"))
        self.assertEqual(canonical("https://example.org.:443/a:443?q=:443"), "example.org/a:443?q=:443")
        self.assertEqual(canonical("https://[::1]:443"), "[::1]")
        self.assertEqual(canonical("http://example.org:443"), "example.org:443")
        self.assertEqual(canonical("https://example.org:8443"), "example.org:8443")


class DeployedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.url, cls.page, cls.meta = [
            joblib.load(ROOT / "models" / (name + ".joblib"))
            for name in ("phishing_detector", "layer2_detector", "meta_stacker")]

    def test_roots_and_lookalikes(self):
        hosts = ["vietcombank.com.vn","deepmind.google","linear.app","claucle.com","g00gle.com"]
        p = self.url.predict_proba(["https://" + h for h in hosts])[:,1]
        self.assertTrue(np.all(p[:3] < web.DEFAULT_THRESHOLD), p)
        self.assertTrue(np.all(p[3:] >= web.DEFAULT_THRESHOLD), p)
        self.assertTrue(np.array_equal(self.url.predict(hosts), [0,0,0,1,1]))

    def test_invariant_probabilities(self):
        for h in ["example.org", "deepmind.google", "linear.app", "g00gle.com"]:
            variants = [f"https://{h}{tail}" for tail in ("", ".", ":443", ".:443/")]
            p = self.url.predict_proba(variants)[:,1]
            np.testing.assert_allclose(p, p[0], atol=1e-7)

    def test_missing_tls_and_combination(self):
        r = web.Layer2Report(url="https://example.org",hostname="example.org",
                             resolved_ip="192.0.2.10", ssl_valid=None, http_status=200,
                             html_length=5000,page_title="Purchase Guide")
        vec = web.extract_layer2_feature_vector(r)
        self.assertEqual(vec[0], -1.)
        r.layer2_ml_prob = float(self.page.predict_proba([vec])[0,1])
        self.assertLess(r.layer2_ml_prob, web.WARNING_THRESHOLD)
        s = web.combine_two_layers(.25,r,self.meta)
        self.assertEqual(web.verdict_level(s,.25,r), "low")
        r.has_password_form = r.external_form_action = True
        self.assertGreaterEqual(web.combine_two_layers(.25,r,self.meta), web.DEFAULT_THRESHOLD)
        r.has_password_form = r.external_form_action = False
        r.typosquat_similarity = 1.
        self.assertGreaterEqual(web.combine_two_layers(.8,r,self.meta), web.DEFAULT_THRESHOLD)

    def test_report_current(self):
        summary = json.loads((ROOT / "outputs/clean_eval/summary.json").read_text(encoding="utf8"))
        self.assertEqual(summary["policy_version"], web.POLICY_VERSION)
        self.assertEqual(summary["live_ood_meta"]["policy_version"], web.POLICY_VERSION)


if __name__ == "__main__":
    unittest.main()
