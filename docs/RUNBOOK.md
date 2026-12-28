# Operations runbook

## Queue age alarm

1. Confirm the affected stack and region. Review queue depth, oldest message age, worker invocation errors and throttles.
2. Inspect the worker's CloudWatch logs for message IDs and failure classes; do not dump raw telemetry into public tickets.
3. Verify the SQS event source mapping is enabled, worker permissions still permit queue receive/delete and conditional table writes, and DynamoDB has no unexpected failures.
4. Fix the underlying issue and observe queue age declining. Do not increase concurrency blindly; consider downstream capacity, cost and rate limits.

## Dead-letter queue alarm

1. Identify whether malformed data, conflicting UUID or a transient storage issue caused the failure. In this lab the deliberately malformed event never produces a stored record.
2. Preserve evidence in the authorized sandbox if needed. Verify which messages are safe to replay before redriving them. Invalid payloads will still fail even if blindly redriven.
3. For a corrected event, use a new UUID if it is semantically a new observation. For an unchanged event, retain the UUID so replay remains idempotent.
4. Re-run a synthetic smoke test, inspect the persisted row and review alarms. Avoid exposing raw records.

## API returns 403 or 503

For 403, verify SigV4 signing, region, credentials and route-specific IAM policy; do not remove authentication to fix it. For 503, review ingest or query logs and SQS/DynamoDB availability. A 202 is a queue acceptance, not proof of completed processing.

## Data retention and recovery

Queue retention is four days, DLQ retention 14 days, logs seven days. DynamoDB persists events until intentionally removed or the stack is deleted; this lab has no backup or TTL policy. Production use needs a retention policy, backup strategy, tenant isolation, pagination and broader reliability tests. Do not treat this lab as production-ready.
