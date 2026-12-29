"""Regression tests for security hardening, URL feature fixes, Layer 3 isolation, and report sync."""
from __future__ import annotations

import csv
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from src import features, layer2_inspector as web, layer3
from src.feedback_pipeline import (
    add_user_feedback,
    get_approved_user_feedback,
    update_feedback_status,
    verify_model_integrity,
    write_model_manifest,
)

ROOT = Path(__file__).resolve().parents[1]


class TestFeatureAndDomainFixes(unittest.TestCase):
    def test_multipart_tlds_and_root_domains(self):
        sub, sld, tld, cnt = features.split_domain_parts("google.co.in")
        self.assertEqual((sub, sld, tld, cnt), ("", "google", "in", 0))
        sub2, sld2, tld2, cnt2 = features.split_domain_parts("shop.amazon.com.br")
        self.assertEqual((sub2, sld2, tld2, cnt2), ("shop", "amazon", "br", 1))
        self.assertEqual(features.extract_registered_domain("0efbd9f.wcomhost.com"), "wcomhost.com")
        self.assertEqual(features.extract_registered_domain("000o8dc.wcomhost.com"), "wcomhost.com")

    def test_brand_boundary_no_substring_false_positive(self):
        idx = features.FEATURE_NAMES.index("brand_in_subdomain_or_path")
        # 'chase' inside 'purchase' and 'vib' inside 'vibe' must NOT trigger brand abuse
        self.assertEqual(features.extract_url_features("https://shop.example.org/purchase/vibe")[idx], 0.0)
        # Actual brand tokens in subdomain/path MUST still trigger
        self.assertEqual(features.extract_url_features("https://paypal-verify.evil.org/login")[idx], 1.0)
        self.assertEqual(features.extract_url_features("https://evil.org/vietcombank/login")[idx], 1.0)

    def test_tracking_query_stripping_keeps_non_tracking_and_url_params(self):
        self.assertEqual(
            features.canonicalize_url_for_ml("https://example.org/login?utm_source=share&fbclid=123"),
            "example.org/login",
        )
        # Preserve non-default ports & regular query values (backward compatibility)
        self.assertEqual(
            features.canonicalize_url_for_ml("https://example.org.:443/a:443?q=:443"),
            "example.org/a:443?q=:443",
        )
        # Preserve utm param if value embeds a URL (potential open redirect)
        self.assertIn(
            "http",
            features.canonicalize_url_for_ml("https://example.org/?utm_source=http://evil.com"),
        )

    def test_idn_greek_cyrillic_and_punycode_homograph_detected(self):
        # Greek omicron/alpha, Cyrillic 'а', and Punycode xn-- spoofs must score 1.0
        for host, expected_brand in [
            ("g\u03bf\u03bfgle.com", "google"),
            ("f\u03b1cebook.com", "facebook"),
            ("p\u0430ypal.com", "paypal"),
            ("vietc\u03bfmbank.com.vn", "vietcombank"),
            ("xn--ggle-0nda.com", "google"),
            ("xn--fcebook-1lf.com", "facebook"),
            ("xn--pypal-4ve.com", "paypal"),
            ("xn--vietcmbank-lqh.com.vn", "vietcombank"),
        ]:
            match = features.detect_domain_typosquat(host)
            self.assertIsNotNone(match, f"Missed IDN homograph: {host}")
            self.assertEqual(match[0], expected_brand)
            self.assertGreaterEqual(match[1], 0.99)
        # Clean official ASCII domains must remain unaffected
        self.assertIsNone(features.detect_domain_typosquat("google.com"))
        self.assertIsNone(features.detect_domain_typosquat("vietcombank.com.vn"))


class TestLayer2SecurityFixes(unittest.TestCase):
    def test_dual_stack_ipv6_private_record_blocked(self):
        # Public IPv4 alongside loopback IPv6 must be blocked as private
        fake_infos = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 0, 0, 0)),
        ]
        with patch.object(web.socket, "getaddrinfo", return_value=fake_infos):
            ip_str, is_private = web._check_dns("dualstack.example")
        self.assertTrue(is_private)
        self.assertEqual(ip_str, "::1")

    def test_non_web_port_blocked_before_dns(self):
        with patch.object(web, "_check_dns") as dns:
            rep = web.inspect_url_layer2("http://example.org:6379/")
        self.assertFalse(rep.has_web_data)
        self.assertTrue(rep.fetch_error)
        dns.assert_not_called()

    def test_redirect_blocks_non_web_port_and_pins_ip(self):
        pinned: dict[str, str] = {}
        handler = web._PublicRedirect(pinned)
        with self.assertRaises(URLError):
            handler.redirect_request(None, None, 302, "", {}, "http://example.org:22/")
        with patch.object(web, "_check_dns", return_value=("93.184.216.34", False)), \
             patch.object(web.HTTPRedirectHandler, "redirect_request", return_value="ok"):
            res = handler.redirect_request(None, None, 302, "", {}, "https://target.example.org/page")
        self.assertEqual(res, "ok")
        self.assertEqual(pinned.get("target.example.org"), "93.184.216.34")

    def test_text_input_named_password_detected_as_sensitive(self):
        parsed = web.analyze_webpage_content(
            '<form><input type="text" name="password"></form>',
            "https://example.org/",
        )
        self.assertTrue(parsed["has_sensitive_input"])

    def test_combine_checks_landing_host_after_redirect(self):
        rep = web.Layer2Report(
            url="https://redirector.example.org/",
            hostname="redirector.example.org",
            final_url="https://phish-demo.pages.dev/login",
            resolved_ip="93.184.216.34",
            ssl_valid=True,
            http_status=200,
            html_length=500,
            layer2_ml_prob=0.10,
            layer2_rule_risk=0.20,
        )
        # Landing on shared free hosting (pages.dev) must preserve high p1
        score = web.combine_two_layers(0.85, rep, meta_model=None)
        self.assertGreaterEqual(score, 0.85)


