import os
import datetime
import logging
import json
import ipaddress
from html import escape
from urllib.request import urlopen
from boto3 import __version__ as boto3_version
from boto3 import client as boto3_client
from botocore.config import Config
from urllib.parse import quote_plus, urlencode, urlparse, parse_qs, urlunparse


# set log level from environment variable, defaulting to WARNING
# valid values are DEBUG, INFO, WARNING, ERROR, CRITICAL
log_level = os.environ.get('LOG_LEVEL', 'WARNING').upper()
logger = logging.getLogger(__name__)
logger.setLevel(log_level)

# contact attribute recording when the welcome email was last sent
WELCOMED_AT = 'welcomed_at'
# an address gets at most one welcome email in this period, whoever fills the form
WELCOME_EMAIL_INTERVAL = datetime.timedelta(days=1)

# fail fast enough to still answer within the function's 6 second timeout
RATE_LIMIT_CLIENT_CONFIG = Config(connect_timeout=1, read_timeout=1, retries={'total_max_attempts': 2})

def rate_limit_key(source_ip):
    """One IPv6 user usually has a whole /64 network, so count that as one address."""
    ip = ipaddress.ip_address(source_ip)
    if ip.version == 6:
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)

def over_ip_limit(table_name, source_ip, limit):
    """Counts this request and tells whether its IP address has made more than
    `limit` today (UTC). Raises if it cannot be counted."""
    now = datetime.datetime.now(datetime.timezone.utc)
    response = boto3_client('dynamodb', config=RATE_LIMIT_CLIENT_CONFIG).update_item(
        TableName=table_name,
        Key={'id': {'S': f"{rate_limit_key(source_ip)}#{now.date().isoformat()}"}},
        UpdateExpression='ADD requests :one SET expires_at = :expires_at',
        ExpressionAttributeValues={
            ':one': {'N': '1'},
            # DynamoDB deletes the item some time after this
            ':expires_at': {'N': str(int((now + datetime.timedelta(days=1)).timestamp()))}
        },
        ReturnValues='UPDATED_NEW'
    )
    return int(response['Attributes']['requests']['N']) > limit

TURNSTILE_VERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'

# the action the form's widget is rendered with, see turnstile.ts
TURNSTILE_ACTION = 'signup'

def passed_turnstile(secret_key, token, source_ip, hostnames):
    """Asks Cloudflare whether the form's Turnstile token is genuine, and was
    issued to the sign-up form on one of our hostnames. Each token works once
    and expires after 5 minutes."""
    if not token or len(token) > 2048:
        return False
    fields = {'secret': secret_key, 'response': token}
    if source_ip:
        fields['remoteip'] = source_ip
    data = urlencode(fields).encode()
    try:
        with urlopen(TURNSTILE_VERIFY_URL, data=data, timeout=4) as response:
            result = json.load(response)
    except (OSError, ValueError) as e:
        logger.error(f"Could not verify the Turnstile token: {e}")
        return False
    if not result.get('success'):
        logger.warning(f"Turnstile rejected the token: {result.get('error-codes')}")
        return False
    if result.get('action') != TURNSTILE_ACTION or result.get('hostname') not in hostnames:
        logger.warning(f"Turnstile token is for another form: action {result.get('action')}, "
                       f"hostname {result.get('hostname')}")
        return False
    return True

def read_attributes(contact):
    try:
        return json.loads(contact.get("AttributesData") or "{}")
    except ValueError:
        return {}

def welcomed_recently(contact, now):
    welcomed_at = read_attributes(contact).get(WELCOMED_AT)
    return welcomed_at is not None and now - datetime.datetime.fromisoformat(welcomed_at) < WELCOME_EMAIL_INTERVAL

