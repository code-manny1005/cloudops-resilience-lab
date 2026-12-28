import base64
import json
import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from cloudops.core import EventConflict, process, record_for
from cloudops.handlers import api, batch, SQSQueue, DynamoStore
from cloudops.local import Local

FIXTURES = json.loads(Path("sample_data/events.json").read_text())

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.local = Local(":memory:")
        self.addCleanup(self.local.close)

    def post(self, data):
        return api({"routeKey":"POST /events", "body":json.dumps(data)}, queue=self.local)

    def test_api_is_asynchronous(self):
        reply = self.post(FIXTURES[0])
        self.assertEqual(reply["statusCode"],202)
        self.assertIsNone(self.local.get(FIXTURES[0]["event_id"]))
        self.local.drain()
        self.assertIsNotNone(self.local.get(FIXTURES[0]["event_id"]))

    def test_invalid_request_never_queued(self):
        self.assertEqual(self.post({"bad":True})["statusCode"],400)
        self.assertEqual(self.local.stats()["ready"],0)

    def test_base64_request(self):
        body = base64.b64encode(json.dumps(FIXTURES[0]).encode()).decode()
        self.assertEqual(api({"routeKey":"POST /events","body":body,"isBase64Encoded":True},
                             queue=self.local)["statusCode"],202)

    def test_malformed_json(self):
        self.assertEqual(api({"routeKey":"POST /events","body":"{"},queue=self.local)["statusCode"],400)

    def test_large_body(self):
        self.assertEqual(api({"routeKey":"POST /events","body":"x"*32769},queue=self.local)["statusCode"],400)

    def test_duplicate_write(self):
        self.assertEqual(process(FIXTURES[0],self.local),"inserted")
        self.assertEqual(process(FIXTURES[0],self.local),"duplicate")
        self.assertEqual(self.local.stats()["stored_events"],1)

    def test_conflicting_uuid_does_not_overwrite(self):
        process(FIXTURES[0],self.local)
        with self.assertRaises(EventConflict):
            process(dict(FIXTURES[0],latency_ms=8000),self.local)
        self.assertEqual(self.local.get(FIXTURES[0]["event_id"])["latency_ms"],80)

    def test_partial_batch_retries_only_failure(self):
        records = [{"messageId":"ok","body":json.dumps(FIXTURES[0])},
                   {"messageId":"bad","body":"{}"}]
        with self.assertLogs("cloudops.handlers",logging.WARNING):
            self.assertEqual(batch({"Records":records},self.local),
                             {"batchItemFailures":[{"itemIdentifier":"bad"}]})
        self.assertEqual(self.local.stats()["stored_events"],1)

    def test_dead_letter_after_five_receives(self):
        self.local.raw_enqueue("{}")
        self.post(FIXTURES[0])
        with self.assertLogs("cloudops.handlers",logging.WARNING):
            for _ in range(4): self.local.drain()
            self.assertEqual(self.local.stats()["ready"],1)
            self.assertEqual(self.local.stats()["done"],1)
            self.local.drain()
        self.assertEqual(self.local.stats()["dead_letter"],1)
        self.assertEqual(self.local.stats()["ready"],0)

    def test_get_by_id(self):
        self.post(FIXTURES[0])
        self.local.drain()
        reply = api({"routeKey":"GET /events/{event_id}",
                     "pathParameters":{"event_id":FIXTURES[0]["event_id"]}},store=self.local)
        self.assertEqual(reply["statusCode"],200)
        self.assertEqual(json.loads(reply["body"])["severity"],"info")

    def test_get_missing(self):
        reply=api({"routeKey":"GET /events/{event_id}",
                   "pathParameters":{"event_id":FIXTURES[0]["event_id"]}},store=self.local)
        self.assertEqual(reply["statusCode"],404)

    def test_recent_results_order_and_limit(self):
        for row in FIXTURES: process(row,self.local)
        reply=api({"routeKey":"GET /services/{service}/events","pathParameters":{"service":"edge-api"},
                   "queryStringParameters":{"limit":"2"}},store=self.local)
        rows=json.loads(reply["body"])["events"]
        self.assertEqual([r["event_id"] for r in rows],[FIXTURES[3]["event_id"],FIXTURES[2]["event_id"]])

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"events.db"
            db=Local(path); process(FIXTURES[0],db); db.close()
            db=Local(path)
            try: self.assertIsNotNone(db.get(FIXTURES[0]["event_id"]))
            finally: db.close()

    def test_unavailable_queue_returns_503(self):
        queue=Mock()
        queue.enqueue.side_effect=RuntimeError("fake outage")
        with self.assertLogs("cloudops.handlers","ERROR"):
            self.assertEqual(api({"routeKey":"POST /events","body":json.dumps(FIXTURES[0])},
                                 queue=queue)["statusCode"],503)

class AWSAdapterTests(unittest.TestCase):
    def test_sqs_adapter_payload(self):
        client=Mock()
        SQSQueue(client,"queue-url").enqueue(FIXTURES[0])
        call=client.send_message.call_args.kwargs
        self.assertEqual(call["QueueUrl"],"queue-url")
        self.assertEqual(json.loads(call["MessageBody"]),FIXTURES[0])

    def test_dynamo_conditional_put(self):
        table=Mock()
        record=record_for(FIXTURES[0])
        self.assertEqual(DynamoStore(table).put(record),"inserted")
        table.put_item.assert_called_once_with(Item=record,ConditionExpression="attribute_not_exists(event_id)")

    def test_dynamo_duplicate_and_conflict(self):
        class Conditional(Exception):
            pass
        table=Mock()
        table.meta.client.exceptions.ConditionalCheckFailedException=Conditional
        table.put_item.side_effect=Conditional()
        record=record_for(FIXTURES[0])
        table.get_item.return_value={"Item":record}
        self.assertEqual(DynamoStore(table).put(record),"duplicate")
        table.get_item.assert_called_with(Key={"event_id":record["event_id"]},ConsistentRead=True)
        with self.assertRaises(EventConflict):
            DynamoStore(table).put(record_for(dict(FIXTURES[0],latency_ms=1000)))
