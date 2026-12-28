"""Cloud-neutral event validation, classification and idempotency keys."""
from datetime import datetime, timezone
import hashlib
import json
import re
from uuid import UUID

class ValidationError(ValueError):
    pass

class EventConflict(ValueError):
    pass

VALID_STATUS = {"healthy", "degraded", "down"}
NAME = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
REGION = re.compile(r"^[a-z]{2}(?:-[a-z]+)+-[0-9]+$")
FIELDS = {"event_id", "service", "region", "observed_at", "status", "latency_ms"}

def validate_id(value):
    try:
        if not isinstance(value, str):
            raise ValueError
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError("event_id must be a UUID string") from exc

def validate_service(value):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValidationError("service must be a lowercase identifier")
    return value

def normalize(data):
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValidationError("expected exactly: " + ", ".join(sorted(FIELDS)))
    event_id = validate_id(data["event_id"])
    service = validate_service(data["service"])
    region = data["region"]
    if not isinstance(region, str) or not REGION.fullmatch(region):
        raise ValidationError("region must look like us-east-1")
    try:
        if not isinstance(data["observed_at"], str):
            raise ValueError
        stamp = datetime.fromisoformat(data["observed_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError
        stamp = stamp.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError) as exc:
        raise ValidationError("observed_at must be ISO 8601 with timezone") from exc
    status = data["status"]
    if not isinstance(status, str) or status not in VALID_STATUS:
        raise ValidationError("status must be healthy, degraded, or down")
    latency = data["latency_ms"]
    if type(latency) is not int or not 0 <= latency <= 600000:
        raise ValidationError("latency_ms must be an integer between 0 and 600000")
    return dict(event_id=event_id, service=service, region=region,
                observed_at=stamp, status=status, latency_ms=latency)

def canonical(event):
    return json.dumps(event, sort_keys=True, separators=(",", ":"))

def fingerprint(event):
    return hashlib.sha256(canonical(event).encode()).hexdigest()

def classify(event):
    if event["status"] == "down":
        return "critical"
    if event["status"] == "degraded" or event["latency_ms"] >= 1000:
        return "high"
    if event["latency_ms"] >= 400:
        return "warning"
    return "info"

def record_for(data):
    event = normalize(data)
    return {**event, "severity": classify(event), "fingerprint": fingerprint(event),
            "service_time": event["observed_at"] + "#" + event["event_id"]}

def process(data, store):
    """One conditional durable write; a replay is safe, a changed UUID is not."""
    return store.put(record_for(data))

def limit_value(value):
    try:
        n = int(value)
    except (ValueError, TypeError) as exc:
        raise ValidationError("limit must be an integer 1–100") from exc
    if not 1 <= n <= 100:
        raise ValidationError("limit must be an integer 1–100")
    return n
