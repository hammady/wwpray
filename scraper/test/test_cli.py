import unittest
from unittest.mock import patch

from click.testing import CliRunner

import cli
from sources.bases.base import Source
from sources.bases.html import HTMLSource


class FakeSource(Source):
    def __init__(self):
        super().__init__("Fake", timezone="America/Toronto")

    def request(self):
        pass

    def parse(self):
        iqamas = self.generate_iqamas_output(["6:00 AM", "1:00 PM", "3:00 PM", "5:00 PM", "oops"])
        jumas = ["1:30 PM"]
        return iqamas, jumas, self.parse_jumas(jumas)


class FakeHTMLSource(HTMLSource):
    def __init__(self):
        super().__init__("FakeHTML", url="https://example.org", timezone="America/Toronto", headers={})

    def request(self):
        self._response = type("Response", (), {"text": "<p>hi</p>"})()

    def parse(self):
        super().parse()
        return {}, [], []


class TestCLI(unittest.TestCase):
    def invoke(self, *args):
        fake = type("Fake", (), {"FakeSource": FakeSource, "FakeHTMLSource": FakeHTMLSource})
        with patch.dict("sys.modules", {"sources": fake}):
            result = CliRunner().invoke(cli.main, args)
        self.assertEqual(0, result.exit_code, result.output)
        return result.output

    def test_prints_local_times(self):
        output = self.invoke("-s", "FakeSource")
        self.assertIn("fajr     6:00 AM  <-  6:00 AM", output)
        self.assertIn("isha     ??:?? (unparsed)  <-  oops", output)
        self.assertIn("1:30 PM  <-  1:30 PM", output)

    def test_dump_html(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            self.assertIn("Dumped fetched HTML to FakeHTML.html", self.invoke("-s", "FakeHTMLSource", "-d"))
            with open("FakeHTML.html") as f:
                self.assertEqual("<p>hi</p>", f.read())
        self.assertIn("--dump-html ignored", self.invoke("-s", "FakeSource", "-d"))

    def test_parsing_without_a_response(self):
        source = FakeHTMLSource()
        source._response = None
        with self.assertRaisesRegex(Exception, "No response set"):
            HTMLSource.parse(source)
