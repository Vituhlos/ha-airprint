"""Integration smoke test: disposable container, loopback only, no real print."""
import base64
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time


def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs).stdout


def admin_status(password):
    token = base64.b64encode(("print:" + password).encode()).decode()
    # Self-signed certificate only in this isolated loopback test.
    return run("curl", "--silent", "--show-error", "--insecure", "--max-time", "5",
               "--output", "/dev/null", "--write-out", "%{http_code}",
               "--header", "Authorization: Basic " + token,
               "https://127.0.0.1:631/admin/conf/cupsd.conf")


with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    options = path / "options.json"
    files = Path("/etc/cups/cups-files.conf")
    data = files.read_text()
    data = re.sub(r"(?m)^SystemGroup .*", "SystemGroup root lpadmin", data)
    if "SystemGroup root lpadmin" not in data:
        data += "\nSystemGroup root lpadmin\n"
    files.write_text(data)
    for level in ("warn", "info", "debug"):
        run("python3", "/cups-logging.py", "--log-level", level)
        run("cupsd", "-t")
    run("python3", "/cups-logging.py", "--log-level", "info")
    log = path / "cups.log"
    with log.open("w") as stream:
        server = subprocess.Popen(["cupsd", "-f"], stdout=stream, stderr=stream)
        try:
            for _ in range(60):
                if server.poll() is not None:
                    raise RuntimeError("CUPS failed to start")
                if subprocess.run(["lpstat", "-r"], capture_output=True).returncode == 0:
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError("CUPS unavailable")
            for password in ("test-only-long-password", "changed:test-password"):
                options.write_text(json.dumps({"cups_admin_password": password}))
                run("python3", "/cups-admin.py", str(options))
                assert admin_status(password) == "200"
                assert admin_status("wrong-password") == "401"
            # Local held job, never delivered to its unreachable loopback URI.
            run("lpadmin", "-p", "PBASSmoke", "-v", "socket://127.0.0.1:9", "-m", "raw", "-E")
            document = path / "held.txt"
            document.write_text("Synthetic held job\n")
            result = run("lp", "-d", "PBASSmoke", "-H", "hold", str(document))
            job = re.search(r"PBASSmoke-\d+", result).group()
            assert job in run("lpstat", "-o")
            run("cancel", job)
            assert job not in run("lpstat", "-o")
            options.write_text("{}")
            run("python3", "/cups-admin.py", str(options))
            assert admin_status(password) == "401"
            print("PASS: authenticated admin, rotation, invalid login, held job cancellation, account disabled")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
