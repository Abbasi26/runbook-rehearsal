import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b"mode: [offline]\n", "mode must be live or offline"),
        (b"12: true\n", "config keys must be strings"),
        (b"mode: \xff\n", "config is not UTF-8"),
        (b"timeouts: {1: 2, bogus: 3}\n", "timeouts keys must be strings"),
        (b"http: [proxy]\n", "http must be a mapping"),
        (b"failUnder: .nan\n", "failUnder must be between 0 and 100"),
        (b"timeouts: {dnsSeconds: .nan}\n", "timeouts.dnsSeconds must be between 0.1 and 60"),
        (b"failUnder: " + b"9" * 400 + b"\n", "failUnder must be between 0 and 100"),
        (b"directory: {provider: [stub]}\n", "directory.provider must be none, stub, ldap, or graph"),
    ],
)
def test_check_refuses_invalid_config_cleanly(tmp_path, payload, message):
    config = tmp_path / "rehearse.yaml"
    config.write_bytes(payload)
    output = tmp_path / "output"
    project = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            sys.executable, "-m", "rehearse", "check",
            str(project / "examples" / "runbook.example.yaml"),
            "--config", str(config), "--offline", "--output", str(output),
        ],
        env={**os.environ, "PYTHONPATH": str(project / "src")},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2, result.stderr
    assert message in result.stderr
    assert "Traceback" not in result.stderr
    assert not output.exists()
