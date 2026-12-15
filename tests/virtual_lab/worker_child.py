"""Trusted synthetic subprocess fixture, never connects to hardware."""
import os
import signal
import sys
import time
from tests.virtual_lab.fixture import JPEG

mode = sys.argv[1]
if mode == "success":
    assert not os.environ.get("SUPERVISOR_TOKEN")
    sys.stdout.buffer.write(JPEG)
elif mode == "diagnostic_cleanup":
    for _ in range(500):
        print("PBAS_STAGE status",file=sys.stderr)
    print("PBAS_STAGE failed_image",file=sys.stderr)
    print("PBAS_STAGE abort",file=sys.stderr)
    print("PBAS_STAGE handshake",file=sys.stderr)
    raise SystemExit(4)
elif mode == "diagnostic":
    print("PBAS_STAGE image",file=sys.stderr)
    print("untrusted private string",file=sys.stderr)
    raise SystemExit(4)
elif mode == "failure":
    raise SystemExit(4)
elif mode == "malformed":
    sys.stdout.buffer.write(b"not jpeg")
elif mode == "oversize":
    sys.stdout.buffer.write(b"x" * 100000)
elif mode == "hang":
    signal.signal(signal.SIGTERM,signal.SIG_IGN)
    while True:
        time.sleep(1)
else:
    raise SystemExit(2)