class TestLayer3AndReportSync(unittest.TestCase):
    def test_www_redirect_keeps_official_brand_match(self):
        rep = web.Layer2Report(
            url="https://vietcombank.com.vn/",
            hostname="vietcombank.com.vn",
            final_url="https://www.vietcombank.com.vn/",
            resolved_ip="93.184.216.34",
            ssl_valid=True,
            http_status=200,
            html_length=1000,
            layer2_ml_prob=0.05,
            layer2_rule_risk=0.0,
        )
        view = dict(assets=0, text="Trang chủ ngân hàng", sensitive=0, actions=[], png=b"")
        with patch.object(layer3, "identify", return_value={"vietcombank": (0.95, 0.97)}), \
             patch.object(layer3, "intent", return_value=(0.10, False)), \
             patch.object(layer3, "fusion", return_value=0.05):
            ev = layer3.assess(view, rep, p1=0.35, base=0.30, threshold=0.47)
        self.assertLess(ev.score, 0.30)

    def test_live_ood_csv_verdicts_match_current_policy(self):
        with (ROOT / "outputs/clean_eval/live_ood_verified.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        summary = json.loads((ROOT / "outputs/clean_eval/summary.json").read_text(encoding="utf-8"))
        thr = float(summary["live_ood_meta"].get("threshold_used", web.DEFAULT_THRESHOLD))
        counts = {"high": 0, "review": 0, "low": 0, "unverified": 0}
        for row in rows:
            p1 = float(row["p1_url"])
            p2 = float(row["p2_ml"]) if row["p2_ml"] else None
            rule = float(row["rule_risk"])
            fin = float(row["final_prob"])
            has_web = row["has_web_data"] == "True"
            ssl_raw = row.get("ssl_valid", "True")
            ssl_val = True if ssl_raw == "True" else (False if ssl_raw == "False" else None)
            hard_alert = row.get("hard_security_alert", "False") == "True"
            rep = web.Layer2Report(
                url="https://sample.invalid/",
                hostname="sample.invalid",
                resolved_ip="93.184.216.34" if has_web else "",
                ssl_valid=ssl_val,
                http_status=200 if has_web else None,
                html_length=int(float(row["html_length"])),
                layer2_ml_prob=p2,
                layer2_rule_risk=rule,
                hard_security_alert=hard_alert,
            )
            expected = web.verdict_level(fin, p1, rep, thr)
            self.assertEqual(row["verdict"], expected, f"Mismatch on sample_id={row.get('sample_id') or row.get('url')}")
            counts[expected] += 1
        self.assertEqual(summary["live_ood_meta"]["verdict_counts"], counts)


class TestFeedbackLoopAndIntegrity(unittest.TestCase):
    def test_feedback_approval_lifecycle_preserves_curated_seeds(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fb_path = Path(tmpdir) / "feedback_urls.csv"
            fb_path.write_text(
                "url,sub_type,source,saved_at\nhttps://example.org/,benign,tranco,2026-01-01 00:00:00\n",
                encoding="utf-8",
            )
            add_user_feedback("https://example.org/", "phishing", fb_path)
            # Pending feedback is NOT returned for training until explicitly approved
            self.assertEqual(len(get_approved_user_feedback(fb_path)), 0)
            self.assertTrue(update_feedback_status("https://example.org/", "approved", fb_path))
            approved = get_approved_user_feedback(fb_path)
            self.assertEqual(len(approved), 1)
            self.assertEqual(approved.iloc[0]["sub_type"], "phishing")
            # Original curated Tranco row remains intact
            raw = fb_path.read_text(encoding="utf-8")
            self.assertIn("tranco", raw)

    def test_model_manifest_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mdir = Path(tmpdir)
            fake_model = mdir / "meta_stacker.joblib"
            fake_model.write_bytes(b"original-model-bytes")
            write_model_manifest(mdir, policy_version="test", filenames=("meta_stacker.joblib",))
            ok, _ = verify_model_integrity(fake_model)
            self.assertTrue(ok)
            # Tamper with file -> SHA-256 verification MUST reject
            fake_model.write_bytes(b"tampered-model-bytes")
            ok_after, msg = verify_model_integrity(fake_model)
            self.assertFalse(ok_after)
            self.assertIn("SHA-256", msg)

    def test_brand_signatures_registered_in_layer3_domains(self):
        refs = json.loads((ROOT / "models/brand_signatures.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(refs), 10)
        for brand in refs:
            self.assertIn(brand, layer3.DOMAINS, f"Brand '{brand}' missing from layer3.DOMAINS")


if __name__ == "__main__":
    unittest.main()
