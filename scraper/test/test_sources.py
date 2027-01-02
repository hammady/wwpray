"""Runs every source's parser against a minimal copy of what its website returns."""
import json
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

from zoneinfo import ZoneInfo

import sources
from sources.bases.base import Source
from sources.bases.masjidal import MasjidalSource

TORONTO = ZoneInfo("America/Toronto")
# a Tuesday in winter (UTC-5), so that expected times never depend on today
NOW = datetime(2026, 12, 8, 9, 0, tzinfo=TORONTO)
PRAYERS = ["fajr", "zuhr", "asr", "maghrib", "isha"]
TIMES = ["6:45 AM", "1:00 PM", "3:30 PM", "4:47 PM", "7:30 PM"]


def utc(hour, minute):
    return (hour + 5) * 3600 + minute * 60


class SourceTestCase(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(Source, "_get_current_time_in_timezone", return_value=NOW)
        patcher.start()
        self.addCleanup(patcher.stop)

    def parse(self, source, text=None, payload=None):
        source._response = MagicMock(text=text)
        source._response.json.return_value = payload
        iqamas, jumas, seconds = source.parse()
        self.assertEqual(list(iqamas), PRAYERS)
        self.assertEqual(len(jumas), len(seconds))
        return iqamas, jumas, seconds

    def assert_times(self, iqamas, expected=TIMES):
        self.assertEqual([iqama["time"] for iqama in iqamas.values()], expected)
        self.assertNotIn(None, [iqama["seconds_since_midnight_utc"] for iqama in iqamas.values()])


class TestHTMLSources(SourceTestCase):
    def test_aric(self):
        rows = "".join(f"<tr><td>{name}</td><td> {time} </td></tr>" for name, time in zip(PRAYERS, TIMES))
        html = f"""
            <div class="et_pb_module et_pb_code et_pb_code_0"><div><table><tbody>{rows}</tbody></table></div></div>
            <div class="et_pb_module et_pb_text et_pb_text_4"><div><table><tbody>
              <tr><td>Jumaa</td><td>Khutbah</td><td>Jammah</td></tr>
              <tr><td>1st</td><td>1:05 pm</td><td>1:25 pm</td></tr>
            </tbody></table></div></div>"""
        iqamas, jumas, seconds = self.parse(sources.ArRehmanSource(), text=html)
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["1st: Khutbah: 1:05 pm - Jammah: 1:25 pm"])
        self.assertEqual(seconds, [utc(13, 5)])

    def test_darfoundation(self):
        names = ["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"]
        cells = "".join(
            f'<div class="ew-ptgrid-cell"><div class="name">{name}</div><div class="iqamah">{time}</div></div>'
            for name, time in zip(names, TIMES))
        shuruq = '<div class="ew-ptgrid-cell"><div class="name">Shuruq</div></div>'
        jumuah = '<div class="ew-ptgrid-jummah"><div class="ses"><span class="v">1:15 PM</span></div></div>'
        iqamas, jumas, seconds = self.parse(sources.DarFoundationSource(), text=cells + shuruq + jumuah)
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["First Prayer: 1:15 PM"])
        self.assertEqual(seconds, [utc(13, 15)])

        with self.assertRaisesRegex(Exception, "No jumuah times"):
            self.parse(sources.DarFoundationSource(), text=cells)

    def darularqam_html(self, maghrib):
        return f"""<div class="pagelayer-service-heading">Salah Timings:</div>
            <div class="pagelayer-service-text"><div>Fajr:&nbsp; 6:45 AM <br/> Zuhr: 1:00 PM <br/>
            <div>Asr: 3:30 PM</div><div>Magrib: {maghrib}</div><div>Isha: 7:30 PM</div>
            <div>First Jumma Salat:</div><div>Talk in English 12:20 pm</div><div>Arabic Khutba 12:40 pm</div>
            <div>2nd Jumma Salat</div><div>Talk in English 1:15 pm</div><div>Arabic Khutba 1:30 pm</div></div></div></div>"""

    def test_darularqam(self):
        iqamas, jumas, seconds = self.parse(
            sources.DarulArqamSource(), text=self.darularqam_html("3 Minutes after sunset"))
        self.assertEqual([iqama["time"] for iqama in iqamas.values()],
                         TIMES[:3] + ["3 Minutes after sunset", TIMES[4]])
        self.assertIsNone(iqamas["maghrib"]["seconds_since_midnight_utc"])
        self.assertEqual(jumas, [
            "First Prayer: Arabic Khutbah 12:40 pm (English talk 12:20 pm)",
            "Second Prayer: Arabic Khutbah 1:30 pm (English talk 1:15 pm)"])
        self.assertEqual(seconds, [utc(12, 40), utc(13, 30)])

        page = self.darularqam_html("4:50 pm")
        for text, error in [
                ("<p>moved</p>", "No salah timings"),
                (page.replace("Asr:", "Afternoon:"), "Could not read the iqamas"),
                (page.replace("Arabic Khutba 1:30 pm", "soon"), "No Second jumuah khutbah"),
                (page.replace("Salat", "Time"), "No jumuah times")]:
            with self.subTest(error), self.assertRaisesRegex(Exception, error):
                self.parse(sources.DarulArqamSource(), text=text)

    def rahmat_html(self, maghrib):
        times = ["6:30", "1:40", "3:15", maghrib, "7:00"]
        rows = "".join(f"<tr><td>{name.title()}</td><!-- <td>9:99</td> --><td> {time}</td></tr>"
                       for name, time in zip(PRAYERS, times))
        rows += "".join(f"<tr><td>Jumma {n}</td><td>Khutba: {k}<br />Iqama: {i}</td></tr>"
                        for n, k, i in [(1, "12:30", "1:00"), (2, "1:30", "2:00")])
        return f'<table class="prayer-times-table">{rows}</table>'

    def test_rahmat(self):
        iqamas, jumas, seconds = self.parse(
            sources.RahmatSource(), text=self.rahmat_html("Sunset + 3 Mins"))
        self.assertEqual([iqama["time"] for iqama in iqamas.values()],
                         ["6:30 AM", "1:40 PM", "3:15 PM", "Sunset + 3 Mins", "7:00 PM"])
        self.assertIsNone(iqamas["maghrib"]["seconds_since_midnight_utc"])
        self.assertEqual(iqamas["fajr"]["seconds_since_midnight_utc"], utc(6, 30))
        self.assertEqual(jumas, [
            "First Prayer: Khutbah 12:30 PM (Iqama 1:00 PM)",
            "Second Prayer: Khutbah 1:30 PM (Iqama 2:00 PM)"])
        self.assertEqual(seconds, [utc(12, 30), utc(13, 30)])

        page = self.rahmat_html("4:50")
        for text, error in [
                ("<p>moved</p>", "No fajr, zuhr"),
                (page.replace("Asr", "Afternoon"), "No asr iqama"),
                (page.replace("Khutba: 1:30", "soon"), "Could not read jumma 2"),
                (page.replace("Jumma", "Friday"), "No jumuah times")]:
            with self.subTest(error), self.assertRaisesRegex(Exception, error):
                self.parse(sources.RahmatSource(), text=text)

    def rowdah_html(self, maghrib_iqamah):
        def row(name, start, iqamah):
            return f"<tr><td>{name}</td><td>{start}</td><th>{iqamah}</th></tr>"
        return "<table>" + "".join([
            '<tr><td colspan="3">SUNDAY</td></tr>',
            row("SALAH", "START", "IQAMAH"),
            row("FAJR", "6:08", "6:45"), row("SUNRISE", "7:51", "&nbsp;"),
            row("ZUHR", "12:20", "1:00"), row("ASR", "3:07", "3:30"),
            row("MAGHRIB<br/><font>TOMORROW</font>", "4:49", maghrib_iqamah), row("ISHA", "6:16", "7:30"),
            row("JUMMAH", "KHUTBAH", "IQAMAH"),
            row("FIRST", "11:45", "12:15"), row("SECOND", "1:10", "1:30"), row("THIRD", "&nbsp;", "&nbsp;"),
        ]) + "</table>"

    def test_rowdah(self):
        self.assertEqual(sources.RowdahSource()._url,
                         "https://restless-frog-9831.taimur9009.workers.dev/?masjid=RWC003")

        # the second time of a cell is tomorrow's
        iqamas, jumas, seconds = self.parse(
            sources.RowdahSource(), text=self.rowdah_html("4:47<br/><font>4:48</font>"))
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["First Prayer: Khutbah 11:45 AM, Iqamah 12:15 PM",
                                 "Second Prayer: Khutbah 1:10 PM, Iqamah 1:30 PM"])
        self.assertEqual(seconds, [utc(11, 45), utc(13, 10)])

        page = self.rowdah_html("4:47")
        for text, error in [
                (page.replace("3:30", "soon"), "No Asr iqama"),
                (page.replace("FIRST", "x").replace("SECOND", "y"), "No jumuah times")]:
            with self.subTest(error), self.assertRaisesRegex(Exception, error):
                self.parse(sources.RowdahSource(), text=text)

    def test_icco(self):
        names = ["fajr", "dhuhr", "asr", "maghrib", "isha"]
        prayers = "".join(
            f'<div class="prayer-time prayer-{name}"><span class="prayer-jamaat">{time}</span></div>'
            for name, time in zip(names, TIMES))
        headings = ["Jumuah", "1st Jumuah", "1:00 PM", "2nd Jumuah", "2:00 PM", "Footer"]
        jumuah = '<div data-id="cbd0f0f">' + "".join(f"<h2>{h}</h2>" for h in headings) + "</div>"
        iqamas, jumas, seconds = self.parse(sources.ICCOSource(), text=prayers + jumuah)
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["1st Jumuah 1:00 PM", "2nd Jumuah 2:00 PM"])
        self.assertEqual(seconds, [utc(13, 0), utc(14, 0)])

    def test_mwcanada(self):
        def box(label, value):
            return (f'<div class="e-con"><h2 class="elementor-heading-title">{label}</h2>'
                    f'<p class="elementor-heading-title">{value}</p></div>')
        labels = ["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"]
        prayers = "".join(box(label, value) for label, value in zip(labels, TIMES[:3] + ["Sunset", TIMES[4]]))
        page = (prayers + box("Friday Salah - 1st Jummah", "1:00 PM")
                + box("Friday Salah - 2nd Jummah", "1:45 PM")
                + '<div class="e-con"><h2 class="elementor-heading-title">Announcements</h2></div>')
        iqamas, jumas, seconds = self.parse(sources.MWCanadaSource(), text=page)
        self.assertEqual([iqama["time"] for iqama in iqamas.values()],
                         TIMES[:3] + ["Sunset", TIMES[4]])
        self.assertIsNone(iqamas["maghrib"]["seconds_since_midnight_utc"])
        self.assertEqual(jumas, ["First Prayer: 1:00 PM", "Second Prayer: 1:45 PM"])
        self.assertEqual(seconds, [utc(13, 0), utc(13, 45)])

        for text, error in [
                (page.replace("Asr", "Afternoon"), "No asr iqama"),
                (page.replace("Jummah", "Talk"), "No jumuah times")]:
            with self.subTest(error), self.assertRaisesRegex(Exception, error):
                self.parse(sources.MWCanadaSource(), text=text)

    def test_mnn(self):
        # rows as on the live page: a name cell, then a td.time cell
        names = ["Fajr", "Sunrise", "Zuhr", "'Asr", "Maghrib", "'Ishaa"]
        cells = [TIMES[0], "7:40 AM"] + TIMES[1:]
        table = "".join(f'<tr><td>{name}</td> <td class="time">{time}</td></tr>' for name, time in zip(names, cells))
        html = f"""<body><table>{table}</table>
            <div class="mnn-jumas"><div class="jumas-title">MNN Masjid:</div><div class="juma">1st: 1:15PM</div></div>
            <div class="comm-center-jumas"><div class="jumas-title">Gym:</div><div class="juma">1st: 1:30PM</div></div>
            </body>"""
        iqamas, jumas, seconds = self.parse(sources.MNNexusSource(), text=html)
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["MNN Masjid: 1st: 1:15PM", "Gym: 1st: 1:30PM"])
        self.assertEqual(seconds, [utc(13, 15), utc(13, 30)])

    def weic_html(self, prayers):
        rows = "".join(
            f'<tr><th class="prayerName">{name}</th><td class="jamah">{time}</td></tr>'
            for name, time in prayers)
        return f"""<table class="dptTimetable"><tr><th>Prayer</th></tr>{rows}</table>
            <h1>Friday Prayer</h1><table><tbody>
              <tr><td>1st Jumuah</td><td>1:00 PM</td></tr>
            </tbody></table>"""

    def test_weic(self):
        prayers = [("Fajr", TIMES[0]), ("Sunrise", "7:40 AM"),
                   ("Zuhr", f"<span>{TIMES[1]}</span><span>2:00 PM</span>"),
                   ("Asr", TIMES[2]), ("Maghrib", TIMES[3]), ("Isha", TIMES[4])]
        iqamas, jumas, seconds = self.parse(sources.WEICSource(), text=self.weic_html(prayers))
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["1st Jumuah - 1:00 PM"])
        self.assertEqual(seconds, [utc(13, 0)])

        with self.assertRaisesRegex(Exception, "not found for: zuhr, asr, maghrib, isha"):
            self.parse(sources.WEICSource(), text=self.weic_html(prayers[:2]))


