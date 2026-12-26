"""A second viewer on a busy port must say so instead of pointing at the first workspace."""
import socket
import subprocess
import sys


def test_busy_port_is_explained_before_an_address_is_printed(tmp_path):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        done = subprocess.run(
            [sys.executable, "-m", "capsule_review.cli", "--data-dir", str(tmp_path / "w"), "serve", "--port", str(port)],
            capture_output=True, text=True, timeout=60,
        )
    assert done.returncode == 1
    assert f"Port {port} is already in use" in done.stderr
    assert "--port" in done.stderr
    assert "Open http" not in done.stdout
