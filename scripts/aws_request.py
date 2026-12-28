#!/usr/bin/env python3
"""Explicitly invoke your own deployed IAM-protected API (requires boto3)."""
import argparse
import json
import sys
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Full HTTPS API Gateway URL from your own stack")
    parser.add_argument("--region", required=True)
    parser.add_argument("--file", help="JSON file for POST; omit for GET")
    args = parser.parse_args()
    host = urlparse(args.url)
    # Avoid sending signed credentials to arbitrary destinations.
    suffix = ".execute-api." + args.region + ".amazonaws.com"
    if host.scheme != "https" or not host.hostname or not host.hostname.endswith(suffix) or host.username or host.password or host.port not in (None, 443):
        parser.error("URL must be an AWS API Gateway HTTPS endpoint in the specified region")
    import boto3
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest
    from urllib.request import build_opener, HTTPRedirectHandler
    from pathlib import Path

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None

    data = Path(args.file).read_bytes() if args.file else None
    method = "POST" if args.file else "GET"
    headers = {"content-type": "application/json"} if data is not None else {}
    credentials = boto3.Session().get_credentials()
    if credentials is None:
        parser.error("No AWS credentials found. Configure an authorized AWS profile.")
    request = AWSRequest(method=method, url=args.url, data=data, headers=headers)
    SigV4Auth(credentials.get_frozen_credentials(), "execute-api", args.region).add_auth(request)
    prepared = request.prepare()
    try:
        with build_opener(NoRedirect()).open(Request(prepared.url, data=data,
                headers=dict(prepared.headers), method=method), timeout=20) as response:
            print(f"HTTP {response.status}")
            print(json.dumps(json.loads(response.read()), indent=2))
    except HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode(errors='replace')}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
