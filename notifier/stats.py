"""Publishes subscriber counts from the SES contact list as CloudWatch metrics.

Only counts leave this module: email addresses are never logged or published.
"""
import os
import json
import logging
from boto3 import client as boto3_client


logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get('LOG_LEVEL', 'WARNING').upper())

def list_all_contacts(ses_client, contact_list_name):
    kwargs = {'ContactListName': contact_list_name, 'PageSize': 1000}
    while True:
        response = ses_client.list_contacts(**kwargs)
        yield from response.get('Contacts', [])
        next_token = response.get('NextToken')
        if not next_token:
            return
        kwargs['NextToken'] = next_token

def list_suppressed_emails(ses_client):
    """Addresses SES will not send to because they bounced or complained."""
    kwargs = {'PageSize': 1000}
    while True:
        response = ses_client.list_suppressed_destinations(**kwargs)
        for destination in response.get('SuppressedDestinationSummaries', []):
            yield destination['EmailAddress'].lower()
        next_token = response.get('NextToken')
        if not next_token:
            return
        kwargs['NextToken'] = next_token

def count_subscribers(topic_names, contacts, suppressed_emails=frozenset()):
    """A subscriber is opted in to a topic, has not unsubscribed from all and
    is not on the suppression list. Suppressed ones are counted as blocked.

    All topics are created with a default of OPT_OUT, so a contact with no
    preference for a topic is not subscribed to it.
    """
    counts = {
        'topics': {name: 0 for name in topic_names},
        'unique_subscribers': 0,
        'blocked_subscribers': 0,
        'total_contacts': 0,
        'unsubscribed_all': 0,
    }
    for contact in contacts:
        counts['total_contacts'] += 1
        if contact.get('UnsubscribeAll'):
            counts['unsubscribed_all'] += 1
            continue
        opted_in = [
            preference['TopicName']
            for preference in contact.get('TopicPreferences', [])
            if preference['SubscriptionStatus'] == 'OPT_IN' and preference['TopicName'] in counts['topics']
        ]
        if not opted_in:
            continue
        if contact['EmailAddress'].lower() in suppressed_emails:
            counts['blocked_subscribers'] += 1
            continue
        counts['unique_subscribers'] += 1
        for name in opted_in:
            counts['topics'][name] += 1
    return counts

def to_metric_data(counts):
    def metric(name, value, dimensions=()):
        return {'MetricName': name, 'Value': value, 'Unit': 'Count', 'Dimensions': list(dimensions)}

    return [
        metric('UniqueSubscribers', counts['unique_subscribers']),
        metric('BlockedSubscribers', counts['blocked_subscribers']),
        metric('TotalContacts', counts['total_contacts']),
        metric('UnsubscribedAll', counts['unsubscribed_all']),
    ] + [
        metric('Subscribers', value, [{'Name': 'Topic', 'Value': topic}])
        for topic, value in counts['topics'].items()
    ]

def collect(ses_client, contact_list_name):
    topics = ses_client.get_contact_list(ContactListName=contact_list_name).get('Topics', [])
    return count_subscribers(
        [topic['TopicName'] for topic in topics],
        list_all_contacts(ses_client, contact_list_name),
        set(list_suppressed_emails(ses_client)))

def run(event, context):
    counts = collect(boto3_client('sesv2'), os.environ['CONTACT_LIST_NAME'])
    boto3_client('cloudwatch').put_metric_data(
        Namespace=os.environ['METRIC_NAMESPACE'],
        MetricData=to_metric_data(counts))
    logger.info(f"Subscriber counts published: {counts}")
    return counts

if __name__ == '__main__':
    # Dry run: print the counts without publishing them
    print(json.dumps(collect(boto3_client('sesv2'), os.environ.get('CONTACT_LIST_NAME', 'wwpray')), indent=2))
