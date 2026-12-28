"""Offline regression tests. No network, training or writes to the data directory."""
import ssl
import unittest
from io import BytesIO
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import numpy as np

from src import layer2_inspector as web


URL = "https://example.org/"


def page_report(p2=0.05, rule=0.0):
    return web.Layer2Report(
        url=URL, hostname="example.org", resolved_ip="192.0.2.1", ssl_valid=True,
        http_status=200, html_length=123, layer2_ml_prob=p2,
        layer2_rule_risk=rule, layer2_risk=0.6,
    )


class TestInput(unittest.TestCase):
    def test_bad_urls_do_not_resolve(self):
        with patch.object(web, "_check_dns") as dns:
            for url in ("", "abc", "https://", "https://[", "https://a b.com", "a..com",
                        "ftp://example.org", "example.org:0", "example.org:99999", "example.org:abc"):
                with self.subTest(url=url):
                    self.assertFalse(web.validate_url_input(url)[0])
                    self.assertTrue(web.inspect_url_layer2(url).fetch_error)
            dns.assert_not_called()

    def test_valid_inputs(self):
        for url in (URL, "example.org", "example.org:8080/search", "https://vídụ.vn", "https://[::1]/"):
            self.assertTrue(web.validate_url_input(url)[0], url)


class TestInspection(unittest.TestCase):
    def test_certificate_rejection_is_different_from_timeout(self):
        with patch.object(web.socket, "create_connection", side_effect=TimeoutError):
            self.assertIsNone(web._check_ssl("example.org")[0])
        with patch.object(web.socket, "create_connection", side_effect=ssl.SSLCertVerificationError):
            self.assertIs(web._check_ssl("example.org")[0], False)

    def test_no_dns_or_internal_address(self):
        for result in [("", False), ("127.0.0.1", True)]:
            with patch.object(web, "_check_dns", return_value=result), patch.object(web, "_check_ssl") as tls:
                r = web.inspect_url_layer2(URL)
                self.assertEqual(web.verdict_level(0.01, 0.01, r), "unverified")
                tls.assert_not_called()

    def simulate(self, payload, content_type="text/html", tls=True):
        model = Mock(n_features_in_=21)
        model.predict_proba.return_value = [[0.99, 0.01]]
        with (patch.object(web, "_check_dns", return_value=("192.0.2.1", False)),
              patch.object(web, "_check_ssl", return_value=(tls, "", 120, 90)),
              patch.object(web, "build_opener") as opener):
            if isinstance(payload, Exception):
                opener.return_value.open.side_effect = payload
            else:
                page = BytesIO(payload)
                page.status = 200
                page.geturl = lambda: URL
                page.headers = {"Content-Type": content_type}
                opener.return_value.open.return_value = page
            return web.inspect_url_layer2(URL, ml_model=model), model

    def test_missing_html_not_classified_by_web_or_stacking(self):
        fail = HTTPError(URL, 503, "Unavailable", {}, None)
        for payload, mime in [(TimeoutError(), ""), (fail, ""), (b"  ", "text/html"), (b"{}", "application/json")]:
            with self.subTest(payload=payload):
                r, model = self.simulate(payload, mime, tls=None)
                model.predict_proba.assert_not_called()
                self.assertIsNone(r.layer2_ml_prob)
                self.assertFalse(r.has_web_data)
                self.assertTrue(r.fetch_error)
                meta = Mock()
                for p in (0.03, 0.96):
                    self.assertEqual(web.combine_two_layers(p, r, meta), p)
                    self.assertEqual(web.verdict_level(p, p, r), "unverified")
                meta.predict_proba.assert_not_called()

    def test_unknown_tls_not_penalized(self):
        r, model = self.simulate(b"<title>Example</title>", tls=None)
        model.predict_proba.assert_called_once()
        self.assertEqual(r.layer2_rule_risk, 0)
        self.assertEqual(web.extract_layer2_feature_vector(r)[0], -1)

    def test_credential_form_and_brand_mismatch(self):
        html = (b"<title>Microsoft</title><form action='https://elsewhere.invalid/'>"
                b"<input disabled type='password'></form>")
        r, _ = self.simulate(html)
        self.assertTrue(r.hard_security_alert)
        score = web.combine_two_layers(0.05, r)
        self.assertEqual(web.verdict_level(score, 0.05, r), "high")


class TestDecision(unittest.TestCase):
    def test_rule_zero_does_not_get_replaced(self):
        r = page_report()
        self.assertEqual(web.extract_meta_feature_vector(0.2, r), [0.2, 0.05, 0.0])

    def test_continuity_near_old_cutoffs(self):
        meta = Mock(n_features_in_=3)
        meta.predict_proba.return_value = np.array([[0.94, 0.06]])
        for p, q in [(0.839, 0.05), (0.75, 0.11), (0.33, 0.65)]:
            a = web.combine_two_layers(p - 0.0001, page_report(q - 0.0001, 0.2), meta)
            b = web.combine_two_layers(p, page_report(q, 0.2), meta)
            self.assertLess(abs(a - b), 0.002)

    def test_disagreement_requires_review(self):
        r = page_report(0.01)
        self.assertEqual(web.verdict_level(0.08, 0.91, r), "review")
        self.assertEqual(web.verdict_level(0.08, 0.12, r), "low")
        self.assertEqual(web.verdict_level(0.47, 0.1, r), "high")
        self.assertEqual(web.verdict_level(0.47, 0.1, r, threshold=0.5), "review")


if __name__ == "__main__":
    unittest.main()