class TestJSONSources(SourceTestCase):
    def test_alfarooq(self):
        today = {f"{prayer}_jamah": time for prayer, time in zip(
            PRAYERS, ["06:45:00", "13:00:00", "15:30:00", "16:47:00", "19:30:00"])}
        monthly = MagicMock(text="""<figure class="wp-block-table"><table><tbody>
            <tr><td>First Jumuah</td><td>1:00 PM</td></tr></tbody></table></figure>""")
        with patch("sources.alfarooq.requests_get", return_value=monthly):
            iqamas, jumas, seconds = self.parse(sources.AlfarooqSource(), payload=[today])
        self.assert_times(iqamas, [time.lower() for time in TIMES])
        self.assertEqual(jumas, ["First Jumuah: 1:00 PM"])
        self.assertEqual(seconds, [utc(13, 0)])
        monthly.raise_for_status.assert_called_once()

    def test_darultaqwa(self):
        iqama = dict(zip(["fajr", "dhuhr", "asr", "maghrib", "isha"], TIMES), jumah="1:50PM")
        payload = {"data": {
            "listIqamaTimes": {"data": [{"iqamaTime": iqama}]},
            "listAzanTimes": {"data": [{"azaanTime": {"jumah": "1:30PM"}}]},
        }}
        iqamas, jumas, seconds = self.parse(sources.DarulTaqwaSource(), payload=payload)
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["Azaan: 1:30PM, Iqama: 1:50PM"])
        self.assertEqual(seconds, [utc(13, 30)])

    def test_masjidal(self):
        iqama = dict(zip(PRAYERS, TIMES), jummah1="1:00 PM")
        source = MasjidalSource(masjid_id="abc", timezone="America/Toronto", extra_jumas=["3:30 PM"])
        iqamas, jumas, _ = self.parse(source, payload={"status": "success", "data": {"iqama": iqama}})
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["First Prayer: 1:00 PM", "Second Prayer: 3:30 PM"])

        with self.assertRaisesRegex(Exception, "status: error, message: nope"):
            self.parse(source, payload={"status": "error", "message": "nope"})

    def test_masjidal_widget(self):
        source = sources.HICCSource()
        self.assertTrue(source._url.endswith("/timings?start_date=2026-12-08&end_date=2026-12-08"))
        self.assertEqual(source._headers["Origin"], "https://miltonmasjid.com")

        def payload(**iqamah):
            return {"data": {"timings": [{"iqamah": iqamah}]}}

        iqama = dict(zip(PRAYERS, TIMES), jummah1="1:00 PM", jummah2="2:00 PM", jummah3="N/A")
        iqamas, jumas, seconds = self.parse(source, payload=payload(**iqama))
        self.assert_times(iqamas)
        self.assertEqual(jumas, ["First Prayer: 1:00 PM", "Second Prayer: 2:00 PM"])
        self.assertEqual(seconds, [utc(13, 0), utc(14, 0)])

        for bad, error in [
                ({"data": {"timings": []}}, "No timings for today"),
                (payload(**dict(iqama, asr="N/A")), "for: asr"),
                (payload(**dict(iqama, jummah1="N/A", jummah2="")), "No jumuah times")]:
            with self.subTest(error), self.assertRaisesRegex(Exception, error):
                self.parse(source, payload=bad)

    def test_tma(self):
        day_of_year = NOW.timetuple().tm_yday
        earlier = dict(zip(["fajr", "dhuhr", "asr", "maghrib", "isha"], TIMES))
        # today only changes Isha, the rest carries over from an earlier day
        days = {str(day_of_year - 3): earlier, str(day_of_year): {"isha": "8:00 PM"}}
        jumas_payload = [{"timeDesc": "1:00 PM", "locationDesc": "Main hall"},
                         {"timeDesc": "2:00 PM", "locationDesc": ""}]
        for klass in [sources.AlfalahSource, sources.MICSource, sources.ShalimarSource]:
            with self.subTest(klass.__name__):
                payload = {"masjid": {"iqamas": days, "jumas": jumas_payload}}
                iqamas, jumas, seconds = self.parse(klass(), payload=payload)
                self.assert_times(iqamas, TIMES[:4] + ["8:00 PM"])
                self.assertEqual(jumas, ["1:00 PM - Main hall", "2:00 PM"])
                self.assertEqual(seconds, [utc(13, 0), utc(14, 0)])

    def test_tma_without_all_five_prayers(self):
        for days in [{}, {"5": {"fajr": "6:00 AM"}}]:
            with self.assertRaisesRegex(Exception, "No iqamas found"):
                self.parse(sources.MICSource(), payload={"masjid": {"iqamas": days, "jumas": []}})

    def test_tma_wraps_around_the_new_year(self):
        days = {"1": {"fajr": TIMES[0]}, "366": dict(zip(["dhuhr", "asr", "maghrib", "isha"], TIMES[1:]))}
        with patch.object(Source, "_get_current_time_in_timezone",
                          return_value=datetime(2026, 1, 1, 9, 0, tzinfo=TORONTO)):
            iqamas, _, _ = self.parse(sources.MICSource(), payload={"masjid": {"iqamas": days, "jumas": []}})
        self.assert_times(iqamas)

    def test_alezz_uses_the_masjidbox_api(self):
        source = sources.AlEzzSource()
        self.assertIn("/masjids/msj_", source._url)
        self.assertEqual(source.attribution["url"], "https://masjidbox.com")


