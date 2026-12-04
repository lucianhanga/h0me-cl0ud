from contextlib import closing, redirect_stderr, redirect_stdout
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
import unittest.mock


ROLE = Path(__file__).resolve().parents[1]
SCRIPT = ROLE / "files" / "h0me-monitoring-restore"
BACKUP = ROLE / "files" / "h0me-monitoring-backup"


def load_restore():
    loader = importlib.machinery.SourceFileLoader("restore", str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class RestoreTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "backups"
        self.source.mkdir()
        database = self.root / "grafana.db"
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("CREATE TABLE fixture (value TEXT)")
            connection.execute("INSERT INTO fixture VALUES ('recovered')")
            connection.commit()
        config = self.root / "grafana.ini"
        config.write_text("[security]\nadmin_password = recovered-private-password\n")
        alertmanager = self.root / "alertmanager"
        alertmanager.mkdir()
        (alertmanager / "nflog").write_bytes(b"recovered-nflog")
        (alertmanager / "silences").write_bytes(b"recovered-silences")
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
        self.archive = self.source / os.readlink(self.source / "latest.tar.gz")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def live_state(self):
        live = self.root / "live"
        database = live / "var/lib/grafana/grafana.db"
        config = live / "etc/grafana/grafana.ini"
        alertmanager = live / "var/lib/prometheus/alertmanager"
        database.parent.mkdir(parents=True)
        config.parent.mkdir(parents=True)
        alertmanager.mkdir(parents=True)
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("CREATE TABLE fixture (value TEXT)")
            connection.execute("INSERT INTO fixture VALUES ('original')")
            connection.commit()
        config.write_text("[security]\nadmin_password = original-private-password\n")
        (alertmanager / "nflog").write_bytes(b"original-nflog")
        (alertmanager / "silences").write_bytes(b"original-silences")
        return live

    def assert_original(self, live):
        self.assertIn("original-private-password", (live / "etc/grafana/grafana.ini").read_text())
        self.assertEqual((live / "var/lib/prometheus/alertmanager/nflog").read_bytes(), b"original-nflog")
        self.assertEqual((live / "var/lib/prometheus/alertmanager/silences").read_bytes(), b"original-silences")
        with closing(sqlite3.connect(live / "var/lib/grafana/grafana.db")) as connection:
            self.assertEqual(connection.execute("SELECT value FROM fixture").fetchone()[0], "original")

    def test_extracts_only_expected_private_members(self):
        module = load_restore()
        destination = self.root / "extracted"
        destination.mkdir()
        state = module.extract_archive(self.archive, destination)
        self.assertEqual(state["grafana_config"].read_bytes(), (self.root / "grafana.ini").read_bytes())
        self.assertEqual(state["nflog"].read_bytes(), b"recovered-nflog")
        with closing(sqlite3.connect(state["grafana_db"])) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_rejects_unsafe_archive_member(self):
        module = load_restore()
        unsafe = self.source / "unsafe.tar.gz"
        with tarfile.open(self.archive, "r:gz") as source, tarfile.open(unsafe, "w:gz") as target:
            for member in source.getmembers():
                payload = source.extractfile(member).read()
                member.size = len(payload)
                target.addfile(member, io.BytesIO(payload))
            member = tarfile.TarInfo("../escape")
            member.mode = 0o600
            target.addfile(member, io.BytesIO(b"unsafe"))
        destination = self.root / "unsafe-extract"
        destination.mkdir()
        with self.assertRaises(Exception):
            module.extract_archive(unsafe, destination)
        self.assertFalse((self.root / "escape").exists())

    def test_controlled_recovery_replaces_private_state(self):
        module = load_restore()
        live = self.live_state()
        units = []
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            duration = module.controlled_recovery(
                self.archive,
                live_root=live,
                run_units=lambda action: units.append(action),
                healthcheck=lambda state: None,
            )
        self.assertGreaterEqual(duration, 0)
        self.assertIn("recovered-private-password", (live / "etc/grafana/grafana.ini").read_text())
        self.assertEqual((live / "var/lib/prometheus/alertmanager/nflog").read_bytes(), b"recovered-nflog")
        with closing(sqlite3.connect(live / "var/lib/grafana/grafana.db")) as connection:
            self.assertEqual(connection.execute("SELECT value FROM fixture").fetchone()[0], "recovered")
        self.assertNotIn("recovered-private-password", output.getvalue())
        self.assertNotIn("original-private-password", output.getvalue())

    def test_failed_healthcheck_rolls_back_original_state(self):
        module = load_restore()
        live = self.live_state()

        def unhealthy(state):
            raise module.RecoveryError("fixture health failure")

        with self.assertRaises(module.RecoveryError):
            module.controlled_recovery(
                self.archive,
                live_root=live,
                run_units=lambda action: None,
                healthcheck=unhealthy,
            )
        self.assert_original(live)

    def test_isolated_grafana_config_preserves_auth_and_uses_temporary_paths(self):
        module = load_restore()
        state = module.extract_archive(self.archive, self.root / "config-source")
        destination = self.root / "isolated.ini"
        module.write_isolated_grafana_config(
            state["grafana_config"],
            destination,
            13000,
            self.root / "data",
            self.root / "logs",
            self.root / "plugins",
        )
        parser = module.configparser.ConfigParser(interpolation=None)
        parser.read(destination)
        self.assertEqual(parser.get("server", "http_port"), "13000")
        self.assertEqual(parser.get("server", "http_addr"), "127.0.0.1")
        self.assertEqual(parser.get("paths", "data"), str(self.root / "data"))
        self.assertEqual(parser.get("security", "admin_password"), "recovered-private-password")
        self.assertTrue(parser.getboolean("plugins", "preinstall_disabled"))

    def test_plain_text_readiness_endpoint(self):
        module = load_restore()
        with unittest.mock.patch.object(module.urllib.request, "urlopen", return_value=io.BytesIO(b"OK")):
            self.assertEqual(module.wait_ready(19093, "/-/ready"), "OK")

    def test_apply_requires_explicit_approval(self):
        live = self.live_state()
        environment = os.environ.copy()
        environment["H0ME_RESTORE_LIVE_ROOT"] = str(live)
        environment.pop("H0ME_RECOVERY_APPROVE", None)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--archive", str(self.archive), "--apply"],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assert_original(live)
        self.assertNotIn("original-private-password", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
