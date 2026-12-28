"""Offline CLI: python -m cloudops with PYTHONPATH=src (or editable install)."""
import argparse
import json
import logging
from pathlib import Path
from .core import validate_service, validate_id, limit_value
from .handlers import api
from .local import Local

def main(argv=None):
    parser = argparse.ArgumentParser(description="AWS CloudOps Resilience Lab (offline)")
    parser.add_argument("--db", default="data/cloudops.db")
    sub = parser.add_subparsers(dest="cmd", required=True)
    demo = sub.add_parser("demo", help="enqueue synthetic events, duplicate and poison messages")
    demo.add_argument("--fixture", default="sample_data/events.json")
    submit = sub.add_parser("submit", help="submit one JSON file through API validation")
    submit.add_argument("file")
    drain = sub.add_parser("drain", help="process ready messages, retaining failures for next retry")
    drain.add_argument("--rounds", type=int, default=1, choices=range(1, 6))
    sub.add_parser("status")
    events = sub.add_parser("events")
    events.add_argument("service", type=validate_service)
    events.add_argument("--limit", type=limit_value, default=20)
    get = sub.add_parser("get")
    get.add_argument("event_id", type=validate_id)
    args = parser.parse_args(argv)
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    local = Local(args.db)
    try:
        if args.cmd == "demo":
            inputs = json.loads(Path(args.fixture).read_text())
            for item in inputs + [inputs[0]]:
                reply = api({"routeKey": "POST /events", "body": json.dumps(item)}, queue=local)
                if reply["statusCode"] != 202:
                    parser.error(reply["body"])
            local.raw_enqueue('{"bad":true}')  # Inject after validation to exercise redrive
            for _ in range(5):
                local.drain()
            result = local.stats()
        elif args.cmd == "submit":
            reply = api({"routeKey": "POST /events", "body": Path(args.file).read_text()}, queue=local)
            print(json.dumps(json.loads(reply["body"]), indent=2))
            return 0 if reply["statusCode"] == 202 else 1
        elif args.cmd == "drain":
            for _ in range(args.rounds):
                result = local.drain()
        elif args.cmd == "events":
            result = local.recent(args.service, args.limit)
        elif args.cmd == "get":
            result = local.get(args.event_id)
        else:
            result = local.stats()
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    finally:
        local.close()

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    raise SystemExit(main())
