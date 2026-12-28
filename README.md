# CloudOps Resilience Lab

**AWS · Python · Serverless · Infrastructure as Code · Reliability Engineering**

An event-driven cloud operations lab that accepts synthetic health telemetry, queues it asynchronously, classifies service incidents, and stores a searchable event history. It demonstrates distributed-systems failure handling, AWS IAM, infrastructure automation and test-driven engineering, not simply a web application.

**Two ways to run it:** a free, offline SQLite-backed simulation (no AWS account, dependencies, or credentials required), or an optional AWS deployment using AWS SAM/CloudFormation. The local simulator exercises the same validation, API and worker logic; it does not claim to emulate AWS networking or IAM.

## Architecture

```mermaid
flowchart LR
    C[Authorized client] -->|SigV4 HTTPS POST| A[API Gateway HTTP API]
    A --> I[Ingest Lambda]
    I -->|202 Accepted| C
    I --> Q[(SQS standard queue)]
    Q -->|Batch of up to 10| W[Worker Lambda]
    W -->|Conditional idempotent write| D[(DynamoDB)]
    Q -->|5 failed receives| X[(Dead-letter queue)]
    C -->|Signed GET| A
    A --> R[Read-only query Lambda]
    R --> D
    A --> L[CloudWatch logs]
    I --> L
    W --> L
    R --> L
    Q --> M[CloudWatch alarms]
    X --> M
    W --> M
```

| Service | Purpose |
| --- | --- |
| API Gateway HTTP API | IAM-authorized routes; throttled entry point |
| AWS Lambda (three functions) | Ingest/validate, process/classify, query |
| SQS + dead-letter queue | Buffer bursts, retry failures, quarantine poison messages |
| DynamoDB | On-demand event store; unique UUID key and service/time index |
| CloudWatch | Seven-day logs, queue-age, DLQ and worker invocation error alarms |
| AWS SAM / CloudFormation | Repeatable infrastructure provisioning |
| GitHub Actions | Automated tests in three Python versions and CloudFormation lint |

## Quick start on Mac (free, offline)

1. Extract the ZIP, then open Terminal in the extracted `cloudops-resilience-lab` folder. If it is on your Desktop:

```bash
cd ~/Desktop/cloudops-resilience-lab
python3 -m venv .venv
source .venv/bin/activate
```

2. The offline project needs only the Python standard library. Use this command to make the source-layout package visible **without installing anything**:

```bash
export PYTHONPATH="$PWD/src"
python -m cloudops --help
python -m unittest discover -s tests -v
```

If you prefer an editable install instead of PYTHONPATH, run `python -m pip install -e .` (build tooling may need internet). Then `unset PYTHONPATH` and use the same commands.

3. Exercise the pipeline on a new database:

```bash
python -m cloudops --db data/demo.db demo
python -m cloudops --db data/demo.db status
python -m cloudops --db data/demo.db events edge-api
```

**Expected result on a fresh database:**

| Metric | Count |
|---|---:|
| Unique events persisted | 6 |
| Acknowledged queue messages | 7 (including one duplicate delivery) |
| Ready messages | 0 |
| Quarantined messages | 1 (intentionally malformed) |
| Severity | 1 critical, 2 high, 1 warning, 2 info |

A few warning lines for the intentionally malformed message are normal. The duplicate does not create another record. The five receive attempts send the poison message to the simulated DLQ. A repeated demo preserves six events but enqueues additional test messages, so use another database name for a fresh run.

4. Submit and query a separate event:

```bash
python -m cloudops --db data/manual.db submit sample_data/one-event.json
python -m cloudops --db data/manual.db status
python -m cloudops --db data/manual.db drain
python -m cloudops --db data/manual.db get 00000000-0000-4000-8000-000000000001
```

Before draining, the event is queued but not yet stored. This is intentional asynchronous behavior. The `drain` command performs one receive round; `drain --rounds 5` exercises retries.

5. Open the project in VS Code: run `code .` from the project folder (if the command is installed), or use **File → Open Folder**.

## Event contract and routes

Event JSON example: [sample_data/one-event.json](sample_data/one-event.json).

