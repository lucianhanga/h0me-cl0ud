import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "script/ceph-s3-acceptance.py"

FAKE_CURL = r'''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import stat
import sys
from urllib.parse import urlsplit

args = sys.argv[1:]
config_path = Path(args[args.index("--config") + 1])
config = config_path.read_text()
state_path = Path(os.environ["FAKE_CURL_STATE"])
state = json.loads(state_path.read_text()) if state_path.exists() else {"bucket": False, "objects": {}, "lifecycle": None, "failed": False}
method = "HEAD" if "--head" in args else (args[args.index("--request") + 1] if "--request" in args else "GET")
url = args[-1]
parsed = urlsplit(url)
path = parsed.path
query = parsed.query
headers = [args[index + 1] for index, value in enumerate(args) if value == "--header"]
data = sys.stdin.read() if "--data-binary" in args else ""
record = {
    "args": args,
    "method": method,
    "path": path,
    "query": query,
    "headers": headers,
    "config_mode": stat.S_IMODE(config_path.stat().st_mode),
    "config_has_credentials": 'user = "test-access:test-secret"' in config,
    "config_has_sigv4": 'aws-sigv4 = "aws:amz:default:s3"' in config,
}
with Path(os.environ["FAKE_CURL_LOG"]).open("a") as stream:
    stream.write(json.dumps(record) + "\n")

status = 200
body = ""
head_class = None
failure_target = os.environ.get("FAKE_CURL_FAIL_ONCE")
if failure_target in {f"{method} {path}", f"{method} {path.rsplit('/', 1)[-1]}"} and not state["failed"]:
    state["failed"] = True
    status = 500
    body = "injected failure"
elif method == "PUT" and query == "lifecycle":
    state["lifecycle"] = data
    status = 200
elif method == "GET" and query == "lifecycle":
    if state["lifecycle"] is None:
        status = 404
        body = "<Error><Code>NoSuchLifecycleConfiguration</Code></Error>"
    else:
        body = state["lifecycle"]
elif method == "DELETE" and query == "lifecycle":
    state["lifecycle"] = None
    status = 204
elif method == "PUT" and path.count("/") == 1:
    state["bucket"] = True
elif method == "DELETE" and path.count("/") == 1:
    state["bucket"] = False
    status = 204
elif method == "PUT":
    key = path.rsplit("/", 1)[-1]
    storage_class = next((value.split(":", 1)[1].strip() for value in headers if value.lower().startswith("x-amz-storage-class:")), "STANDARD")
    state["objects"][key] = {"data": data, "class": storage_class}
elif method in {"GET", "HEAD"} and path.count("/") > 1:
    key = path.rsplit("/", 1)[-1]
    obj = state["objects"].get(key)
    if obj is None:
        status = 404
    else:
        body = "" if method == "HEAD" else obj["data"]
        head_class = obj["class"]
elif method == "DELETE":
    state["objects"].pop(path.rsplit("/", 1)[-1], None)
    status = 204
elif method == "GET" and state["bucket"]:
    body = "<ListBucketResult>" + "".join(f"<Key>{key}</Key>" for key in sorted(state["objects"])) + "</ListBucketResult>"
else:
    status = 404

state_path.write_text(json.dumps(state))
if method == "HEAD":
    sys.stdout.write(f"HTTP/1.1 {status} OK\r\n")
    if head_class and head_class != "STANDARD":
        sys.stdout.write(f"x-amz-storage-class: {head_class}\r\n")
    sys.stdout.write("\r\n")
else:
    sys.stdout.write(body)
sys.stdout.write(f"\nH0ME_HTTP_STATUS:{status}")
'''


class CephS3AcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="ceph-s3-test-")
        root = Path(self.directory.name)
        self.bin = root / "bin"
        self.bin.mkdir()
        fake = self.bin / "curl"
        fake.write_text(FAKE_CURL)
        fake.chmod(0o755)
        self.credentials = root / "credentials.json"
        self.credentials.write_text(json.dumps({"access_key": "test-access", "secret_key": "test-secret"}))
        self.credentials.chmod(0o600)
        self.cacert = root / "ca.crt"
        self.cacert.write_text("test public certificate\n")
        self.state = root / "state.json"
        self.log = root / "calls.jsonl"
        self.environment = dict(os.environ)
        self.environment.update({
            "PATH": f"{self.bin}:{self.environment['PATH']}",
            "FAKE_CURL_STATE": str(self.state),
            "FAKE_CURL_LOG": str(self.log),
        })

    def tearDown(self):
        self.directory.cleanup()

    def run_acceptance(self, failure=None, endpoint="https://localhost:9443"):
        environment = dict(self.environment)
        if failure:
            environment["FAKE_CURL_FAIL_ONCE"] = failure
        return subprocess.run(
            [
                sys.executable, str(SCRIPT),
                "--endpoint", endpoint,
                "--credentials", str(self.credentials),
                "--cacert", str(self.cacert),
                "--bucket-prefix", "h0me-test",
            ],
            env=environment,
            capture_output=True,
            text=True,
            timeout=20,
        )

    def assert_secret_safe_calls(self, result):
        self.assertNotIn("test-access", result.stdout + result.stderr)
        self.assertNotIn("test-secret", result.stdout + result.stderr)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertGreater(len(calls), 0)
        for call in calls:
            joined = " ".join(call["args"])
            self.assertEqual(call["args"][0], "--disable")
            self.assertIn("--proto", call["args"])
            self.assertIn("https", call["args"])
            self.assertNotIn("test-access", joined)
            self.assertNotIn("test-secret", joined)
            self.assertNotIn(" -k ", f" {joined} ")
            self.assertNotIn("--insecure", joined)
            self.assertIn("--cacert", call["args"])
            self.assertEqual(call["config_mode"], 0o600)
            self.assertTrue(call["config_has_credentials"])
            self.assertTrue(call["config_has_sigv4"])
        return calls

    def test_owner_controlled_s3_acceptance_and_cleanup(self):
        result = self.run_acceptance()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("S3 acceptance passed", result.stdout)
        calls = self.assert_secret_safe_calls(result)
        self.assertGreater(len(calls), 10)
        hot_write = next(call for call in calls if call["method"] == "PUT" and call["path"].endswith("/hot.txt"))
        cold_write = next(call for call in calls if call["method"] == "PUT" and call["path"].endswith("/cold.txt"))
        self.assertIn("x-amz-storage-class: STANDARD", hot_write["headers"])
        self.assertIn("x-amz-storage-class: STANDARD_IA", cold_write["headers"])
        lifecycle_writes = [call for call in calls if call["method"] == "PUT" and call["query"] == "lifecycle"]
        self.assertEqual(len(lifecycle_writes), 1)
        self.assertTrue(any(call["method"] == "DELETE" and call["query"] == "lifecycle" for call in calls))
        state = json.loads(self.state.read_text())
        self.assertFalse(state["bucket"])
        self.assertEqual(state["objects"], {})
        self.assertIsNone(state["lifecycle"])

    def test_rejects_plaintext_http_before_calling_curl(self):
        result = self.run_acceptance(endpoint="http://localhost:9443")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HTTPS", result.stderr)
        self.assertFalse(self.log.exists())

    def test_failure_still_removes_test_bucket_and_credentials_config(self):
        result = self.run_acceptance(failure="GET hot.txt")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("S3 acceptance failed", result.stderr)
        self.assert_secret_safe_calls(result)
        state = json.loads(self.state.read_text())
        self.assertFalse(state["bucket"])
        self.assertEqual(state["objects"], {})
        self.assertIsNone(state["lifecycle"])


if __name__ == "__main__":
    unittest.main()
