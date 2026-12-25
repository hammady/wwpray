from unittest import TestCase
from unittest.mock import MagicMock

from sources.isnacanada import ISNACanadaSource


def _response(result, code=200):
    response = MagicMock()
    response.json.return_value = {"success": True, "data": {"response": code, "result": result}}
    return response


class TestISNACanada(TestCase):
    times = {
        "fajr": "06:40:00", "dhuhr": "13:40:00", "asr": "15:30:00",
        "maghrib": "16:56:00", "isha": "19:30:00", "fajr_athan": "06:13:00"
    }
    location = {
        "id": "1235",
        "jummah2": {"prayer_time": "13:30:00"},
        "jummah1": {"prayer_time": "12:00:00"},
    }

    def test_parses_iqamas_and_jumas(self):
        source = ISNACanadaSource()
        source._http_method = MagicMock(side_effect=[
            _response({"times": self.times}), _response(self.location)])
        source.request()
        iqamas, jumas, jumas_seconds = source.parse()

        self.assertEqual(
            [iqama["time"] for iqama in iqamas.values()],
            ["6:40 AM", "1:40 PM", "3:30 PM", "4:56 PM", "7:30 PM"])
        self.assertEqual(jumas, ["First Prayer: 12:00 PM", "Second Prayer: 1:30 PM"])
        self.assertEqual(len(jumas_seconds), 2)

    def test_raises_when_there_is_no_data_for_the_date(self):
        source = ISNACanadaSource()
        source._http_method = MagicMock(return_value=_response(None, code=404))
        with self.assertRaises(Exception):
            source.request()
