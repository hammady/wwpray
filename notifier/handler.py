import os
import datetime
import logging
import json
import time
from copy import deepcopy
from boto3 import client as boto3_client
from boto3 import __version__ as boto3_version
from botocore.exceptions import ClientError


# set log level from environment variable, defaulting to WARNING
# valid values are DEBUG, INFO, WARNING, ERROR, CRITICAL
log_level = os.environ.get('LOG_LEVEL', 'WARNING').upper()
logger = logging.getLogger(__name__)
logger.setLevel(log_level)

# ignore changes for these iqamas on these weekdays
# 0 is Monday, 6 is Sunday
IGNORED_WEEKDAY_CHANGES = {
    'maghrib': list(range(0, 7)), # Everyday
    'zuhr': [4, 5], # Friday, Saturday
    'jumas': [5] # Saturday
}
def should_ignore_weekday_change(iqama_key, weekday):
    return IGNORED_WEEKDAY_CHANGES.get(iqama_key) is not None and weekday in IGNORED_WEEKDAY_CHANGES[iqama_key]

def read_json(file_path):
    with open(file_path, 'r') as f:
        return json.load(f)

def detect_changes(old_data, new_data, save_to_file=None):
    logger.debug(f"Old data: {old_data}")
    logger.debug(f"New data: {new_data}")

    # copy new_data so that we don't modify it
    new_data = deepcopy(new_data)

    # generate UTC timestamps in ISO format
    now = datetime.datetime.utcnow()
    ts = now.isoformat()
    today = now.date().isoformat()

    changes = {}

    # iterate through masjids in new data
    for new_key, new_value in new_data["masjids"].items():
        # check if masjid doesn't exist in old data
        old_value = old_data["masjids"].get(new_key)
        if old_value is None:
            # masjid doesn't exist in old data, add it to changes
            changes[new_key] = True
            new_value["last_updated"] = ts
            continue
        
        # check if iqamas changed
        new_iqamas = new_value.get("iqamas")
        old_iqamas = old_value.get("iqamas")

        # check if new_iqamas is None (masjid was attempted but failed to be scraped)
        if new_iqamas is None:
            # copy all values from old data
            new_value["iqamas"] = old_iqamas
            new_value["jumas"] = old_value.get("jumas")
            new_value["jumas_seconds_since_midnight_utc"] = old_value.get("jumas_seconds_since_midnight_utc")
            new_value["last_updated"] = old_value["last_updated"]
            continue

        new_value["last_updated"] = ts

        for new_iqama_key, new_iqama_value in new_iqamas.items():
            old_iqama_value = (old_iqamas or {}).get(new_iqama_key)
            if old_iqama_value is None or new_iqama_value["time"] != old_iqama_value["time"]:
                # iqama changed, add it to changes, unless it should be ignored
                if not should_ignore_weekday_change(new_iqama_key, now.weekday()):
                    changes[new_key] = True
                new_iqama_value["changed"] = True
                new_iqama_value["changed_on"] = today
            elif old_iqama_value.get("changed_on") is not None:
                # iqama didn't change, copy changed_on from old data
                new_iqama_value["changed_on"] = old_iqama_value.get("changed_on")

        # check if jumas changed
        new_jumas = set(new_value["jumas"])
        old_jumas = set(old_value["jumas"])
        if new_jumas != old_jumas:
            # jumas changed, add it to changes, unless it should be ignored
            if not should_ignore_weekday_change("jumas", now.weekday()):
                changes[new_key] = True
            new_value["jumas_changed"] = True

    # replace old file with new data
    if save_to_file is not None:
        with open(save_to_file, 'w') as f:
            json.dump(new_data, f, indent=4)
    
    # if there are changes return them
    if len(changes.keys()) > 0:
        # return only the masjids that changed
        return {k: v for k, v in new_data["masjids"].items() if k in changes.keys()}

def merge_changes(pending, changes, published):
    """Changes still to be emailed: those a previous run couldn't send, plus the new ones."""
    merged = dict(changes)
    for key, old_value in pending.items():
        if key not in published:
            continue
        # email the latest times, still highlighting what changed before
        value = deepcopy(published[key])
        for iqama_key, iqama in (value.get("iqamas") or {}).items():
            if (old_value.get("iqamas") or {}).get(iqama_key, {}).get("changed"):
                iqama["changed"] = True
        if old_value.get("jumas_changed"):
            value["jumas_changed"] = True
        merged[key] = value
    return merged