- `event_id`: UUID string, immutable idempotency key
- `service`: lowercase service identifier
- `region`: AWS-style region name; format checked, not a region allowlist
- `observed_at`: ISO-8601 timestamp with timezone; normalized to UTC
- `status`: healthy, degraded or down
- `latency_ms`: integer, 0 to 600000

`POST /events` returns 202 when SQS accepts the message, not when DynamoDB commits it. Invalid input returns 400. `GET /events/{event_id}` returns the stored event or 404; `GET /services/{service}/events?limit=20` retrieves up to 100 newest indexed events. DynamoDB's secondary index is eventually consistent. The query endpoint is intentionally bounded, without pagination (a suggested extension).

Severity rules: down → critical; degraded or latency ≥1000ms → high; otherwise latency ≥400ms → warning; otherwise info. Thresholds are educational heuristics, not production SLOs.

## Failure and security engineering

- The standard queue may deliver twice or out of order. DynamoDB's conditional write and a canonical payload hash distinguish identical replays from conflicting UUIDs. An existing event cannot be overwritten by a changed replay.
- Partial batch responses retain successful work; only the failed message returns to the queue. Repeated failure reaches the DLQ. Queue age and DLQ alarms reveal application-level failure; invocation errors are separately monitored.
- IAM authorization, scoped queue/table operations per Lambda, HTTPS and encryption at rest protect the deployed pipeline. SAM's generated Lambda roles include basic CloudWatch logging permissions. Clients need `execute-api:Invoke` for the intended routes.
- The API is an authenticated public AWS endpoint, not a private VPC API. It does not collect arbitrary account data, credentials, or live monitoring telemetry. Use only synthetic or authorized data. No automated production remediation.
- Local SQLite uses the same business logic but simulates sequential deliveries; it cannot validate true concurrency, visibility timeout timing, IAM, CloudWatch or AWS service limits.
- No full production incident workflow or live probes are included.

## Optional AWS deployment

**Read [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md) before deploying.** AWS resources may incur charges, even for a small lab. No AWS resources have been deployed from this package. The local demo is enough to explore the architecture at no AWS cost.

## Portfolio walkthrough

Use [docs/LAB.md](docs/LAB.md) to show the event lifecycle, injected failure, duplicate replay, and read-only incident history in a five-minute demo. The optional [operations runbook](docs/RUNBOOK.md) covers queue lag, DLQ triage and teardown.

## Validation

- Python 3.12: 31 automated unit/integration tests passed in the development workspace, including the actual offline CLI.
- CloudFormation template: passed cfn-lint in the development workspace.
- GitHub Actions workflow is included; its matrix runs only after you push.
- Real AWS provisioning and signed API integration have not been tested. Validate in your own authorized sandbox before presenting live deployment as completed.

## Suggested GitHub description

Event-driven AWS CloudOps lab with IAM-authenticated APIs, Lambda, SQS retries and DLQ, DynamoDB idempotency, CloudWatch alarms, AWS SAM infrastructure and automated CI testing.

## References

- [AWS: SQS/Lambda partial batch responses](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [AWS: SQS event source configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
- [AWS: HTTP API IAM authorization](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-access-control-iam.html)
- [AWS: SAM HTTP API authorization](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-property-httpapi-httpapiauth.html)

## Publish to your GitHub

Create a new **empty** repository named `cloudops-resilience-lab` (do not initialize it with another README). Review the files before pushing, and keep AWS credentials, databases and virtual environments out of Git.

```bash
git init -b main
git add .
git status
git commit -m "Initial release: AWS CloudOps Resilience Lab"
git remote add origin https://github.com/code-manny1005/cloudops-resilience-lab.git
git push -u origin main
```

The URL above assumes you created the repository under that account. If the repository already exists, clone it and integrate the files instead of force-pushing. After pushing, check the **Actions** tab and confirm both the Python matrix and infrastructure lint succeed. The workflow doesn't deploy to AWS and needs no AWS secrets.

Suggested topics: `aws`, `cloud-computing`, `serverless`, `lambda`, `sqs`, `dynamodb`, `cloudformation`, `infrastructure-as-code`, `devops`, `sre`, `python`, `github-actions`.

## Local Demo Results

![CloudOps demo results](docs/screenshots/cloudops-demo.png)
