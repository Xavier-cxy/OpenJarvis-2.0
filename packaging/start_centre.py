# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Finder launch adapter for the configured OpenJarvis installation."""
import fcntl
from http.client import HTTPException
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


class LocalResponseOnly(HTTPRedirectHandler):
    """An unrelated service on this port must not redirect the startup probe."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


LOCAL_HTTP = build_opener(ProxyHandler({}), LocalResponseOnly())


def ready(base):
    try:
        with LOCAL_HTTP.open(base + "/centre", timeout=8) as response:
            return response.status == 200 and b"<title>OpenJarvis</title>" in response.read(4096)
    except (OSError, URLError, HTTPException):
        return False


def launch(port=8766):
    base = f"http://127.0.0.1:{port}"
    state = Path.home() / "Library/Logs/Jarvis Command Centre"
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (state / f"launch-{port}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if ready(base):
            return base + "/centre"
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(f"Port {port} is occupied. Quit the program using it and open Jarvis again.")
        from openjarvis.engine.fallback import FallbackEngine
        models = FallbackEngine().list_models()
        if not models:
            raise RuntimeError("Check the provider order in the OpenJarvis configuration.")
        executable = Path(sys.executable).with_name("jarvis")
        log = state / "service.log"
        with os.fdopen(os.open(log, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600), "ab") as output:
            child = subprocess.Popen(
                [str(executable), "serve", "--host", "127.0.0.1", "--port", str(port),
                 "--engine", "fallback", "--model", models[0]],
                cwd=Path.home() / "OpenJarvis", stdin=subprocess.DEVNULL, stdout=output,
                stderr=subprocess.STDOUT, start_new_session=True,
            )
        deadline = time.monotonic() + 600
        while child.poll() is None and time.monotonic() < deadline:
            if ready(base):
                return base + "/centre"
            time.sleep(.5)
        if child.poll() is None:
            child.terminate()
        raise RuntimeError(f"Jarvis could not start. See {log}.")


if __name__ == "__main__":
    try:
        print(launch())
    except (OSError, RuntimeError) as exc:
        sys.exit(str(exc))
