"""The S3-triggered notification flow, with S3 and SES faked."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError

import handler
import stats

ENV = {"S3_BUCKET": "bucket", "CONTACT_LIST_NAME": "list",
       "EMAIL_FROM": "from@example.com", "EMAIL_TEMPLATE": "template"}
CONTEXT = SimpleNamespace(function_name="test")


class NotFoundException(Exception):
    pass


def client_error(code):
    return ClientError({"Error": {"Code": code, "Message": code}}, "operation")


def masjid(fajr):
    return {"display_name": "Masjid", "website": "https://example.org", "address": "1 Main St",
            "iqamas": {"fajr": {"time": fajr}}, "jumas": ["1:00 PM"], "last_updated": "2026-12-01T00:00:00"}


@patch("handler.time.sleep")
class TestRun(unittest.TestCase):
    def setUp(self):
        self.files = {"data/scraped.json": {"masjids": {"m1": masjid("6:30 AM")}},
                      "data/notified.json": {"masjids": {"m1": masjid("6:00 AM")}}}
        self.download_error = None
        self.s3 = MagicMock()
        self.s3.download_file.side_effect = self.download
        self.s3.upload_file.side_effect = self.upload
        self.s3.delete_object.side_effect = lambda Bucket, Key: self.files.pop(Key, None)
        self.ses = MagicMock()
        self.ses.exceptions = SimpleNamespace(NotFoundException=NotFoundException)
        self.ses.get_contact_list.return_value = {"Topics": []}
        self.ses.list_contacts.return_value = {"Contacts": [{"EmailAddress": "a@example.com"}]}

    def download(self, bucket, key, path):
        if key == "data/notified.json" and self.download_error:
            raise client_error(self.download_error)
        if key not in self.files:
            raise client_error("404")
        with open(path, "w") as f:
            json.dump(self.files[key], f)

    def upload(self, Filename, Bucket, Key):
        with open(Filename) as f:
            self.files[Key] = json.load(f)

    def run_handler(self, env=ENV):
        clients = {"s3": self.s3, "sesv2": self.ses}
        with patch.dict(os.environ, env, clear=True), \
                patch.object(handler, "boto3_client", side_effect=clients.__getitem__):
            return handler.run({}, CONTEXT)

    def recipients(self):
        return [call.kwargs["Destination"]["ToAddresses"][0] for call in self.ses.send_email.call_args_list]

    def test_emails_every_page_of_subscribers(self, sleep):
        self.ses.list_contacts.side_effect = [
            {"Contacts": [{"EmailAddress": "a@example.com"}], "NextToken": "next"},
            {"Contacts": [{"EmailAddress": "b@example.com"}]},
        ]
        self.run_handler()
        self.assertEqual(["a@example.com", "b@example.com"], self.recipients())
        self.assertEqual("next", self.ses.list_contacts.call_args.kwargs["NextToken"])
        sent = self.ses.send_email.call_args.kwargs
        data = json.loads(sent["Content"]["Template"]["TemplateData"])
        self.assertEqual("6:30 AM", data["iqamas"]["fajr"]["time"])
        self.assertEqual("m1", sent["ListManagementOptions"]["TopicName"])
        self.assertEqual("m1", self.ses.update_contact_list.call_args.kwargs["Topics"][0]["TopicName"])
        self.assertEqual("6:30 AM", self.files["data/notified.json"]["masjids"]["m1"]["iqamas"]["fajr"]["time"])
        self.assertEqual(["data/notified.json"], list(self.files))

    def test_stops_at_an_empty_page(self, sleep):
        self.ses.list_contacts.return_value = {"Contacts": [], "NextToken": "next"}
        self.run_handler()
        self.ses.send_email.assert_not_called()

    def test_no_changes_no_email(self, sleep):
        self.files["data/scraped.json"] = self.files["data/notified.json"]
        self.assertEqual("Changes: None", self.run_handler())
        self.ses.send_email.assert_not_called()
        self.assertEqual(["data/notified.json"], list(self.files))

    def test_updates_an_existing_topic_instead_of_duplicating_it(self, sleep):
        stored = {"Description": "Get email notifications for prayer time updates from this masjid",
                  "DefaultSubscriptionStatus": "OPT_OUT"}
        other = {"TopicName": "m2", "DisplayName": "Other", **stored}
        # SES returns fields we don't send, and the stored name can be out of date
        self.ses.get_contact_list.return_value = {"Topics": [
            {"TopicName": "m1", "DisplayName": "Old name", **stored, "SubscriptionManagement": "ENABLED"},
            other,
        ]}
        self.run_handler()
        topics = self.ses.update_contact_list.call_args.kwargs["Topics"]
        self.assertCountEqual(
            [{"TopicName": "m1", "DisplayName": "Masjid", **stored, "SubscriptionManagement": "ENABLED"}, other],
            topics)

    def test_first_run_creates_the_old_file_and_the_contact_list(self, sleep):
        self.download_error = "404"
        self.ses.get_contact_list.side_effect = NotFoundException()
        self.run_handler()
        self.ses.create_contact_list.assert_called_once()
        self.assertEqual(["a@example.com"], self.recipients())

    def test_other_download_errors_are_raised(self, sleep):
        self.download_error = "500"
        with self.assertRaises(ClientError):
            self.run_handler()
        self.s3.upload_file.assert_not_called()

    def test_send_all_to_replaces_the_subscribers(self, sleep):
        self.run_handler({**ENV, "SEND_ALL_TO": "dev@example.com"})
        self.assertEqual(["dev@example.com"], self.recipients())
        self.ses.list_contacts.assert_not_called()

    def test_retries_when_throttled(self, sleep):
        self.ses.send_email.side_effect = [client_error("TooManyRequestsException"), {}]
        self.run_handler()
        sleep.assert_called_once_with(1)
        self.assertEqual(2, self.ses.send_email.call_count)

    def test_skips_rejected_contacts(self, sleep):
        self.ses.list_contacts.return_value = {
            "Contacts": [{"EmailAddress": "a@example.com"}, {"EmailAddress": "b@example.com"}]}
        self.ses.send_email.side_effect = [client_error("MessageRejected"), {}]
        self.run_handler()
        self.assertEqual(2, self.ses.send_email.call_count)

    def test_other_send_errors_are_raised(self, sleep):
        self.ses.send_email.side_effect = client_error("AccountSuspendedException")
        with self.assertRaises(ClientError):
            self.run_handler()

    def fajr(self, name):
        data = self.files[f"data/{name}.json"]
        return data.get("masjids", data)["m1"]["iqamas"]["fajr"]["time"]

    def fail_to_send(self):
        self.ses.send_email.side_effect = client_error("BadRequestException")
        with self.assertRaises(ClientError):
            self.run_handler()

    def send_again(self):
        self.ses.send_email.reset_mock(side_effect=True)
        return self.run_handler()

    def sent_data(self):
        template = self.ses.send_email.call_args.kwargs["Content"]["Template"]
        return json.loads(template["TemplateData"])

    def test_failed_notification_updates_the_website_and_can_be_retried(self, sleep):
        for name in ["update_contact_list", "send_email"]:
            with self.subTest(name):
                self.setUp()
                call = getattr(self.ses, name)
                call.side_effect = client_error("BadRequestException")
                with self.assertRaises(ClientError):
                    self.run_handler()
                self.assertEqual("6:30 AM", self.fajr("notified"))
                self.assertEqual("6:30 AM", self.fajr("changes"))
                self.assertNotIn("data/scraped.json", self.files)

                call.side_effect = None
                self.ses.send_email.reset_mock()
                self.run_handler()
                self.assertEqual(["a@example.com"], self.recipients())
                self.assertEqual(["data/notified.json"], list(self.files))

    def test_saves_changes_before_replacing_the_notified_file(self, sleep):
        self.run_handler()
        self.assertEqual(["data/changes.json", "data/notified.json"],
                         [call.kwargs["Key"] for call in self.s3.upload_file.call_args_list])

    def test_next_scrape_sends_the_pending_changes_with_the_latest_times(self, sleep):
        self.fail_to_send()
        latest = masjid("6:30 AM")
        latest["jumas"] = ["2:00 PM"]
        self.files["data/scraped.json"] = {"masjids": {"m1": latest, "m2": masjid("5:00 AM")}}
        self.send_again()
        topics = [call.kwargs["ListManagementOptions"]["TopicName"]
                  for call in self.ses.send_email.call_args_list]
        self.assertCountEqual(["m1", "m2"], topics)
        data = [json.loads(call.kwargs["Content"]["Template"]["TemplateData"])
                for call in self.ses.send_email.call_args_list]
        m1 = data[topics.index("m1")]
        self.assertTrue(m1["iqamas"]["fajr"]["changed"])
        self.assertEqual(["2:00 PM"], m1["jumas"])
        self.assertEqual(["data/notified.json"], list(self.files))

    def test_next_scrape_without_changes_keeps_the_pending_highlights(self, sleep):
        latest = masjid("6:00 AM")
        latest["jumas"] = ["2:00 PM"]
        self.files["data/scraped.json"] = {"masjids": {"m1": latest}}
        self.fail_to_send()
        self.files["data/scraped.json"] = {"masjids": {"m1": latest}}
        self.send_again()
        self.assertTrue(self.sent_data()["jumas_changed"])

    def test_website_is_updated_while_emails_keep_failing(self, sleep):
        self.fail_to_send()
        self.files["data/scraped.json"] = {"masjids": {"m1": masjid("6:45 AM")}}
        self.fail_to_send()
        self.assertEqual("6:45 AM", self.fajr("notified"))
        self.assertEqual("6:45 AM", self.fajr("changes"))

    def test_pending_changes_of_a_removed_masjid_are_dropped(self, sleep):
        self.fail_to_send()
        self.files["data/scraped.json"] = {"masjids": {}}
        self.assertEqual("Changes: None", self.send_again())
        self.ses.send_email.assert_not_called()

    def test_nothing_to_do_without_scraped_or_changes_files(self, sleep):
        del self.files["data/scraped.json"]
        self.assertEqual("Changes: None", self.run_handler())
        self.s3.upload_file.assert_not_called()
        self.s3.delete_object.assert_not_called()

    def test_missing_configuration(self, sleep):
        for missing, message in [("S3_BUCKET", "No S3 bucket"), ("CONTACT_LIST_NAME", "No contact list"),
                                 ("EMAIL_FROM", "No email from"), ("EMAIL_TEMPLATE", "No email template")]:
            with self.subTest(missing):
                self.setUp()
                with self.assertRaisesRegex(Exception, message):
                    self.run_handler({k: v for k, v in ENV.items() if k != missing})


class TestStatsRun(unittest.TestCase):
    def test_publishes_the_counts(self):
        ses, cloudwatch = MagicMock(), MagicMock()
        ses.get_contact_list.return_value = {"Topics": [{"TopicName": "m1"}]}
        ses.list_contacts.return_value = {"Contacts": []}
        ses.list_suppressed_destinations.return_value = {}
        clients = {"sesv2": ses, "cloudwatch": cloudwatch}
        with patch.dict(os.environ, {"CONTACT_LIST_NAME": "list", "METRIC_NAMESPACE": "ns"}), \
                patch.object(stats, "boto3_client", side_effect=clients.__getitem__):
            counts = stats.run({}, CONTEXT)
        self.assertEqual({"m1": 0}, counts["topics"])
        self.assertEqual("ns", cloudwatch.put_metric_data.call_args.kwargs["Namespace"])
