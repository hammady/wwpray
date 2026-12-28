import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import handler


class FakeSource:
    name = "Fake"
    display_name = "Fake Masjid"
    website = "https://example.org"
    address = "1 Main St"
    latitude = 1.0
    longitude = 2.0
    attribution = {"text": "credit"}
    directions = "Fake Masjid, 1 Main St"
    requests = 0

    def request(self):
        type(self).requests += 1

    def parse(self):
        return {"fajr": {"time": "6:00 AM"}}, ["1:00 PM"], [64800]


class BrokenSource(FakeSource):
    name = "Broken"
    attribution = None
    directions = None

    def parse(self):
        raise Exception("layout changed")


ENV = {"SOURCES": "FakeSource", "S3_BUCKET": "bucket"}
CONTEXT = SimpleNamespace(function_name="test")


@patch("tenacity.nap.time.sleep")  # no waiting between retries
class TestHandler(unittest.TestCase):
    def setUp(self):
        FakeSource.requests = BrokenSource.requests = 0
        self.uploaded = None
        self.s3 = MagicMock()
        self.s3.upload_file.side_effect = self.keep_upload

    def keep_upload(self, Filename, Bucket, Key):
        with open(Filename) as f:
            self.uploaded = (Bucket, Key, json.load(f))

    def run_handler(self, env):
        fake_sources = SimpleNamespace(FakeSource=FakeSource, BrokenSource=BrokenSource)
        with patch.dict(os.environ, env, clear=True), \
                patch.dict("sys.modules", {"sources": fake_sources}), \
                patch.object(handler, "boto3_client", return_value=self.s3):
            return handler.run({}, CONTEXT)

    def test_uploads_what_was_scraped(self, sleep):
        self.assertEqual("Scraped 1 out of 1 sources", self.run_handler(ENV))
        bucket, key, data = self.uploaded
        self.assertEqual(("bucket", "data/scraped.json"), (bucket, key))
        masjid = data["masjids"]["Fake"]
        self.assertEqual(["1:00 PM"], masjid["jumas"])
        self.assertEqual({"text": "credit"}, masjid["attribution"])
        self.assertEqual("Fake Masjid, 1 Main St", masjid["directions"])

    def test_one_broken_source_does_not_stop_the_others(self, sleep):
        with self.assertRaisesRegex(Exception, "1 out of 2 sources failed"):
            self.run_handler({**ENV, "SOURCES": "FakeSource,BrokenSource"})
        _, _, data = self.uploaded
        self.assertIn("iqamas", data["masjids"]["Fake"])
        self.assertNotIn("iqamas", data["masjids"]["Broken"])
        self.assertNotIn("attribution", data["masjids"]["Broken"])
        self.assertNotIn("directions", data["masjids"]["Broken"])
        self.assertEqual(3, BrokenSource.requests)  # retried

    def test_sources_listed_one_per_line(self, sleep):
        # how serverless.yml's folded block reaches the environment
        result = self.run_handler({**ENV, "SOURCES": "FakeSource, FakeSource,"})
        self.assertEqual("Scraped 2 out of 2 sources", result)

    def test_missing_configuration(self, sleep):
        with self.assertRaisesRegex(Exception, "No SOURCES set"):
            self.run_handler({"S3_BUCKET": "bucket"})
        with self.assertRaisesRegex(Exception, "No S3 bucket set"):
            self.run_handler({"SOURCES": "FakeSource"})
