# Alerts

Watches the other services and, when an alarm goes off, starts a Claude cloud
scheduled task (formerly a routine) that investigates and proposes a fix.

The alarms publish to the SNS topic the scraper service creates, so the emails
keep coming. The `relay` function is also subscribed to it. It sends the alarm
and the logged error lines (email and IP addresses removed) to the task's
[API trigger](https://platform.claude.com/docs/en/api/claude-code/routines-fire),
at most once per alarm per day (UTC). An alarm counts as handled only if the
task started. The run uses your Claude subscription; when its quota is used up
and there are no usage credits, the start is refused.

## Setup

1. Deploy (merging to `main` does it). Until step 3 the relay only logs a
   warning.
2. At <https://claude.ai/code/routines>, create a task **outside of any
   project** (API calls to project tasks are refused):
   - Prompt: `Follow alerts/investigate.md for the alarm sent with this run.`
   - Repository: this one.
   - Environment: one whose network access allows the masjid websites. To run
     Al-Ezz it also needs `MASJIDBOX_API_KEY`.
   - Connectors: none.
   - Trigger: API. Copy the fire URL and generate a token (shown once).
3. Store both in Parameter Store:

   ```bash
   export AWS_PROFILE=<profile> AWS_DEFAULT_REGION=us-east-1
   aws ssm put-parameter --type SecureString --name /wwpray/prod/routine_fire_url --value '<fire URL>'
   read -rs TOKEN   # paste the token, then press Enter
   aws ssm put-parameter --type SecureString --name /wwpray/prod/routine_token --value "$TOKEN"; unset TOKEN
   ```

4. Test with a forced alarm, which also sends the email:

   ```bash
   aws cloudwatch set-alarm-state --alarm-name wwpray-scraper-lambda-errors-prod \
     --state-value ALARM --state-reason "Testing the alarm relay"
   ```

   It counts as that alarm's one start for the day.
