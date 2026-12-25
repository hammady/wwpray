import unittest
from unittest.mock import MagicMock
from stats import collect, to_metric_data


def contact(unsubscribe_all=False, email='someone@example.com', **preferences):
    return {
        'EmailAddress': email,
        'UnsubscribeAll': unsubscribe_all,
        'TopicPreferences': [
            {'TopicName': topic, 'SubscriptionStatus': status}
            for topic, status in preferences.items()
        ]
    }


class TestStats(unittest.TestCase):
    def setUp(self):
        self.ses_client = MagicMock()
        self.ses_client.get_contact_list.return_value = {
            'Topics': [{'TopicName': 'A'}, {'TopicName': 'B'}, {'TopicName': 'C'}]
        }
        self.ses_client.list_contacts.side_effect = [
            {'Contacts': [contact(A='OPT_IN', B='OPT_IN'), contact(A='OPT_OUT')], 'NextToken': 'next'},
            {'Contacts': [contact(B='OPT_IN'), contact(unsubscribe_all=True, A='OPT_IN'), contact(),
                          contact(email='Bounced@example.com', C='OPT_IN')]},
        ]
        self.ses_client.list_suppressed_destinations.side_effect = [
            {'SuppressedDestinationSummaries': [], 'NextToken': 'next'},
            {'SuppressedDestinationSummaries': [{'EmailAddress': 'bounced@example.com'}]},
        ]

    def test_counts_every_page_and_skips_unsubscribed_and_blocked(self):
        self.assertEqual(collect(self.ses_client, 'list'), {
            'topics': {'A': 1, 'B': 2, 'C': 0},
            'unique_subscribers': 2,
            'blocked_subscribers': 1,
            'total_contacts': 6,
            'unsubscribed_all': 1,
        })
        self.assertEqual(self.ses_client.list_contacts.call_args.kwargs['NextToken'], 'next')

    def test_metric_data_holds_counts_only(self):
        metrics = to_metric_data(collect(self.ses_client, 'list'))
        self.assertEqual(len(metrics), 7)
        self.assertNotIn('@', str(metrics))


if __name__ == '__main__':
    unittest.main()
