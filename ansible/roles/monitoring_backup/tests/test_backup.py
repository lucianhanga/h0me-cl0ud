from contextlib import closing
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "files" / "h0me-monitoring-backup"
EXPECTED_MEMBERS = {
    "manifest.json",
    "grafana/grafana.db",
    "grafana/grafana.ini",
    "alertmanager/nflog",
    "alertmanager/silences",
}


class MonitoringBackupTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.grafana_db = self.root / "sources" / "grafana.db"
        self.grafana_config = self.root / "sources" / "grafana.ini"
        self.alertmanager = self.root / "sources" / "alertmanager"
        self.destination = self.root / "backups"
        self.alertmanager.mkdir(parents=True)
        self.destination.mkdir(mode=0o700)

        with closing(sqlite3.connect(self.grafana_db)) as connection:
            connection.execute("CREATE TABLE fixture (value TEXT NOT NULL)")
            connection.execute("INSERT INTO fixture VALUES ('present')")
            connection.commit()
        self.grafana_config.write_text(
            "[security]\nadmin_password = fixture-admin-secret\n"
            "secret_key = fixture-encryption-secret\n",
            encoding="utf-8",
        )
        (self.alertmanager / "nflog").write_bytes(b"fixture-nflog-state")
        (self.alertmanager / "silences").write_bytes(b"fixture-silence-state")

        self.environment = os.environ.copy()
        self.environment.update(
            {
                "H0ME_BACKUP_GRAFANA_DB": str(self.grafana_db),
                "H0ME_BACKUP_GRAFANA_CONFIG": str(self.grafana_config),
                "H0ME_BACKUP_ALERTMANAGER_DIR": str(self.alertmanager),
                "H0ME_BACKUP_DESTINATION": str(self.destination),
            }
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def run_backup(self, *arguments):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            capture_output=True,
            text=True,
            env=self.environment,
            timeout=15,
            check=False,
        )
        output = result.stdout + result.stderr
        self.assertNotIn("fixture-admin-secret", output)
        self.assertNotIn("fixture-encryption-secret", output)
        return result

    def known_good_state(self):
        return {
            "latest": os.readlink(self.destination / "latest.tar.gz"),
            "metadata": (self.destination / "last-success.json").read_bytes(),
            "archives": sorted(path.name for path in self.destination.glob("monitoring-*.tar.gz")),
        }

    def assert_known_good_preserved(self, before, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.known_good_state(), before)
        self.assertEqual(list(self.destination.glob(".monitoring-backup-*")), [])

    def test_create_and_verify_complete_archive(self):
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)

        archives = list(self.destination.glob("monitoring-*.tar.gz"))
        self.assertEqual(len(archives), 1)
        archive = archives[0]
        self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o600)
        latest = self.destination / "latest.tar.gz"
        self.assertTrue(latest.is_symlink())
        self.assertEqual(os.readlink(latest), archive.name)
        self.assertEqual(
            stat.S_IMODE((self.destination / "last-success.json").stat().st_mode),
            0o600,
        )

        with tarfile.open(archive, "r:gz") as bundle:
            self.assertEqual(set(bundle.getnames()), EXPECTED_MEMBERS)
            for member in bundle.getmembers():
                self.assertTrue(member.isfile())
                self.assertEqual(member.mode, 0o600)
            manifest = json.load(bundle.extractfile("manifest.json"))
            self.assertEqual(manifest["format_version"], 1)
            self.assertTrue(manifest["created_at"].endswith("Z"))
            self.assertEqual(set(manifest["files"]), EXPECTED_MEMBERS - {"manifest.json"})
            for name, recorded in manifest["files"].items():
                payload = bundle.extractfile(name).read()
                self.assertEqual(recorded["size"], len(payload))
                self.assertEqual(recorded["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(
                bundle.extractfile("grafana/grafana.ini").read(),
                self.grafana_config.read_bytes(),
            )
            self.assertEqual(
                bundle.extractfile("alertmanager/nflog").read(),
                b"fixture-nflog-state",
            )
            restored_db = self.root / "restored.db"
            restored_db.write_bytes(bundle.extractfile("grafana/grafana.db").read())

        with closing(sqlite3.connect(restored_db)) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(connection.execute("SELECT value FROM fixture").fetchone()[0], "present")

        verification = self.run_backup("--verify-latest")
        self.assertEqual(verification.returncode, 0, verification.stderr)

    def test_missing_grafana_database_preserves_known_good(self):
        self.assertEqual(self.run_backup().returncode, 0)
        before = self.known_good_state()
        self.grafana_db.unlink()
        self.assert_known_good_preserved(before, self.run_backup())

    def test_corrupt_grafana_database_preserves_known_good(self):
        self.assertEqual(self.run_backup().returncode, 0)
        before = self.known_good_state()
        self.grafana_db.write_bytes(b"not a SQLite database")
        self.assert_known_good_preserved(before, self.run_backup())

    def test_missing_alertmanager_state_preserves_known_good(self):
        self.assertEqual(self.run_backup().returncode, 0)
        before = self.known_good_state()
        (self.alertmanager / "silences").unlink()
        self.assert_known_good_preserved(before, self.run_backup())

    def test_symlink_source_preserves_known_good(self):
        self.assertEqual(self.run_backup().returncode, 0)
        before = self.known_good_state()
        (self.alertmanager / "silences").unlink()
        (self.alertmanager / "silences").symlink_to(self.alertmanager / "nflog")
        self.assert_known_good_preserved(before, self.run_backup())

    def rewrite_latest(self, extra_member=None, tamper=False):
        original = self.destination / os.readlink(self.destination / "latest.tar.gz")
        replacement = self.destination / "monitoring-invalid.tar.gz"
        with tarfile.open(original, "r:gz") as source, tarfile.open(replacement, "w:gz") as target:
            for member in source.getmembers():
                payload = source.extractfile(member).read()
                if tamper and member.name == "alertmanager/silences":
                    payload += b"tampered"
                member.size = len(payload)
                target.addfile(member, io.BytesIO(payload))
            if extra_member:
                member = tarfile.TarInfo(extra_member)
                member.mode = 0o600
                target.addfile(member, io.BytesIO(b"unsafe"))
        (self.destination / "latest.tar.gz").unlink()
        (self.destination / "latest.tar.gz").symlink_to(replacement.name)

    def test_verify_rejects_checksum_mismatch(self):
        self.assertEqual(self.run_backup().returncode, 0)
        self.rewrite_latest(tamper=True)
        self.assertNotEqual(self.run_backup("--verify-latest").returncode, 0)

    def test_verify_rejects_unsafe_member(self):
        self.assertEqual(self.run_backup().returncode, 0)
        self.rewrite_latest(extra_member="../escape")
        self.assertNotEqual(self.run_backup("--verify-latest").returncode, 0)
        self.assertFalse((self.root / "escape").exists())

    def test_metrics_output_is_writable_in_both_sandboxed_services(self):
        templates = Path(__file__).resolve().parents[1] / "templates"
        for name in ("h0me-monitoring-backup.service.j2", "h0me-monitoring-offsite.service.j2"):
            with self.subTest(unit=name):
                content = (templates / name).read_text()
                self.assertIn("ProtectSystem=strict", content)
                self.assertIn("ReadWritePaths={{ monitoring_backup_metrics_output | dirname }}", content)


if __name__ == "__main__":
    unittest.main()
