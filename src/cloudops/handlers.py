"""Shared API logic and AWS Lambda adapters. boto3 imported only at runtime."""
import base64
import binascii
import json
import logging
import os
from decimal import Decimal
from .core import (normalize, process, validate_id, validate_service, limit_value,
                   ValidationError, EventConflict)

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)

def _json_default(value):
    if isinstance(value, Decimal):
        return int(value)
    raise TypeError(type(value).__name__)

def response(code, payload):
    return {"statusCode": code, "headers": {"content-type": "application/json",
            "cache-control": "no-store"}, "body": json.dumps(payload, default=_json_default)}

def api(event, queue=None, store=None):
    try:
        route = event.get("routeKey")
        params = event.get("pathParameters") or {}
        if route == "POST /events":
            body = event.get("body")
            if not isinstance(body, str) or len(body) > 32768:
                raise ValidationError("body must be JSON and at most 32 KiB")
            if event.get("isBase64Encoded"):
                body = base64.b64decode(body, validate=True).decode("utf-8")
            normalized = normalize(json.loads(body))
            queue.enqueue(normalized)
            return response(202, {"event_id": normalized["event_id"], "status": "queued"})
        if route == "GET /events/{event_id}":
            row = store.get(validate_id(params.get("event_id")))
            return response(200, row) if row else response(404, {"error": "event not found"})
        if route == "GET /services/{service}/events":
            service = validate_service(params.get("service"))
            limit = limit_value((event.get("queryStringParameters") or {}).get("limit", 20))
            rows = store.recent(service, limit)
            return response(200, {"service": service, "events": rows,
                                  "returned": len(rows), "limit": limit})
        return response(404, {"error": "unknown route"})
    except (ValidationError, json.JSONDecodeError, UnicodeError, binascii.Error) as exc:
        return response(400, {"error": str(exc)})
    except Exception:
        LOG.exception("API operation failed")
        return response(503, {"error": "temporarily unavailable"})

def batch(event, store):
    """AWS standard SQS partial-batch response; poison items retry to DLQ."""
    failures = []
    for item in event.get("Records", []):
        try:
            result = process(json.loads(item["body"]), store)
            LOG.info("message_id=%s result=%s", item["messageId"], result)
        except (ValidationError, EventConflict, json.JSONDecodeError) as exc:
            LOG.warning("message_id=%s rejected: %s", item.get("messageId"), type(exc).__name__)
            failures.append({"itemIdentifier": item["messageId"]})
        except Exception:
            LOG.exception("message_id=%s processing failed", item.get("messageId"))
            failures.append({"itemIdentifier": item["messageId"]})
    return {"batchItemFailures": failures}

class SQSQueue:
    def __init__(self, client, url):
        self.client, self.url = client, url
    def enqueue(self, event):
        self.client.send_message(QueueUrl=self.url, MessageBody=json.dumps(event))

class DynamoStore:
    def __init__(self, table):
        self.table = table
    def put(self, record):
        try:
            self.table.put_item(Item=record, ConditionExpression="attribute_not_exists(event_id)")
            return "inserted"
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            old = self.get(record["event_id"])
            if old and old["fingerprint"] == record["fingerprint"]:
                return "duplicate"
            raise EventConflict("event_id already exists with different payload")
    def get(self, event_id):
        return self.table.get_item(Key={"event_id": event_id}, ConsistentRead=True).get("Item")
    def recent(self, service, limit):
        from boto3.dynamodb.conditions import Key
        return self.table.query(IndexName="service-observed-index",
            KeyConditionExpression=Key("service").eq(service), ScanIndexForward=False,
            Limit=limit).get("Items", [])

def ingest_handler(event, context):
    import boto3
    return api(event, queue=SQSQueue(boto3.client("sqs"), os.environ["QUEUE_URL"]))

def worker_handler(event, context):
    import boto3
    return batch(event, DynamoStore(boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])))

def query_handler(event, context):
    import boto3
    return api(event, store=DynamoStore(boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])))