def run(event, context):
    current_time = datetime.datetime.now().time()
    name = context.function_name
    logger.info("Your s3 triggered function " + name + " ran at " + str(current_time))
    # boto3 comes with the Lambda runtime, so its version is not pinned by us
    logger.info(f"boto3 {boto3_version}")

    # prepare s3 client
    s3_client = boto3_client('s3')
    bucket_name = os.environ.get('S3_BUCKET')
    if bucket_name is None:
        raise Exception("No S3 bucket set, please set S3_BUCKET environment variable")
    # what the scraper wrote, deleted once its changes are saved
    scraped_file_key = 'data/scraped.json'
    scraped_file_path = '/tmp/scraped.json'
    # what the website shows: writing it triggers the generator
    notified_file_key = 'data/notified.json'
    notified_file_path = '/tmp/notified.json'
    # changes still to be emailed, deleted once they are
    changes_file_key = 'data/changes.json'
    changes_file_path = '/tmp/changes.json'

    def upload_file(path, key):
        s3_client.upload_file(
            Filename=path,
            Bucket=bucket_name,
            Key=key
        )

    def download_if_exists(key, path):
        try:
            s3_client.download_file(
                bucket_name,
                key,
                path
            )
        except ClientError as e:
            code = e.response['Error']['Code']
            # S3 HEAD Object returns 403 if file doesn't exist in some cases
            if code == '403' or code == '404':
                return False
            raise e
        return True

    def delete_file(key):
        s3_client.delete_object(
            Bucket=bucket_name,
            Key=key
        )
 
    def notify_subscribers(changes):
        # get environment variables
        contact_list_name = os.environ.get('CONTACT_LIST_NAME')
        if contact_list_name is None:
            raise Exception("No contact list name set, please set CONTACT_LIST_NAME environment variable")
        email_from = os.environ.get('EMAIL_FROM')
        if email_from is None:
            raise Exception("No email from set, please set EMAIL_FROM environment variable")
        email_template = os.environ.get('EMAIL_TEMPLATE')
        if email_template is None:
            raise Exception("No email template set, please set EMAIL_TEMPLATE environment variable")
        
        ses_client = boto3_client('sesv2')

        # merge new topics into existing ones, keeping one topic per name as SES requires
        def merge_topics(existing_topics, new_topics):
            topics = {topic["TopicName"]: topic for topic in existing_topics}
            for topic in new_topics:
                # keep any stored fields that we don't set ourselves
                topics[topic["TopicName"]] = {**topics.get(topic["TopicName"], {}), **topic}
            return list(topics.values())
        
        # create structure for new topics from changes
        def convert_changes_to_topics():            
            return [{
                "TopicName": topic,
                "DisplayName": masjid["display_name"],
                "Description": "Get email notifications for prayer time updates from this masjid",
                "DefaultSubscriptionStatus": "OPT_OUT"
            } for topic, masjid in changes.items()]
        
        # get contact list from Amazon SES and create or update it with new topics
        def create_or_update_contact_list(new_topics):
            try:
                logger.debug(f"Getting contact list: {contact_list_name}")
                existing_topics = ses_client.get_contact_list(ContactListName=contact_list_name).get("Topics", [])
                logger.debug(f"Contact list exists: {contact_list_name}, topics: {existing_topics}")
                merged_topics = merge_topics(existing_topics, new_topics)
                logger.debug(f"Merged topics: {merged_topics}")
                ses_client.update_contact_list(ContactListName=contact_list_name, Topics=merged_topics)
                logger.debug(f"Contact list updated: {contact_list_name}, topics: {merged_topics}")
            except ses_client.exceptions.NotFoundException:
                logger.warning(f"Contact list doesn't exist, creating it: {contact_list_name}")
                ses_client.create_contact_list(ContactListName=contact_list_name, Topics=new_topics)
                logger.debug(f"Contact list created: {contact_list_name}, topics: {new_topics}")

        def list_contacts_paginated(topic, next_token):
            kwargs = {
                'ContactListName': contact_list_name,
                'Filter': {
                    'FilteredStatus': 'OPT_IN',
                    'TopicFilter': {
                        'TopicName': topic,
                        'UseDefaultIfPreferenceUnavailable': True
                    }
                },
                'PageSize': 100
            }
            if next_token is not None:
                kwargs["NextToken"] = next_token
            return ses_client.list_contacts(**kwargs)

        def attempt_to_send_email_to_contact(contact, topic, values):
            ses_client.send_email(
                FromEmailAddress=email_from,
                Destination={
                    'ToAddresses': [contact["EmailAddress"]]
                },
                Content={
                    'Template': {
                        'TemplateName': email_template,
                        'TemplateData': json.dumps({
                            "masjid_name": values["display_name"],
                            "masjid_url": values["website"],
                            "masjid_address": values["address"],
                            "iqamas": values["iqamas"],
                            "jumas": values["jumas"],
                            "jumas_changed": values.get("jumas_changed"),
                            # credit and links some data providers require
                            "attribution": values.get("attribution")
                        })
                    }
                },
                ListManagementOptions={
                    'ContactListName': contact_list_name,
                    'TopicName': topic
                }
            )

        def send_email_to_contacts(contacts, topic, values):
            for contact in contacts:
                try:
                    logger.debug(f"Sending email to contact: {contact}")
                    attempt_to_send_email_to_contact(contact, topic, values)
                    logger.info(f"Email sent to contact: {contact}")
                except ClientError as e:
                    if e.response['Error']['Code'] == 'TooManyRequestsException':
                        logger.warning(f"Too many requests, retrying in 1 second")
                        time.sleep(1)
                        attempt_to_send_email_to_contact(contact, topic, values)
                        logger.info(f"Email sent to contact: {contact}")
                    elif e.response['Error']['Code'] == 'MessageRejected':
                        logger.warning(f"Message rejected, skipping contact: {contact}")
                    else:
                        raise e

        def iterate_on_topics_and_send_email_to_subscribers():
            # In non-prod envs, we don't want to send emails to all subscribers
            # Instead we send all (reduced) emails for a specific topic to a single email address
            send_all_to = os.environ.get('SEND_ALL_TO')
            for topic, values in changes.items():
                logger.info(f"Topic: {topic}, Values: {values}")
                if send_all_to is not None and send_all_to != '':
                    logger.debug(f"Sending all emails to: {send_all_to}")
                    send_email_to_contacts([{"EmailAddress": send_all_to}], topic, values)
                    continue
                # get contacts for topic
                next_token = None
                while True:
                    # TODO check if it raises 404 error if no more contacts
                    response = list_contacts_paginated(topic, next_token)
                    contacts = response["Contacts"]
                    logger.debug(f"Contacts: {contacts}")
                    if len(contacts) == 0:
                        break
                    send_email_to_contacts(contacts, topic, values)
                    next_token = response.get("NextToken")
                    logger.debug(f"Next token: {next_token}")
                    if next_token is None or next_token == '':
                        break

        new_topics = convert_changes_to_topics()
        create_or_update_contact_list(new_topics)
        iterate_on_topics_and_send_email_to_subscribers()

    # changes left by a run that failed to email them
    pending = {}
    if download_if_exists(changes_file_key, changes_file_path):
        pending = read_json(changes_file_path)
        logger.warning(f"Found changes not emailed yet: {list(pending)}")
    changes = pending

    # there is usually no scraped file when retrying: it is deleted once its changes are saved.
    # Read it even if there are pending changes, as both files exist if a run failed
    # between saving the changes and deleting it, or if emails were still failing at
    # the next scrape. Recomputing then is safe (same changes, merged with the pending
    # ones) and keeps the website updated.
    if download_if_exists(scraped_file_key, scraped_file_path):
        logger.debug("Scraped file downloaded")
        if download_if_exists(notified_file_key, notified_file_path):
            logger.debug("Notified file downloaded")
        else:
            with open(notified_file_path, 'w') as f:
                json.dump({"masjids": {}}, f)
            logger.debug("Notified file not found, created empty one")

        new_changes = detect_changes(old_data=read_json(notified_file_path),
                                     new_data=read_json(scraped_file_path),
                                     save_to_file=notified_file_path)
        published = read_json(notified_file_path)["masjids"]
        changes = merge_changes(pending, new_changes or {}, published)

        # save the changes first: once the notified file is replaced they can't be detected again
        if changes:
            with open(changes_file_path, 'w') as f:
                json.dump(changes, f, indent=4)
            upload_file(changes_file_path, changes_file_key)
            logger.debug("Changes saved")

        # replace the notified file before emailing, so that the website is updated even if that fails
        upload_file(notified_file_path, notified_file_key)
        logger.debug("Notified file replaced")

        delete_file(scraped_file_key)
        logger.debug("Scraped file deleted")

    # notify subscribers of changes if any
    if not changes:
        logger.info("No changes detected, not counting Maghrib changes")
        return "Changes: None"

    logger.info("Changes detected")
    # a failure here keeps the changes file, and Lambda retries the run
    notify_subscribers(changes)
    logger.debug("Subscribers notified")

    delete_file(changes_file_key)
    logger.debug("Changes file deleted")

    return f"Changes: {changes}"