def run(event, context):
    current_time = datetime.datetime.now().time()
    name = context.function_name
    logger.info("Your httpApi function " + name + " ran at " + str(current_time))
    # boto3 comes with the Lambda runtime, so its version is not pinned by us
    logger.info(f"boto3 {boto3_version}")

    def respond_with(status_code, message = ''):
        def respond_with_html():
            logger.debug(f"Returning HTML response with status code: {status_code}.")
            return {
                "statusCode": status_code,
                "headers": {
                    "Content-Type": "text/html"
                },
                "body": f"<html><body><p>{escape(message)}</p></body></html>"
            }
        
        def respond_with_json():
            logger.debug(f"Returning JSON response with status code: {status_code}.")
            return {
                "statusCode": status_code,
                "headers": {
                    "Content-Type": "application/json"
                },
                "body": json.dumps({"message": message})
            }

        def respond_with_redirect(url):
            logger.debug(f"Returning redirect response with url: {url}.")
            return {
                "statusCode": 302,
                "headers": {
                    "Location": url
                }
            }
        
        headers = event.get("headers")
        if headers is not None:
            accept_header = headers.get("accept") or headers.get("Accept")
            referer_header = headers.get("referer") or headers.get("Referer")
            if ['application/json', 'text/json'].count(accept_header) > 0:
                return respond_with_json()
            elif referer_header is not None:
                # validate referer header and append message and topics to query string
                referer = urlparse(referer_header)
                if referer.netloc == '':
                    logger.error(f"Invalid referer header: {referer_header}")
                    return respond_with_html()
                qs_arr = parse_qs(referer.query)
                qs_arr["message"] = [quote_plus(message)]
                qs_str = '&'.join([f"{key}={value[0]}" for key, value in qs_arr.items()])
                return respond_with_redirect(urlunparse(referer._replace(query=qs_str)))
        
        return respond_with_html()
    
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

    qs_params = event.get("queryStringParameters") or {}
    email = qs_params.get("email")
    if not email:
        return respond_with(400, message="No email provided.")
    logger.info(f"Email: {email}")

    # limit how many sign-ups one IP address can make, whatever the email addresses
    rate_limit_table = os.environ.get('RATE_LIMIT_TABLE')
    source_ip = (event.get("requestContext") or {}).get("http", {}).get("sourceIp")
    if rate_limit_table:
        limit = int(os.environ.get('SIGNUPS_PER_IP_PER_DAY', '5'))
        try:
            over_limit = over_ip_limit(rate_limit_table, source_ip, limit)
        except Exception:
            # refuse, so that causing or waiting for a failure does not lift the limit
            logger.exception(f"Could not count the sign-ups of IP address: {source_ip}")
            return respond_with(503, message="Sign-up is temporarily unavailable. Please try again later.")
        if over_limit:
            logger.warning(f"Too many sign-ups from {source_ip}")
            return respond_with(429, message="Too many sign-ups from your network today. Please try again tomorrow.")

    # the CAPTCHA is optional: it is only checked when a secret key is configured
    turnstile_secret_key = os.environ.get('TURNSTILE_SECRET_KEY')
    if turnstile_secret_key:
        hostnames = [name.strip() for name in os.environ.get('TURNSTILE_HOSTNAMES', '').split(',') if name.strip()]
        if not passed_turnstile(turnstile_secret_key, qs_params.get("turnstile_token"), source_ip, hostnames):
            return respond_with(400, message="Could not verify that you are human. Please try again.")

    def get_contact():
        try:
            return ses_client.get_contact(
                ContactListName=contact_list_name,
                EmailAddress=email
            )
        except ses_client.exceptions.NotFoundException:
            return None

    def send_welcome_email():
        logger.info(f"Sending welcome email to {email}")
        ses_client.send_email(
            FromEmailAddress=email_from,
            Destination={
                'ToAddresses': [email]
            },
            Content={
                'Template': {
                    'TemplateName': email_template,
                    'TemplateData': json.dumps({})
                }
            },
            # no TopicName: the link in the email lets the recipient choose among all topics
            ListManagementOptions={
                'ContactListName': contact_list_name
            }
        )

    def invite_to_choose_topics():
        """Sends the address an email to choose its topics. Nothing is opted in
        here: only the owner of the address can do that, through that email."""
        now = datetime.datetime.now(datetime.timezone.utc)
        contact = get_contact()
        if contact is None:
            logger.debug(f"Contact with email: {email} not found, creating new contact")
            ses_client.create_contact(
                ContactListName=contact_list_name,
                EmailAddress=email
            )
            contact = {}
        elif welcomed_recently(contact, now):
            logger.info(f"Welcome email already sent recently to {email}, not sending again")
            return

        preferences = contact.get("TopicPreferences", [])
        unsubscribed_all = contact.get("UnsubscribeAll", False)
        if unsubscribed_all:
            # SES does not deliver to contacts who unsubscribed from all. Lift that
            # to reach them, without bringing back any of their old subscriptions.
            preferences = [
                {"TopicName": topic["TopicName"], "SubscriptionStatus": "OPT_OUT"}
                for topic in preferences
            ]

        # UpdateContact replaces the whole contact, so always send the preferences back
        def update_contact(attributes):
            ses_client.update_contact(
                ContactListName=contact_list_name,
                EmailAddress=email,
                UnsubscribeAll=False,
                TopicPreferences=preferences,
                AttributesData=json.dumps(attributes)
            )

        attributes = read_attributes(contact)
        if unsubscribed_all:
            update_contact(attributes)
        send_welcome_email()
        # recorded after sending, so that a failed send can be retried right away
        update_contact({**attributes, WELCOMED_AT: now.isoformat()})

    try:
        invite_to_choose_topics()
    except ses_client.exceptions.BadRequestException as e:
        logger.error(f"BadRequestException: {e}")
        return respond_with(400, message="Invalid email provided.")

    # same answer in all cases, so that the form does not reveal who is subscribed
    return respond_with(200, message=f"Check {email} for an email from WWPray and click the link in it to choose your masjids. We send it at most once a day, so check your spam folder too.")
