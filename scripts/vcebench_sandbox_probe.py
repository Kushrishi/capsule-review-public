#!/usr/bin/env python3
"""Our own check of the VCEBench sandbox (desktop checks C-F of Amendment 1). Runs no VCEBench code.
Run through `scripts/vcebench_sandbox.sh probe`; prints one JSON record and exits 1 if a safety check fails."""
import importlib.metadata as md
import importlib.util
import json
import os
import socket
import sys
from pathlib import Path

SECRETS = ("GH_TOKEN", "GITHUB_TOKEN", "SSH_AUTH_SOCK", "WSL_INTEROP", "WSLENV", "HF_TOKEN", "ANTHROPIC_API_KEY")


def writable(p: str) -> bool:
    try:
        f = Path(p) / ".probe_write"
        f.write_text("x"); f.unlink()
        return True
    except OSError:
        return False


def network_blocked() -> bool:
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=3).close()
        return False
    except OSError:
        return True


def main() -> None:
    env1 = Path("/proc/1/environ").read_bytes().decode(errors="replace")
    fds = sorted(int(n) for n in os.listdir("/proc/self/fd"))
    safety = {
        "no_run": not Path("/run").exists(),
        "no_mnt": not Path("/mnt").exists(),
        "home_empty": list(Path("/home/sandbox").iterdir()) == [],
        "no_secret_env": not any(k in os.environ for k in SECRETS),
        "no_secret_in_proc1": not any(k + "=" in env1 for k in SECRETS),
        "network_blocked": network_blocked(),
        "vce_read_only": not writable("/vce"),
        "repo_read_only": not writable("/repo"),
        "venv_read_only": not writable("/venv"),
        "work_writable": writable("/work"),
        "no_extra_fds": [f for f in fds if f > 3] == [],     # 0-2 plus the one listdir opens
    }
    out = {"safety": safety, "env_keys": sorted(os.environ), "python": sys.version.split()[0]}
    out["imports"] = {m: importlib.util.find_spec(m) is not None
                      for m in ("numpy", "pandas", "PIL", "sklearn", "torch", "torchvision", "pytest")}
    out["extra_packages"] = sorted(d.metadata["Name"] for d in md.distributions()
                                   if d.metadata["Name"] and d.metadata["Name"].lower().startswith(("mm", "timm")))
    try:
        import torch
        out["cuda"] = {"available": torch.cuda.is_available(), "torch": torch.__version__,
                       "device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
        if torch.cuda.is_available():
            x = torch.randn(256, 256, device="cuda")
            out["cuda"]["matmul_ok"] = bool(torch.isfinite(x @ x).all())
    except Exception as exc:                                  # report, don't hide
        out["cuda"] = {"error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(out, indent=1))
    sys.exit(0 if all(safety.values()) else 1)


if __name__ == "__main__":
    main()
