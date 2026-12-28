# Optional deployment in your AWS sandbox

Do the offline lab first. This stack creates real billable resources (API requests, Lambda, SQS, DynamoDB, CloudWatch alarms and logs, and SAM deployment artifacts). AWS free-tier eligibility varies. This is not a free-tier guarantee. No automatic deployment or deployment credentials are stored in the repository.

## Preflight

- Use a dedicated personal lab account or an approved training sandbox. Use a non-root identity with authorized deployment permissions. Configure MFA and an AWS Budget alert before creating resources. Do not paste access keys into source or commit the AWS CLI configuration.
- Install Python 3.12, AWS CLI v2 and AWS SAM CLI using the official docs. SAM may need Docker if you build with a container, not for the standard local Python lab.
- Choose a short stack name (example below) and a region where these services are available. The template reserves small concurrency limits; restricted accounts may require adjusting the limits or getting approved quota.
- Save your IAM profile in the AWS CLI, then inspect the identity. Nothing is deployed by these verification steps.

```bash
export AWS_PROFILE=your-lab-profile
export AWS_REGION=us-east-1
aws sts get-caller-identity
sam --version
sam validate --lint --region "$AWS_REGION"
sam build
```

## Deploy only after reviewing costs and permissions

```bash
sam deploy --guided --stack-name cloudops-lab --region "$AWS_REGION"
```

The guided deploy may ask for permission to create IAM roles (CAPABILITY_IAM) and create/use a packaging bucket. Review the changeset, region and account before approving them. Use the default IAM-authorized API; do not make it anonymously accessible. Do not use a production account. Record the stack outputs.

```bash
aws cloudformation describe-stacks --stack-name cloudops-lab \
  --region "$AWS_REGION" --query 'Stacks[0].Outputs' --output table

API_URL=$(aws cloudformation describe-stacks --stack-name cloudops-lab \
  --region "$AWS_REGION" --query 'Stacks[0].Outputs[?OutputKey==`ApiUrl`].OutputValue | [0]' --output text)
```

## Signed request smoke test

API Gateway IAM authorization requires a SigV4-signed request. The identity used for the smoke test needs permission for `execute-api:Invoke` on the lab routes; a deployment identity does not automatically grant this. Keep client permissions restricted to your stack API ID, lab stage, paths and intended verbs.

Install boto3 in your lab virtual environment (only needed for this explicit AWS client, not the offline project):

```bash
python -m pip install boto3
python scripts/aws_request.py "$API_URL/events" --region "$AWS_REGION" --file sample_data/one-event.json
```

Expect 202. Wait a few seconds for asynchronous processing, then query (repeat if the first query returns 404):

```bash
python scripts/aws_request.py "$API_URL/events/00000000-0000-4000-8000-000000000001" --region "$AWS_REGION"
python scripts/aws_request.py "$API_URL/services/edge-api/events?limit=10" --region "$AWS_REGION"
```

Expect the event record and eventually a one-event index result. Repeat the original POST, wait and check that the single UUID remains unchanged. Invalid JSON should receive 400 without reaching SQS. An unsigned request should be rejected. For example, `curl -i "$API_URL/events/00000000-0000-4000-8000-000000000001"` should not return a private event record.

## Monitoring and teardown

See [RUNBOOK.md](RUNBOOK.md). Observe actual CloudWatch logs and alarm states in your AWS account; alarms do not send email unless you configure notifications separately. Do not claim live testing until it actually succeeds. Save screenshots of synthetic data only.

When finished, **delete only this disposable lab stack** after checking the account, region, name and whether any event history must be kept:

```bash
sam delete --stack-name cloudops-lab --region "$AWS_REGION"
```

Review the confirmation. Verify the stack and its resources are gone in CloudFormation. Review SAM-managed packaging buckets/artifacts and any separately created budgets or resources; do not remove a shared bucket. Check AWS Billing/Cost Explorer after usage settles. Stack teardown is destructive to the lab's stored event history.

Official docs: [AWS SAM install](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) · [AWS CLI install](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) · [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html).
