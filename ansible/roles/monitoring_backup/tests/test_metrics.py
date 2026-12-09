import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "files" / "h0me-monitoring-backup-metrics"


class BackupMetricsTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.local_state = self.root / "local.json"
        self.offsite_state = self.root / "offsite.json"
        self.output = self.root / "monitoring-backup.prom"
        self.systemctl = self.root / "systemctl"
        self.systemctl.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "offsite='offsite' in ' '.join(sys.argv)\n"
            "start=80000000 if offsite else 90000000\n"
            "end=83000000 if offsite else 92500000\n"
            "print('ActiveState=' + ('failed' if offsite else 'inactive'))\n"
            "print('Result=' + ('exit-code' if offsite else 'success'))\n"
            "print('ExecMainStatus=' + ('1' if offsite else '0'))\n"
            "print(f'ExecMainStartTimestampMonotonic={start}')\n"
            "print(f'ExecMainExitTimestampMonotonic={end}')\n"
        )
        self.systemctl.chmod(0o755)
        self.environment = os.environ.copy()
        self.environment.update(
            {
                "H0ME_BACKUP_METRICS_LOCAL_STATE": str(self.local_state),
                "H0ME_BACKUP_METRICS_OFFSITE_STATE": str(self.offsite_state),
                "H0ME_BACKUP_METRICS_OUTPUT": str(self.output),
                "H0ME_BACKUP_METRICS_SYSTEMCTL_COMMAND": str(self.systemctl),
                "H0ME_BACKUP_METRICS_NOW_EPOCH": "1700000000",
                "H0ME_BACKUP_METRICS_MONOTONIC_US": "100000000",
            }
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def write_state(self):
        self.local_state.write_text(json.dumps({
            "created_at": "2023-11-14T22:12:20Z",
            "size": 1000,
            "secret": "fixture-secret-local",
            "archive": "monitoring-private.tar.gz",
        }))
        self.offsite_state.write_text(json.dumps({
            "verified_at": "2023-11-14T22:11:20Z",
            "size": 1100,
            "secret": "fixture-secret-offsite",
            "object": "de-muc-1/mgmt-01/monitoring/private.tar.gz.age",
        }))

    def run_metrics(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            env=self.environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )

    def samples(self):
        return {
            line.split()[0]: float(line.split()[1])
            for line in self.output.read_text().splitlines()
            if line and not line.startswith("#")
        }

    def assert_no_sensitive_output(self, result):
        text = self.output.read_text() + result.stdout + result.stderr
        for forbidden in (
            "fixture-secret-local", "fixture-secret-offsite", "monitoring-private",
            "private.tar.gz.age", "/etc/", "de-muc-1/mgmt-01/monitoring/",
        ):
            self.assertNotIn(forbidden, text)

    def test_exports_healthy_local_and_failed_offsite_metrics(self):
        self.write_state()
        result = self.run_metrics()
        self.assertEqual(result.returncode, 0, result.stderr)
        samples = self.samples()
        self.assertEqual(samples['h0me_monitoring_backup_last_success_timestamp_seconds{scope="local"}'], 1699999940)
        self.assertEqual(samples['h0me_monitoring_backup_last_success_timestamp_seconds{scope="offsite"}'], 1699999880)
        self.assertEqual(samples['h0me_monitoring_backup_last_attempt_timestamp_seconds{scope="local"}'], 1699999990)
        self.assertEqual(samples['h0me_monitoring_backup_last_attempt_timestamp_seconds{scope="offsite"}'], 1699999980)
        self.assertEqual(samples['h0me_monitoring_backup_last_attempt_success{scope="local"}'], 1)
        self.assertEqual(samples['h0me_monitoring_backup_last_attempt_success{scope="offsite"}'], 0)
        self.assertEqual(samples['h0me_monitoring_backup_last_duration_seconds{scope="local"}'], 2.5)
        self.assertEqual(samples['h0me_monitoring_backup_last_duration_seconds{scope="offsite"}'], 3)
        self.assertEqual(samples['h0me_monitoring_backup_size_bytes{scope="local"}'], 1000)
        self.assertEqual(samples['h0me_monitoring_backup_size_bytes{scope="offsite"}'], 1100)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o644)
        self.assert_no_sensitive_output(result)

    def test_missing_or_corrupt_state_keeps_attempt_metrics(self):
        self.local_state.write_text("not json")
        result = self.run_metrics()
        self.assertEqual(result.returncode, 0, result.stderr)
        samples = self.samples()
        self.assertIn('h0me_monitoring_backup_last_attempt_success{scope="local"}', samples)
        self.assertIn('h0me_monitoring_backup_last_attempt_success{scope="offsite"}', samples)
        self.assertFalse(any("last_success_timestamp" in name for name in samples))
        self.assertFalse(any("size_bytes" in name for name in samples))

    def test_atomic_replacement_leaves_no_temporary_files(self):
        self.write_state()
        self.output.write_text("old metrics\n")
        result = self.run_metrics()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("old metrics", self.output.read_text())
        self.assertEqual(list(self.root.glob(".monitoring-backup-*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
