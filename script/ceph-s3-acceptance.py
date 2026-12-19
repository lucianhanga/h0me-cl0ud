#!/usr/bin/env python3
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
from urllib.parse import urlsplit


STATUS_MARKER = "\nH0ME_HTTP_STATUS:"
DISABLED_LIFECYCLE = """<?xml version="1.0" encoding="UTF-8"?>
<LifecycleConfiguration xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
  <Rule>
    <ID>owner-disabled-acceptance</ID>
    <Status>Disabled</Status>
    <Filter><Prefix>archive/</Prefix></Filter>
    <Transition><Days>30</Days><StorageClass>STANDARD_IA</StorageClass></Transition>
  </Rule>
</LifecycleConfiguration>
"""


class S3Error(RuntimeError):
    pass


class S3Client:
    def __init__(self, endpoint, credentials, cacert, work_directory):
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme != "https" or
            parsed.hostname not in {"localhost", "127.0.0.1"} or
            parsed.port != 9443 or
            parsed.username is not None or
            parsed.path not in {"", "/"} or
            parsed.query or
            parsed.fragment
        ):
            raise S3Error("S3 acceptance requires an HTTPS loopback endpoint on port 9443")
        self.endpoint = endpoint.rstrip("/")
        self.cacert = str(cacert)
        self.curl = shutil.which("curl")
        if not self.curl:
            raise S3Error("curl is not available")
        document = json.loads(Path(credentials).read_text())
        access_key = document["access_key"]
        secret_key = document["secret_key"]
        self.config = Path(work_directory) / "curl.conf"
        self.config.write_text(
            "user = " + json.dumps(f"{access_key}:{secret_key}") + "\n"
            + 'aws-sigv4 = "aws:amz:default:s3"\n'
        )
        os.chmod(self.config, 0o600)

    def request(self, method, path, data=None, storage_class=None, expected=(200,)):
        args = [
            self.curl,
            "--disable",
            "--proto", "https",
            "--silent",
            "--show-error",
            "--config", str(self.config),
            "--cacert", self.cacert,
            "--write-out", STATUS_MARKER + "%{http_code}",
        ]
        if method == "HEAD":
            args.append("--head")
        else:
            args.extend(["--request", method])
        if storage_class:
            args.extend(["--header", f"x-amz-storage-class: {storage_class}"])
        if data is not None:
            args.extend([
                "--header", "Content-Type: application/xml" if path.endswith("?lifecycle") else "Content-Type: application/octet-stream",
                "--data-binary", "@-",
            ])
        args.append(self.endpoint + path)
        result = subprocess.run(
            args,
            input=(data.encode() if isinstance(data, str) else data) or b"",
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise S3Error(f"{method} {path}: curl transport failure {result.returncode}")
        output = result.stdout
        body, separator, status_text = output.rpartition(STATUS_MARKER.encode())
        if not separator:
            raise S3Error(f"{method} {path}: missing HTTP status")
        status = int(status_text)
        if status not in expected:
            raise S3Error(f"{method} {path}: unexpected HTTP {status}")
        return status, body


def storage_class(headers):
    for line in headers.decode().splitlines():
        if line.lower().startswith("x-amz-storage-class:"):
            return line.split(":", 1)[1].strip().upper()
    return "STANDARD"


def run_acceptance(args):
    bucket = f"{args.bucket_prefix}-{uuid.uuid4().hex[:12]}"
    objects = ["hot.txt", "cold.txt"]
    with tempfile.TemporaryDirectory(prefix="ceph-s3-acceptance-") as directory:
        client = S3Client(args.endpoint, args.credentials, args.cacert, directory)
        bucket_created = False
        try:
            client.request("PUT", f"/{bucket}")
            bucket_created = True

            _, missing_lifecycle = client.request("GET", f"/{bucket}?lifecycle", expected=(404,))
            if b"NoSuchLifecycleConfiguration" not in missing_lifecycle:
                raise S3Error("fresh bucket did not return NoSuchLifecycleConfiguration")

            for key, tier in [("hot.txt", "STANDARD"), ("cold.txt", "STANDARD_IA")]:
                payload = f"h0me {tier} acceptance object\n"
                client.request("PUT", f"/{bucket}/{key}", data=payload, storage_class=tier)
                _, headers = client.request("HEAD", f"/{bucket}/{key}")
                if storage_class(headers) != tier:
                    raise S3Error(f"{key}: expected {tier}, got {storage_class(headers)}")
                _, body = client.request("GET", f"/{bucket}/{key}")
                if body.decode() != payload:
                    raise S3Error(f"{key}: read-back content differs")

            _, listing = client.request("GET", f"/{bucket}")
            for key in objects:
                if f"<Key>{key}</Key>".encode() not in listing:
                    raise S3Error(f"bucket listing does not contain {key}")

            client.request("PUT", f"/{bucket}?lifecycle", data=DISABLED_LIFECYCLE)
            _, lifecycle = client.request("GET", f"/{bucket}?lifecycle")
            for expected in [b"owner-disabled-acceptance", b"<Status>Disabled</Status>", b"STANDARD_IA"]:
                if expected not in lifecycle:
                    raise S3Error("owner lifecycle read-back is incomplete")
            client.request("DELETE", f"/{bucket}?lifecycle", expected=(204,))
        finally:
            cleanup_errors = []
            if bucket_created:
                for method, path in [
                    ("DELETE", f"/{bucket}?lifecycle"),
                    *[("DELETE", f"/{bucket}/{key}") for key in objects],
                    ("DELETE", f"/{bucket}"),
                ]:
                    try:
                        client.request(method, path, expected=(204, 404))
                    except Exception as error:
                        cleanup_errors.append(str(error))
            active_exception = sys.exc_info()[0] is not None
            if cleanup_errors and not active_exception:
                raise S3Error("acceptance cleanup failed")
            if cleanup_errors:
                print("S3 acceptance cleanup also encountered errors", file=sys.stderr)
    return bucket


def main():
    parser = argparse.ArgumentParser(description="Exercise and clean up the h0me-cl0ud S3 object service")
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--credentials", required=True)
    parser.add_argument("--cacert", required=True)
    parser.add_argument("--bucket-prefix", default="h0me-acceptance")
    args = parser.parse_args()
    try:
        bucket = run_acceptance(args)
    except Exception as error:
        print(f"S3 acceptance failed: {error}", file=sys.stderr)
        return 1
    print(f"S3 acceptance passed for {bucket}; hot/cold, no-default-lifecycle, disabled owner lifecycle, and cleanup verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
