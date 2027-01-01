import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime

from zoneinfo import ZoneInfo

from sources.bases.masjidbox import MasjidBoxSource


def _day(date, jumuah=None, isha="19:30"):
    times = {"fajr": "06:45", "dhuhr": "13:00", "asr": "15:30", "maghrib": "16:47", "isha": isha}
    return {
        "date": date,
        "prayers": {name: {"athan": "00:00", "iqamah": time} for name, time in times.items()},
        "jumuah": jumuah,
    }


class TestMasjidBoxSource(unittest.TestCase):
    def setUp(self):
        now = datetime(2026, 12, 8, 9, 0, tzinfo=ZoneInfo("America/Toronto"))
        patcher = patch.object(MasjidBoxSource, "_get_current_time_in_timezone", return_value=now)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _source(self, days):
        source = MasjidBoxSource(masjid_id="msj_test", timezone="America/Toronto")
        source._response = MagicMock()
        source._response.json.return_value = {
            "data": days,
            "links": {"report": "https://example.org/report", "claim": "https://example.org/claim"},
        }
        return source

    def test_today_iqamas_and_next_jumuah(self):
        source = self._source([_day("2026-12-08"), _day("2026-12-11", jumuah=["13:00", "14:00"])])

        iqamas, jumas, jumas_seconds = source.parse()

        self.assertEqual(iqamas["zuhr"]["time"], "1:00 PM")
        self.assertEqual(iqamas["fajr"]["time"], "6:45 AM")
        self.assertEqual(jumas, ["First Prayer: 1:00 PM", "Second Prayer: 2:00 PM"])
        self.assertEqual(len(jumas_seconds), 2)
        self.assertEqual(source.attribution["report_url"], "https://example.org/report")
        self.assertEqual(source.attribution["claim_url"], "https://example.org/claim")

    def test_links_are_optional(self):
        source = self._source([_day("2026-12-08")])
        source._response.json.return_value = {"data": [_day("2026-12-08")]}

        source.parse()

        self.assertEqual(source.attribution["report_url"], "https://hub.masjidbox.com/report/msj_test")
        self.assertNotIn("claim_url", source.attribution)

    def test_missing_today_fails_the_source(self):
        with self.assertRaisesRegex(Exception, "No times for 2026-12-08"):
            self._source([_day("2026-12-09")]).parse()

    def test_missing_iqama_fails_the_source(self):
        with self.assertRaisesRegex(Exception, "No isha iqama"):
            self._source([_day("2026-12-08", isha=None)]).parse()
