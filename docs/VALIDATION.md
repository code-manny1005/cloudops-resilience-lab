# Validation record

Development environment: Linux, Python 3.12.16. No AWS account was used.

- Fresh virtual environment and editable installation: successful.
- `python -m unittest discover -s tests -v`: 31 tests, OK.
- `cfn-lint template.yaml`: exit code 0, no issues reported.
- Fresh offline CLI database: 6 unique stored events, 7 acknowledged queue messages, 0 ready, 1 quarantined. Severity distribution: 1 critical, 2 high, 1 warning, 2 info.

The simulation includes an intentional malformed queue message and a duplicate delivery. It does not run a real SQS queue, DynamoDB table, AWS signature authentication or CloudWatch alarms.

Pending: GitHub Actions execution (when the repository is pushed), SAM build/deployment and real IAM-authorized API smoke test in an approved AWS sandbox. Do not claim those checks have succeeded before completing them.
