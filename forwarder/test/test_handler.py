import email
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import handler

ENV = {"S3_BUCKET": "bucket", "EMAIL_FROM": "from@example.com", "EMAIL_TO": "admin@example.com"}
CONTEXT = SimpleNamespace(function_name="test")
EVENT = {"Records": [{"ses": {"mail": {"messageId": "test-message", "source": "someone@example.org"}}}]}
MESSAGE = ("Return-Path: <someone@example.org>\n"
           "From: Someone <someone@example.org>\n"
           "To: feedback@example.com\n"
           "Subject: Wrong time\n"
           "\n"
           "Isha is off.\n")


class TestForwarder(unittest.TestCase):
    def setUp(self):
        self.s3, self.ses = MagicMock(), MagicMock()
        self.s3.download_file.side_effect = self.download

    def download(self, bucket, key, path):
        self.downloaded = (bucket, key)
        with open(path, "w") as f:
            f.write(MESSAGE)

    def run_handler(self, env):
        clients = {"s3": self.s3, "sesv2": self.ses}
        with patch.dict(os.environ, env, clear=True), \
                patch.object(handler, "boto3_client", side_effect=clients.__getitem__):
            return handler.run(EVENT, CONTEXT)

    def test_forwards_to_the_admin_and_keeps_the_sender_reachable(self):
        self.assertEqual("Success!", self.run_handler(ENV))
        self.assertEqual(("bucket", "mail/test-message"), self.downloaded)
        sent = self.ses.send_email.call_args.kwargs
        self.assertEqual({"ToAddresses": ["admin@example.com"]}, sent["Destination"])
        message = email.message_from_string(sent["Content"]["Raw"]["Data"])
        self.assertEqual("from@example.com", message["From"])
        self.assertEqual("Someone <someone@example.org>", message["Reply-To"])
        self.assertIsNone(message["Return-Path"])
        self.assertIn("[Forwarded] Wrong time", message["Subject"])
        self.assertIn("Isha is off.", message.get_payload())

    def test_missing_configuration(self):
        for missing, expected in [("S3_BUCKET", "No S3 bucket"), ("EMAIL_FROM", "No email from"),
                                  ("EMAIL_TO", "No email to")]:
            with self.subTest(missing):
                with self.assertRaisesRegex(Exception, expected):
                    self.run_handler({k: v for k, v in ENV.items() if k != missing})
        self.ses.send_email.assert_not_called()
