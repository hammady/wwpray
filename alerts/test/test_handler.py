import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import handler

ENV = {'ALERTS_TABLE': 'table', 'PARAMETER_PREFIX': '/wwpray/test'}
CONTEXT = SimpleNamespace(function_name='alerts-test-relay')
FUNCTION = 'scraper-test-cronHandler'


class ParameterNotFound(Exception):
    pass


class ConditionalCheckFailedException(Exception):
    pass


def event(state='ALARM', function=FUNCTION):
    alarm = {
        'AlarmName': 'errors', 'NewStateValue': state, 'NewStateReason': 'Threshold Crossed',
        'StateChangeTime': '2026-12-27T03:01:26.123+0000',
        'Trigger': {'Period': 300, 'EvaluationPeriods': 1,
                    'Dimensions': [{'name': 'FunctionName', 'value': function}]},
    }
    return {'Records': [{'Sns': {'Message': json.dumps(alarm)}}]}


@patch.dict(os.environ, ENV)
class RelayTest(unittest.TestCase):
    def setUp(self):
        self.ssm, self.logs, self.dynamodb = MagicMock(), MagicMock(), MagicMock()
        self.ssm.exceptions.ParameterNotFound = ParameterNotFound
        self.ssm.get_parameter.side_effect = lambda Name, WithDecryption: {
            'Parameter': {'Value': 'https://example.com/fire' if Name.endswith('url') else 'secret\n'}}
        self.dynamodb.exceptions.ConditionalCheckFailedException = ConditionalCheckFailedException
        self.logs.filter_log_events.side_effect = [
            {'events': [], 'nextToken': 'more'},
            {'events': [{'message': '[ERROR]\rFailed for someone@example.com from 203.0.113.7\n'}]}]

    def run_relay(self, sns_event, opened=None):
        clients = {'ssm': self.ssm, 'logs': self.logs, 'dynamodb': self.dynamodb}
        response = opened or io.BytesIO(json.dumps({'claude_code_session_url': 'https://example.com/s'}).encode())
        with patch.object(handler, 'boto3_client', side_effect=clients.get), \
                patch('urllib.request.urlopen', side_effect=[response]) as urlopen:
            handler.run(sns_event, CONTEXT)
        return urlopen

    def test_starts_a_task_with_redacted_error_lines(self):
        request = self.run_relay(event()).call_args.args[0]
        self.assertEqual('https://example.com/fire', request.full_url)
        self.assertEqual('Bearer secret', request.get_header('Authorization'))
        text = json.loads(request.data)['text']
        self.assertIn('[ERROR]\nFailed for [email] from [ip]', text)
        self.assertIn(FUNCTION, text)
        self.assertEqual('/aws/lambda/' + FUNCTION,
                         self.logs.filter_log_events.call_args.kwargs['logGroupName'])
        self.assertEqual({'S': 'errors#2026-12-27'}, self.dynamodb.put_item.call_args.kwargs['Item']['id'])
        self.dynamodb.delete_item.assert_not_called()

    def test_once_a_day(self):
        self.dynamodb.put_item.side_effect = ConditionalCheckFailedException()
        self.run_relay(event()).assert_not_called()

    def test_failed_start_is_not_counted(self):
        with self.assertRaises(OSError):
            self.run_relay(event(), opened=OSError('429'))
        self.dynamodb.delete_item.assert_called_once()

    def test_nothing_happens_until_the_task_is_configured(self):
        self.ssm.get_parameter.side_effect = ParameterNotFound()
        self.run_relay(event()).assert_not_called()
        self.dynamodb.put_item.assert_not_called()

    def test_ignores_recoveries_and_its_own_failures(self):
        for sns_event in (event(state='OK'), event(function=CONTEXT.function_name)):
            self.run_relay(sns_event).assert_not_called()
        self.dynamodb.put_item.assert_not_called()


class RedactTest(unittest.TestCase):
    def test_removes_addresses_and_tokens(self):
        text = 'a.b+c@example.co.uk d%40example.com Bearer abc.def-1 2001:db8::1. 2001:db8:: 10.0.0.1:443'
        self.assertEqual('[email] [email] Bearer [token] [ip]. [ip] [ip]:443', handler.redact(text))

    def test_keeps_times_and_tracebacks(self):
        text = 'at 2026-12-27T03:01:26.123Z File "/var/task/handler.py", line 12: 1:05 PM'
        self.assertEqual(text, handler.redact(text))
