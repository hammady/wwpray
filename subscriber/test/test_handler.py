import datetime
import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import handler

EMAIL = 'someone@example.com'


class NotFoundException(Exception):
    pass


class BadRequestException(Exception):
    pass


def ago(**kwargs):
    then = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(**kwargs)
    return json.dumps({handler.WELCOMED_AT: then.isoformat()})


@patch.dict(os.environ, {'CONTACT_LIST_NAME': 'list', 'EMAIL_FROM': 'from@example.com', 'EMAIL_TEMPLATE': 'template'})
class SubscribeTest(unittest.TestCase):
    def setUp(self):
        self.ses = MagicMock()
        self.ses.exceptions = SimpleNamespace(
            NotFoundException=NotFoundException, BadRequestException=BadRequestException)

    def subscribe(self, contact=None, params={'email': EMAIL}):
        if contact is None:
            self.ses.get_contact.side_effect = NotFoundException()
        else:
            self.ses.get_contact.return_value = contact
        event = {'queryStringParameters': params, 'headers': {'accept': 'application/json'}}
        with patch.object(handler, 'boto3_client', return_value=self.ses):
            return handler.run(event, SimpleNamespace(function_name='test'))

    def test_new_address_is_not_opted_in_to_anything(self):
        response = self.subscribe(params={'email': EMAIL, 'topics': 'mnn'})
        self.assertEqual(200, response['statusCode'])
        self.ses.create_contact.assert_called_once_with(ContactListName='list', EmailAddress=EMAIL)
        self.assertEqual([], self.ses.update_contact.call_args.kwargs['TopicPreferences'])
        self.assertNotIn('TopicName', self.ses.send_email.call_args.kwargs['ListManagementOptions'])
        self.ses.send_email.assert_called_once()

    def test_subscriber_keeps_choices(self):
        preferences = [{'TopicName': 'mnn', 'SubscriptionStatus': 'OPT_IN'}]
        self.subscribe({'TopicPreferences': preferences, 'UnsubscribeAll': False})
        self.ses.create_contact.assert_not_called()
        self.ses.send_email.assert_called_once()
        self.assertEqual(preferences, self.ses.update_contact.call_args.kwargs['TopicPreferences'])

    def test_unsubscribed_from_all_stays_opted_out_of_every_topic(self):
        self.subscribe({'TopicPreferences': [{'TopicName': 'mnn', 'SubscriptionStatus': 'OPT_IN'}],
                        'UnsubscribeAll': True})
        for update in self.ses.update_contact.call_args_list:
            self.assertEqual([{'TopicName': 'mnn', 'SubscriptionStatus': 'OPT_OUT'}],
                             update.kwargs['TopicPreferences'])
        # unsubscribe-all is lifted before sending, or SES would bounce the email
        calls = [name for name, _, _ in self.ses.method_calls]
        self.assertLess(calls.index('update_contact'), calls.index('send_email'))

    def test_one_email_per_day(self):
        recent = self.subscribe({'AttributesData': ago(hours=23)})
        self.ses.send_email.assert_not_called()
        self.ses.update_contact.assert_not_called()
        old = self.subscribe({'AttributesData': ago(hours=25)})
        self.ses.send_email.assert_called_once()
        self.assertEqual(recent['body'], old['body'])

    def test_failed_send_can_be_retried(self):
        self.ses.send_email.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            self.subscribe()
        self.ses.update_contact.assert_not_called()

    def test_invalid_email(self):
        self.ses.create_contact.side_effect = BadRequestException()
        self.assertEqual(400, self.subscribe()['statusCode'])
        self.ses.send_email.assert_not_called()

    def subscribe_with_captcha(self, verdict, token='token', action='signup', hostname='wwpray.net',
                               hostnames='wwpray.net'):
        with patch.dict(os.environ, {'TURNSTILE_SECRET_KEY': 'secret', 'TURNSTILE_HOSTNAMES': hostnames}), \
                patch.object(handler, 'urlopen') as urlopen:
            if isinstance(verdict, Exception):
                urlopen.side_effect = verdict
            else:
                urlopen.return_value = io.BytesIO(json.dumps(
                    {'success': verdict, 'action': action, 'hostname': hostname}).encode())
            params = {'email': EMAIL, 'turnstile_token': token} if token else {'email': EMAIL}
            return self.subscribe(params=params), urlopen

    def test_no_captcha_without_a_secret_key(self):
        with patch.object(handler, 'urlopen') as urlopen:
            self.assertEqual(200, self.subscribe()['statusCode'])
        urlopen.assert_not_called()

    def test_captcha_passed(self):
        response, urlopen = self.subscribe_with_captcha(True)
        self.assertEqual(200, response['statusCode'])
        self.assertEqual(b'secret=secret&response=token', urlopen.call_args.kwargs['data'])
        self.ses.send_email.assert_called_once()

    def test_captcha_from_another_form_or_site(self):
        for wrong in [{'action': 'login'}, {'action': None}, {'hostname': 'evil.example'},
                      {'hostname': None}, {'hostnames': ''}]:
            with self.subTest(wrong):
                response, _ = self.subscribe_with_captcha(True, **wrong)
                self.assertEqual(400, response['statusCode'])
        self.ses.create_contact.assert_not_called()
        self.ses.send_email.assert_not_called()

    def test_captcha_check_gets_the_visitor_ip(self):
        with patch.object(handler, 'urlopen', return_value=io.BytesIO(b'{"success": false}')) as urlopen:
            handler.passed_turnstile('secret', 'token', '203.0.113.7', ['wwpray.net'])
        self.assertIn(b'remoteip=203.0.113.7', urlopen.call_args.kwargs['data'])

    def test_captcha_failed_missing_or_unverifiable(self):
        for verdict, token in [(False, 'token'), (True, None), (True, 'x' * 2049), (OSError(), 'token')]:
            response, _ = self.subscribe_with_captcha(verdict, token)
            self.assertEqual(400, response['statusCode'])
        self.ses.create_contact.assert_not_called()
        self.ses.send_email.assert_not_called()

    def subscribe_from(self, ip, count=None, error=None):
        dynamodb = MagicMock()
        if error:
            dynamodb.update_item.side_effect = error
        else:
            dynamodb.update_item.return_value = {'Attributes': {'requests': {'N': str(count)}}}
        self.ses.get_contact.side_effect = NotFoundException()
        event = {'queryStringParameters': {'email': EMAIL}, 'headers': {'accept': 'application/json'},
                 'requestContext': {'http': {'sourceIp': ip}}}
        clients = {'sesv2': self.ses, 'dynamodb': dynamodb}
        with patch.dict(os.environ, {'RATE_LIMIT_TABLE': 'table', 'SIGNUPS_PER_IP_PER_DAY': '5'}), \
                patch.object(handler, 'boto3_client', side_effect=lambda name, **kwargs: clients[name]):
            response = handler.run(event, SimpleNamespace(function_name='test'))
        call = dynamodb.update_item.call_args
        key = call.kwargs['Key']['id']['S'] if call else None
        return response, key

    def test_ip_within_limit(self):
        response, key = self.subscribe_from('203.0.113.7', count=5)
        self.assertEqual(200, response['statusCode'])
        self.assertTrue(key.startswith('203.0.113.7#'))
        self.ses.send_email.assert_called_once()

    def test_ip_over_limit(self):
        response, _ = self.subscribe_from('203.0.113.7', count=6)
        self.assertEqual(429, response['statusCode'])
        self.ses.create_contact.assert_not_called()
        self.ses.send_email.assert_not_called()

    def test_ipv6_network_counts_as_one_address(self):
        _, first = self.subscribe_from('2001:db8:1:2::1', count=1)
        _, second = self.subscribe_from('2001:db8:1:2:ffff::9', count=1)
        self.assertEqual(first, second)

    def test_signup_is_refused_if_counting_fails(self):
        for ip, error in [('203.0.113.7', RuntimeError()), ('not an address', None), (None, None)]:
            response, _ = self.subscribe_from(ip, count=1, error=error)
            self.assertEqual(503, response['statusCode'])
        self.ses.get_contact.assert_not_called()
        self.ses.create_contact.assert_not_called()
        self.ses.send_email.assert_not_called()

    def respond(self, headers, params=None):
        event = {'queryStringParameters': params, 'headers': headers}
        with patch.object(handler, 'boto3_client', return_value=self.ses):
            return handler.run(event, SimpleNamespace(function_name='test'))

    def test_browser_form_is_redirected_back_with_the_message(self):
        response = self.respond({'referer': 'https://wwpray.net/masjids?search=a'})
        self.assertEqual(302, response['statusCode'])
        location = response['headers']['Location']
        self.assertTrue(location.startswith('https://wwpray.net/masjids?search=a&message=No+email'))

    def test_html_answer_without_a_usable_referer(self):
        for headers in [None, {}, {'referer': '/relative'}]:
            response = self.respond(headers)
            self.assertEqual('text/html', response['headers']['Content-Type'])
            self.assertIn('No email provided.', response['body'])

    def test_missing_configuration(self):
        for missing, expected in [('CONTACT_LIST_NAME', 'No contact list'), ('EMAIL_FROM', 'No email from'),
                                  ('EMAIL_TEMPLATE', 'No email template')]:
            with self.subTest(missing), patch.dict(os.environ):
                del os.environ[missing]
                with self.assertRaisesRegex(Exception, expected):
                    self.respond({})

    def test_unreadable_attributes_are_ignored(self):
        self.assertEqual(200, self.subscribe({'AttributesData': 'not json'})['statusCode'])
        self.ses.send_email.assert_called_once()

    def test_missing_email(self):
        self.assertEqual(400, self.subscribe(params=None)['statusCode'])


if __name__ == '__main__':
    unittest.main()
