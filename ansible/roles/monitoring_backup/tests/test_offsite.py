import hashlib
from contextlib import closing
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
from xml.sax.saxutils import escape


ROLE = Path(__file__).resolve().parents[1]
SCRIPT = ROLE / "files" / "h0me-monitoring-offsite"
BACKUP = ROLE / "files" / "h0me-monitoring-backup"
SAS = "sp=racwdli&sr=c&spr=https&sig=fixture-secret-sas"
PREFIX = "de-muc-1/mgmt-01/monitoring/"


class AzureFixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    @property
    def state(self):
        return self.server.state

    def blob_name(self):
        prefix = "/h0me-cl0ud-backups/"
        path = urlsplit(self.path).path
        return unquote(path[len(prefix):]) if path.startswith(prefix) else None

    def response(self, status, payload=b"", content_type="application/octet-stream"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if payload:
            self.wfile.write(payload)

    def do_PUT(self):
        if self.state.get("fail_put"):
            self.response(503)
            return
        name = self.blob_name()
        if not name:
            self.response(400)
            return
        if self.headers.get("If-None-Match") == "*" and name in self.state["blobs"]:
            self.response(409)
            return
        payload = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.state["blobs"][name] = payload
        self.response(201)

    def do_GET(self):
        query = parse_qs(urlsplit(self.path).query)
        if query.get("comp") == ["list"]:
            prefix = query.get("prefix", [""])[0]
            names = sorted(name for name in self.state["blobs"] if name.startswith(prefix))
            page_size = self.state.get("page_size", len(names) or 1)
            marker = int(query.get("marker", ["0"])[0] or 0)
            selected = names[marker:marker + page_size]
            next_marker = marker + page_size
            xml = ["<?xml version=\"1.0\" encoding=\"utf-8\"?><EnumerationResults><Blobs>"]
            xml.extend(f"<Blob><Name>{escape(name)}</Name></Blob>" for name in selected)
            xml.append("</Blobs>")
            if next_marker < len(names):
                xml.append(f"<NextMarker>{next_marker}</NextMarker>")
            xml.append("</EnumerationResults>")
            self.response(200, "".join(xml).encode(), "application/xml")
            return
        name = self.blob_name()
        if name not in self.state["blobs"]:
            self.response(404)
            return
        self.response(200, self.state["blobs"][name])

    def do_DELETE(self):
        name = self.blob_name()
        if name not in self.state["blobs"]:
            self.response(404)
            return
        del self.state["blobs"][name]
        self.response(202)


class OffsiteBackupTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "backups"
        self.source.mkdir(mode=0o700)
        self.credential = self.root / "azure.sas"
        self.credential.write_text(SAS + "\n")
        self.credential.chmod(0o600)
        self.recipient = self.root / "recipient"
        self.recipient.write_text("age1pq1fixture\n")
        self.age = self.root / "fake-age"
        self.age.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, sys\n"
            "args=sys.argv[1:]\n"
            "out=pathlib.Path(args[args.index('-o')+1])\n"
            "source=pathlib.Path(args[-1])\n"
            "out.write_bytes(b'fixture-encrypted:'+source.read_bytes())\n"
        )
        self.age.chmod(0o755)

        self.state = {"blobs": {}}
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AzureFixtureHandler)
        self.server.state = self.state
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.environment = os.environ.copy()
        self.environment.update(
            {
                "H0ME_OFFSITE_SOURCE_DIR": str(self.source),
                "H0ME_OFFSITE_STATE_FILE": str(self.source / "last-offsite-success.json"),
                "H0ME_OFFSITE_CREDENTIAL_FILE": str(self.credential),
                "H0ME_OFFSITE_RECIPIENT_FILE": str(self.recipient),
                "H0ME_OFFSITE_AGE_COMMAND": str(self.age),
                "H0ME_OFFSITE_CONTAINER_URL": f"http://127.0.0.1:{self.server.server_port}/h0me-cl0ud-backups",
                "H0ME_OFFSITE_ALLOW_INSECURE_HTTP": "YES",
                "H0ME_OFFSITE_HOSTNAME": "mgmt-01",
                "H0ME_OFFSITE_REGION": "de-muc-1",
            }
        )

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.temporary_directory.cleanup()

    def run_offsite(self, *arguments):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            capture_output=True,
            text=True,
            env=self.environment,
            timeout=20,
            check=False,
        )
        self.assertNotIn("fixture-secret-sas", result.stdout + result.stderr)
        return result

    def create_archive(self):
        source = self.root / "grafana-source"
        source.mkdir(exist_ok=True)
        database = source / "grafana.db"
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS fixture (value TEXT)")
            connection.execute("INSERT INTO fixture VALUES ('present')")
            connection.commit()
        config = source / "grafana.ini"
        config.write_text("admin_password = fixture-private-password\n")
        alertmanager = self.root / "alertmanager"
        alertmanager.mkdir(exist_ok=True)
        (alertmanager / "nflog").write_bytes(b"nflog")
        (alertmanager / "silences").write_bytes(b"silences")
        environment = os.environ.copy()
        environment.update(
            {
                "H0ME_BACKUP_GRAFANA_DB": str(database),
                "H0ME_BACKUP_GRAFANA_CONFIG": str(config),
                "H0ME_BACKUP_ALERTMANAGER_DIR": str(alertmanager),
                "H0ME_BACKUP_DESTINATION": str(self.source),
            }
        )
        subprocess.run([sys.executable, str(BACKUP)], env=environment, check=True, capture_output=True)
        return self.source / os.readlink(self.source / "latest.tar.gz")

    def seed_remote(self, name, payload):
        self.state["blobs"][name] = payload
        digest = hashlib.sha256(payload).hexdigest()
        self.state["blobs"][name + ".sha256"] = f"{digest}  {name}\n".encode()

    def test_sync_verify_and_download_latest(self):
        archive = self.create_archive()
        self.state["page_size"] = 1
        result = self.run_offsite()
        self.assertEqual(result.returncode, 0, result.stderr)
        names = list(self.state["blobs"])
        self.assertEqual(len(names), 2)
        encrypted_name = next(name for name in names if name.endswith(".age"))
        self.assertTrue(encrypted_name.startswith(PREFIX))
        self.assertIn("/2026/", encrypted_name)
        self.assertTrue(self.state["blobs"][encrypted_name].startswith(b"fixture-encrypted:"))
        self.assertNotEqual(self.state["blobs"][encrypted_name], archive.read_bytes())
        metadata = json.loads((self.source / "last-offsite-success.json").read_text())
        self.assertEqual(metadata["object"], encrypted_name)
        self.assertNotIn(SAS, json.dumps(metadata))
        self.assertEqual(stat.S_IMODE((self.source / "last-offsite-success.json").stat().st_mode), 0o600)
        self.assertEqual(self.run_offsite("--verify-latest").returncode, 0)

        download = subprocess.run(
            [sys.executable, str(SCRIPT), "--download-latest"],
            capture_output=True,
            env=self.environment,
            timeout=20,
            check=False,
        )
        self.assertEqual(download.returncode, 0)
        self.assertEqual(download.stdout, self.state["blobs"][encrypted_name])
        self.assertNotIn(b"fixture-secret-sas", download.stdout + download.stderr)

    def test_failed_new_upload_preserves_remote_and_metadata(self):
        self.create_archive()
        self.assertEqual(self.run_offsite().returncode, 0)
        before_blobs = self.state["blobs"].copy()
        before_metadata = (self.source / "last-offsite-success.json").read_bytes()
        self.create_archive()
        self.state["fail_put"] = True
        result = self.run_offsite()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.state["blobs"], before_blobs)
        self.assertEqual((self.source / "last-offsite-success.json").read_bytes(), before_metadata)

    def test_existing_remote_objects_are_never_overwritten(self):
        self.create_archive()
        self.assertEqual(self.run_offsite().returncode, 0)
        before = self.state["blobs"].copy()
        self.assertEqual(self.run_offsite().returncode, 0)
        self.assertEqual(self.state["blobs"], before)

    def test_retention_preserves_daily_weekly_latest_and_unrelated(self):
        daily = [f"202612{day:02d}T021700.000000Z" for day in range(1, 11)]
        weekly = [
            "20261004T021700.000000Z", "20261011T021700.000000Z",
            "20261018T021700.000000Z", "20261025T021700.000000Z",
            "20261101T021700.000000Z", "20261108T021700.000000Z",
            "20261115T021700.000000Z", "20261122T021700.000000Z",
            "20261129T021700.000000Z",
        ]
        names = [PREFIX + stamp[:4] + "/" + stamp[4:6] + "/monitoring-" + stamp + ".tar.gz.age" for stamp in daily + weekly]
        names += [PREFIX + "not-a-backup", "other-region/other-host/monitoring/old.tar.gz.age"]
        loader = importlib.machinery.SourceFileLoader("offsite", str(SCRIPT))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        delete = module.retention_delete(names, PREFIX)
        survivors = set(names) - delete
        for stamp in daily[3:]:
            name = PREFIX + stamp[:4] + "/" + stamp[4:6] + "/monitoring-" + stamp + ".tar.gz.age"
            self.assertIn(name, survivors)
        for stamp in daily[:3]:
            name = PREFIX + stamp[:4] + "/" + stamp[4:6] + "/monitoring-" + stamp + ".tar.gz.age"
            self.assertIn(name, delete)
        for stamp in ["20261122T021700.000000Z", "20261129T021700.000000Z"]:
            name = PREFIX + stamp[:4] + "/" + stamp[4:6] + "/monitoring-" + stamp + ".tar.gz.age"
            self.assertIn(name, survivors)
        for stamp in weekly[:-4]:
            name = PREFIX + stamp[:4] + "/" + stamp[4:6] + "/monitoring-" + stamp + ".tar.gz.age"
            self.assertIn(name, delete)
        self.assertIn(PREFIX + "not-a-backup", survivors)
        self.assertIn("other-region/other-host/monitoring/old.tar.gz.age", survivors)
        for name in list(delete):
            self.assertTrue(name.endswith(".age") or name.endswith(".age.sha256"))


if __name__ == "__main__":
    unittest.main()
