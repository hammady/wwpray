# Where When Pray: A serverless application for prayer time scraping and notification

[![scraper coverage](https://raw.githubusercontent.com/hammady/wwpray/badges/scraper.svg)](https://github.com/hammady/wwpray/actions/workflows/sls-scraper.yaml?query=branch%3Amain)
[![notifier coverage](https://raw.githubusercontent.com/hammady/wwpray/badges/notifier.svg)](https://github.com/hammady/wwpray/actions/workflows/sls-notifier.yaml?query=branch%3Amain)
[![subscriber coverage](https://raw.githubusercontent.com/hammady/wwpray/badges/subscriber.svg)](https://github.com/hammady/wwpray/actions/workflows/sls-subscriber.yaml?query=branch%3Amain)
[![forwarder coverage](https://raw.githubusercontent.com/hammady/wwpray/badges/forwarder.svg)](https://github.com/hammady/wwpray/actions/workflows/sls-forwarder.yaml?query=branch%3Amain)
[![alerts coverage](https://raw.githubusercontent.com/hammady/wwpray/badges/alerts.svg)](https://github.com/hammady/wwpray/actions/workflows/sls-alerts.yaml?query=branch%3Amain)
[![generator coverage](https://raw.githubusercontent.com/hammady/wwpray/badges/generator.svg)](https://github.com/hammady/wwpray/actions/workflows/sls-generator.yaml?query=branch%3Amain)
[![site coverage](https://raw.githubusercontent.com/hammady/wwpray/badges/site.svg)](https://github.com/hammady/wwpray/actions/workflows/sls-generator.yaml?query=branch%3Amain)

A website that shows the prayer times for a preconfigured list of masjids in a tabular format. The data is scraped from the masjid websites periodically. Visitors can subscribe to one or more masjids and receive email notifications when the prayer times change.

## Motivation

With each masjid having their own schedule for prayers that also change sometimes every few days, the only way to get accurate information is to visit each masjid's website. This application aims to solve this problem by scraping the prayer times from the masjid websites and notifying the subscribers when the prayer times change. Some solutions, like the awesome TMA or [The Masjid App](https://themasjidapp.net/), already exist but they require the masjid management to update the prayer times on their website, which is not always the case. I decided to create this application to solve this problem for myself and others by offering a simple website that displays all the prayer times in one page.

## Architecture

The application is built using serverless components on AWS:
1. **Scraper**: A Lambda function triggered once daily and scrapes the prayer times from the masjid websites. The data is then stored in a JSON file in S3.
1. **Notifier**: A Lambda function triggered as soon as a new JSON file is created (typically from the Scraper) and compares it to the previous JSON file. It replaces the previous JSON file with the new one, which updates the website, and then emails any changes to the subscribers. The changes are kept in a file until they are emailed: if emailing fails, the website is still updated and the run is retried, which can email some subscribers twice. Each masjid has its own list of subscribers.
1. **Generator**: A Lambda function triggered as soon as a new JSON file is created (typically from the Notifier) and generates a static HTML site from it. The HTML site is then uploaded to S3 and served via CloudFront. The website lists all the masjids and their prayer times in a tabular format. It has a form to subscribe to notifications where it submits to the Subscriber Lambda function (see below).
1. **Subscriber**: A Lambda function triggered when a user submits the subscription form which adds the email address as a contact and sends it a welcome email, where its owner chooses the masjids to subscribe to (double opt-in).
1. **Forwarder**: A Lambda function triggered when a user sends an email to the feedback email address. It forwards the feedback email to the admin.
1. **Alerts**: CloudWatch alarms on the other functions. A Lambda function subscribed to the alarm topic starts a Claude cloud task that investigates and proposes a fix. See [alerts/README.md](alerts/README.md).

## Email notifications

Subscribers are stored in Amazon SES as contacts with a separate topic for each masjid. The email notification contains a link in the footer to unsubscribe from the notifications. The link target is handled by SES and allows the user to opt in/out from any topic. The subscription form only asks for an email address. Its target adds that address as a contact with no topic opted in, then sends a welcome email whose manage-subscriptions link is the only way to opt in, so that nobody can subscribe an address they do not own. An address gets at most one welcome email a day. Amazon SES only supports 1 contact list per AWS account and maximum of 20 topics which is good enough at a small scale. For a wider support of masjids, different deployment using separate AWS accounts will be required, unless subscriptions are handled differently.

## Sign-up limit per IP address

The subscriber accepts 5 sign-ups a day (UTC) from one IP address (one /64 network for IPv6), set by `signups_per_ip_per_day` in `subscriber/serverless.yml`. The counts are kept in a DynamoDB table and expire after a day. If a sign-up cannot be counted, it is refused with a 503.

## CAPTCHA (optional)

The subscription form can be protected with [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/). Create a widget for the site's domain, then set both:

- `TURNSTILE_SITE_KEY` when deploying the generator (GitHub Actions variable), which shows the widget on the form
- `TURNSTILE_SECRET_KEY` when deploying the subscriber (GitHub Actions secret), which makes the Lambda require it

The Lambda also requires the token to come from the sign-up form (action `signup`) on the stage's own website (`custom_domain` in `common-params.yml`), so add that domain to the widget.

The widget loads only once someone starts typing an email, so that page views do not issue tokens that are never verified (Cloudflare warns about those).

With neither set, the form works without a CAPTCHA. To turn it on, deploy the generator first and let it regenerate the site, then deploy the subscriber, otherwise sign-ups are rejected until the widget appears. Turn it off in the reverse order.

## Subscriber dashboard

The notifier service also runs a daily function that counts the subscribers of each masjid and the unique subscribers who can receive email (those SES blocks after a bounce or complaint are counted separately), and publishes the counts (never the addresses) as CloudWatch metrics. They are charted over time in the `wwpray-subscribers-prod` CloudWatch dashboard. History starts when the function is first deployed.

To print the current counts without publishing them:
```bash
cd notifier
AWS_PROFILE=<profile> AWS_DEFAULT_REGION=us-east-1 python stats.py
```

## Tests and coverage

Each service is tested on its own, by its own workflow:

```bash
(cd scraper && npm test)   # likewise notifier, subscriber, forwarder and alerts
(cd generator && npm ci && npm test)            # the generator Lambda
(cd generator/svelte && npm run test:coverage)  # the website
```

Use a virtual environment for the Python tests. Line-by-line HTML reports are under `coverage/`. On GitHub, each service's workflow puts its coverage table on the run's summary page and in a pull request comment, and keeps its badge above on the `badges` branch. A run fails if coverage drops below the thresholds in `.coveragerc`, `generator/package.json` and `generator/svelte/vite.config.ts`.

## Masjids database

Each masjid has its own Python class which contains some metadata about the masjid and the code that scrapes its website. This is a simple approach that may be replaced in the future with a more sophisticated solution. To support a wider range of masjids, the code can be modified later to only operate on a subset of the masjids and deployed under different subdomains, where visitors will be typically interested in the masjids in their area.

## Posting as Claude

A Claude session that works through your GitHub account posts under your name,
and you can't approve a pull request that has you as its author. To have
`claude[bot]` post instead, send the repository an event.

Set it up once:

1. Install the [Claude GitHub App](https://github.com/apps/claude) on the
   repository.
2. Run `claude setup-token` on your own machine and save the result as a
   [repository secret](../../settings/secrets/actions/new) named
   `CLAUDE_CODE_OAUTH_TOKEN`. Each run uses a little of that Claude plan.
   The token is valid for 1 year, so replace the secret before then. You can
   revoke it at <https://claude.ai/settings/claude-code>.

To open a pull request for a pushed branch:

```bash
jq -n --arg branch "$(git branch --show-current)" --arg title "Title" --rawfile body body.md \
  '{event_type: "open-pr", client_payload: {branch: $branch, title: $title, body: $body}}' |
  gh api repos/{owner}/{repo}/dispatches --input -
```

To comment on pull request 12 (add `reply_to`, a review comment's id, to answer
in its thread):

```bash
jq -n --rawfile body body.md \
  '{event_type: "comment", client_payload: {number: 12, body: $body}}' |
  gh api repos/{owner}/{repo}/dispatches --input -
```