class TestBaseSource(SourceTestCase):
    def test_every_source_has_the_metadata_the_site_needs(self):
        for name in dir(sources):
            if not name.endswith("Source"):
                continue
            with self.subTest(name):
                source = getattr(sources, name)()
                for attribute in ["name", "display_name", "website", "address", "latitude", "longitude"]:
                    self.assertTrue(getattr(source, attribute), attribute)

    def test_request(self):
        source = Source("test", url="https://example.org", timezone="America/Toronto")
        source._http_method = MagicMock()
        source.request()
        source._http_method.assert_called_once_with(
            "https://example.org", headers={}, data=None, timeout=(3.05, 6))
        source._response.raise_for_status.assert_called_once()

    def test_invalid_use(self):
        with self.assertRaisesRegex(Exception, "No URL set"):
            Source("test").request()
        with self.assertRaises(ValueError):
            Source("test", http_method="PUT")
        with self.assertRaises(NotImplementedError):
            Source("test").parse()
        with self.assertRaisesRegex(Exception, "Expected 5 iqama times, got 1"):
            Source("test", timezone="America/Toronto").generate_iqamas_output(["1:00 PM"])

    def test_parsers_refuse_to_run_without_a_response(self):
        for klass in [sources.ArRehmanSource, sources.AlfalahSource, sources.MICSource,
                      sources.DarulTaqwaSource, sources.AlEzzSource, sources.ISNACanadaSource,
                      sources.HICCSource]:
            with self.subTest(klass.__name__):
                source = klass()
                source._response = None
                with self.assertRaisesRegex(Exception, "No response set"):
                    source.parse()
