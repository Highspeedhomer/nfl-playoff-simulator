"""Refresh failures must preserve the last validated dashboard."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from refresh_dashboard import active_season, refresh
from schedule import digest, timestamp


class RefreshTests(unittest.TestCase):
    def test_season_uses_pacific_calendar_and_pauses_offseason(self):
        self.assertEqual(active_season(timestamp("2027-01-10T10:00:00Z")), 2026)
        self.assertEqual(active_season(timestamp("2027-02-01T07:59:00Z")), 2026)
        self.assertIsNone(active_season(timestamp("2027-02-01T08:00:00Z")))
        self.assertEqual(active_season(timestamp("2027-09-07T15:00:00Z")), 2027)

    def test_validation_failure_preserves_published_html(self):
        now = timestamp("2026-12-15T16:00:00Z")

        def capture_stub(season, destination):
            destination.mkdir(parents=True)
            (destination / "snapshot.json").write_text(json.dumps({
                "cutoff": now.isoformat(),
                "games": {"game": {"status": "final"}},
            }))

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "outputs" / "playoff_dashboard.html"
            target.parent.mkdir()
            target.write_text("previous dashboard")
            with patch("refresh_dashboard.build_engine"), patch("refresh_dashboard.capture", capture_stub):
                with patch("refresh_dashboard.build_dashboard", side_effect=RuntimeError("invalid odds")):
                    with self.assertRaisesRegex(RuntimeError, "invalid odds"):
                        refresh(root, 2026, now)
            self.assertEqual(target.read_text(), "previous dashboard")
            self.assertFalse((target.parent / "dashboard_refresh.json").exists())

    def test_completed_season_waits_for_next_year(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "outputs" / "playoff_dashboard.html"
            target.parent.mkdir()
            target.write_text("final dashboard")
            (target.parent / "dashboard_refresh.json").write_text(json.dumps({
                "season": 2026, "remaining_games": 0, "dashboard_sha256": digest(target),
            }))
            with patch("refresh_dashboard.capture") as fetch:
                result = refresh(root, 2026, timestamp("2027-01-19T16:00:00Z"))
            fetch.assert_not_called()
            self.assertIn("regular season is complete", result)
