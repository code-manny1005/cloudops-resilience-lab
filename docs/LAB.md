# Five-minute CloudOps portfolio demo

The point of this lab is understanding a reliable asynchronous pipeline, rather than claiming live cloud experience from a local simulation.

## 1. Explore the architecture

Open the README diagram and identify the producer, queue, worker, data store, and read path. Explain why returning 202 before storing is intentional: ingestion stays decoupled from processing.

## 2. Demonstrate a synthetic outage

```bash
export PYTHONPATH="$PWD/src"
python -m cloudops --db data/walkthrough.db demo
python -m cloudops --db data/walkthrough.db events edge-api
```

The fixture contains one critical `edge-api` outage, other health and degradation events, and a second service. Find the critical event in the chronological results. Discuss the signals you would independently validate (monitoring data, recent deployments, service dependencies), not assumptions about the root cause.

## 3. Demonstrate resilience

The demo sends six fixture events, repeats the first UUID, and places an invalid message directly into the simulated queue. Identify the difference between seven acknowledgments and six unique records. After five attempts, one poison message has entered the dead-letter state while the good events remain available.

Try submitting the same valid event again through the CLI, draining and checking that its record count does not increase. Explain why a changed payload with the same identifier is rejected. Change the identifier for a genuinely new event.

## 4. Explain cloud tradeoffs

- Standard queue delivery is at least once; the application must be idempotent.
- The 90-second visibility timeout is six times the Lambda timeout. This allows retry margin; queues and DLQs have retention limits.
- The service-time index supports recent history without scanning the table. It is eventually consistent, and the current response has a fixed limit.
- IAM policies distinguish event producers, consumers and readers. The lab's API is reachable over HTTPS but requires authorization.
- The local simulator cannot establish AWS IAM or concurrency behavior. The optional cloud smoke test is a separate validation step.

## 5. Capture evidence (for GitHub)

Add your own screenshots of actual successful tests, the demo metrics, and optional IAM-authenticated API query. Do not upload AWS credentials, billing screenshots, real incident data, account IDs or local database files. Pin this repository only after you have personally run the lab and can explain the failure scenario.

Ideas for a second iteration: deploy observability dashboard via IaC, add CloudWatch alarm notifications (with consent), implement time-series aggregation, implement paginated queries, add a synthetic producer and load test with a spending cap, or replace the SQLite sim with an isolated local AWS emulator.
