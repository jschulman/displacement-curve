"""Tests for SEC contact UA externalization, consecutive-failure health gating, and agent surfaces."""

import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "normalizers"))


def _load_module(name, rel_path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel_path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestSecUserAgent(unittest.TestCase):
    def test_non_sec_host_uses_generic_repo_ua_without_env(self):
        from collectors.sec_ua import GENERIC_USER_AGENT, sec_user_agent

        with mock.patch.dict(os.environ, {}, clear=True):
            ua = sec_user_agent("https://www.federalreserve.gov/feeds/press_all.xml")
        self.assertEqual(ua, GENERIC_USER_AGENT)
        self.assertIn("https://github.com/jschulman/displacement-curve", ua)

    def test_sec_host_fails_loud_when_env_unset(self):
        from collectors.sec_ua import sec_user_agent

        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                sec_user_agent("https://data.sec.gov/api/xbrl/companyfacts/CIK0001467373.json")

    def test_sec_host_uses_sec_contact_ua_or_pai_contact_ua(self):
        from collectors.sec_ua import sec_user_agent

        with mock.patch.dict(os.environ, {"SEC_CONTACT_UA": "contact@example.test"}, clear=True):
            ua = sec_user_agent("https://data.sec.gov/api/xbrl/companyfacts/CIK0001467373.json")
        self.assertEqual(ua, "DisplacementCurve/1.0 (contact@example.test)")

        with mock.patch.dict(
            os.environ, {"PAI_CONTACT_UA": "DisplacementCurve/1.0 (alias@example.test)"}, clear=True
        ):
            ua2 = sec_user_agent("https://efts.sec.gov/LATEST/search-index")
        self.assertEqual(ua2, "DisplacementCurve/1.0 (alias@example.test)")

    def test_no_hardcoded_contact_email_or_continue_on_error_in_repo(self):
        # Construct forbidden needles dynamically so this test file itself stays clean.
        pat = re.compile(("pai" + "@") + "|" + ("continue-" + "on-error"))
        for folder in ("collectors", "normalizers", "scripts", ".github"):
            base = os.path.join(ROOT, folder)
            if not os.path.exists(base):
                continue
            for dirpath, _, filenames in os.walk(base):
                for fn in filenames:
                    if fn.endswith((".py", ".yml", ".yaml")):
                        fp = os.path.join(dirpath, fn)
                        with open(fp, encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                        self.assertIsNone(pat.search(content), f"Forbidden pattern in {fp}")


class TestValidateHardening(unittest.TestCase):
    def test_live_health_separates_last_checked_and_last_observed_plus_quarterly_health(self):
        import validate as V  # noqa: E402

        health = V.validate(prior_health={})
        self.assertEqual(health["schema_version"], "1.0")
        self.assertEqual(health["canary"], "displacement")
        self.assertTrue(health["ok"])
        self.assertTrue(health["last_checked"].endswith("Z"))
        self.assertIsNotNone(health["last_observed"])
        self.assertIn("quarterly_health", health)
        qh = health["quarterly_health"]
        self.assertIn("rev_per_employee", qh)
        self.assertIn("sec_workforce", qh)
        self.assertTrue(qh["sec_workforce"]["present"])
        for sig in health["signals"].values():
            self.assertIn("last_checked", sig)
            self.assertIn("last_observed", sig)
            self.assertIn("consecutive_failures", sig)
            self.assertIn("status", sig)

    def test_persisted_consecutive_failures_do_not_deadlock_recovery_unittest(self):
        import validate as V  # noqa: E402

        # Even if prior signal_health.json recorded 3 consecutive failures, a plain
        # data-integrity validate() call (without collector flags) evaluates data files
        # so daily.yml's pre-collection unittest step never blocks recovery.
        with mock.patch.object(
            V, "_load_prior_health", return_value={"signals": {"trends": {"consecutive_failures": 3}}}
        ):
            data_only = V.validate()
            self.assertEqual(data_only["gate"], "pass")
            # Passing collector_ok=['trends'] resets persisted failure count to 0.
            recovered = V.validate(gate_signals=["trends", "github"], collector_ok=["trends"])
            self.assertEqual(recovered["signals"]["trends"]["consecutive_failures"], 0)
            self.assertEqual(recovered["gate"], "pass")

    def test_consecutive_collector_failures_degrade_then_fail_at_three(self):
        import validate as V  # noqa: E402

        prior = {"signals": {"trends": {"consecutive_failures": 0}}}
        h1 = V.validate(gate_signals=["trends", "github"], collector_failed=["trends"], prior_health=prior)
        self.assertEqual(h1["signals"]["trends"]["consecutive_failures"], 1)
        self.assertEqual(h1["signals"]["trends"]["status"], "degraded")
        self.assertEqual(h1["gate"], "pass")

        h2 = V.validate(gate_signals=["trends", "github"], collector_failed=["trends"], prior_health=h1)
        self.assertEqual(h2["signals"]["trends"]["consecutive_failures"], 2)
        self.assertEqual(h2["signals"]["trends"]["status"], "degraded")
        self.assertEqual(h2["gate"], "pass")

        h3 = V.validate(gate_signals=["trends", "github"], collector_failed=["trends"], prior_health=h2)
        self.assertEqual(h3["signals"]["trends"]["consecutive_failures"], 3)
        self.assertEqual(h3["signals"]["trends"]["status"], "failing")
        self.assertFalse(h3["signals"]["trends"]["ok"])
        self.assertEqual(h3["gate"], "FAIL")
        self.assertIn("trends", h3["gating_failures"])

        # Recovery resets counter back to 0
        h4 = V.validate(gate_signals=["trends", "github"], collector_ok=["trends"], prior_health=h3)
        self.assertEqual(h4["signals"]["trends"]["consecutive_failures"], 0)
        self.assertEqual(h4["signals"]["trends"]["status"], "healthy")
        self.assertEqual(h4["gate"], "pass")


class TestAgentSurface(unittest.TestCase):
    def test_build_agent_surface_emits_schema_v1_and_canonical_urls(self):
        bas = _load_module("dc_build_agent_surface", "scripts/build_agent_surface.py")
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(os.path.join(ROOT, "data"), os.path.join(tmp, "data"))
            os.makedirs(os.path.join(tmp, "docs"), exist_ok=True)
            bas.build(base_dir=tmp, as_of=datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc))

            for rel in ("docs/llms.txt", "docs/v1/displacement.json", "docs/v1/displacement.md"):
                self.assertTrue(os.path.exists(os.path.join(tmp, rel)), f"Missing {rel}")

            with open(os.path.join(tmp, "docs", "v1", "displacement.json"), encoding="utf-8") as f:
                payload = json.load(f)
            self.assertEqual(payload["schema_version"], "1.0")
            self.assertEqual(payload["id"], "displacement")
            self.assertEqual(payload["canonical_url"], "https://jayschulman.com/canaries/displacement")
            self.assertEqual(payload["data_url"], "https://jayschulman.com/canaries/v1/displacement.json")
            self.assertEqual(payload["markdown_url"], "https://jayschulman.com/canaries/v1/displacement.md")
            self.assertIn("headline", payload)
            self.assertIn("provenance", payload)

            with open(os.path.join(tmp, "docs", "llms.txt"), encoding="utf-8") as f:
                llms_txt = f.read()
            self.assertIn("https://jayschulman.com/canaries/displacement", llms_txt)

            # Missing signal_health.json must emit 'unknown', never 'healthy'
            os.remove(os.path.join(tmp, "data", "composite", "signal_health.json"))
            bas.build(base_dir=tmp, as_of=datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc))
            with open(os.path.join(tmp, "docs", "v1", "displacement.json"), encoding="utf-8") as f:
                payload_no_health = json.load(f)
            self.assertEqual(payload_no_health["provenance"]["health"]["status"], "unknown")

            # Missing required composite index must fail loud
            os.remove(os.path.join(tmp, "data", "composite", "displacement_index.json"))
            with self.assertRaises(ValueError):
                bas.build(base_dir=tmp, as_of=datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc))


if __name__ == "__main__":
    unittest.main()
