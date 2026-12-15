"""Explicit MG3050 capture entrypoint; never started automatically.

The parent must hold a durable per-device lease via ProcessCapture.
Only the physically verified full-platen 150 DPI RGB profile is enabled.
"""
import argparse
from io import BytesIO
import sys

from .chmp import local_address
from . import protocol as protocol
from .protocol import ScanSettings, scan
from .transport import ChmpTransport
from .escl import Profile
from .worker import ProcessCapture
from .recovery import RecoveryJournal

MG3050_PROFILE = Profile(width=2496,height=3506,dpi=150,
                         model="Canon MG3000 series",formats=("image/jpeg",),max_image_bytes=32*1024*1024)
EXPECTED_SIZE = (1248,1753)


def capture_image(host, *, trace=lambda stage: None):
    from PIL import Image
    trace("connect")
    with ChmpTransport(local_address(host)) as transport:
        def exchange(command):
            stage = {
                protocol.CAPABILITY:"capability", protocol.START_SESSION:"session",
                protocol.START_SCAN:"start", protocol.STATUS:"status",
                protocol.DIMENSIONS:"dimensions", protocol.READ_IMAGE:"image",
                protocol.ABORT_SESSION:"abort", b"\x00":"handshake",
            }.get(command,"parameters" if command[:2]==bytes.fromhex("d820") else "xml")
            trace(stage)
            return transport.exchange(command)
        data = scan(exchange,ScanSettings(150),job_id="00000001",
                    deadline_seconds=35)
    trace("decode")
    with Image.open(BytesIO(data),formats=["JPEG"]) as image:
        if image.size != EXPECTED_SIZE or image.mode != "RGB":
            raise ValueError("Unexpected physical scan dimensions or color mode")
        image.load()
    return data


def make_capture(host, journal_directory, device_id, *, diagnostic=None):
    journal = RecoveryJournal(journal_directory,device_id)
    return ProcessCapture([sys.executable,"-m","airprint.scanner.hardware",
                           "--host",local_address(host),"--confirmed-test-capture"],
                          timeout=45,grace=2,journal=journal,diagnostic=diagnostic)


def main():
    parser = argparse.ArgumentParser(description="Explicit, journal-controlled MG3050 capture")
    parser.add_argument("--host",required=True)
    parser.add_argument("--confirmed-test-capture",action="store_true",required=True)
    args = parser.parse_args()
    # Trusted internal entrypoint, not a network API. Caller owns the lease.
    try:
        def trace(stage):
            print("PBAS_STAGE "+stage,file=sys.stderr,flush=True)
        data = capture_image(args.host,trace=trace)
        trace("output")
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        trace("complete")
    except Exception:
        # Never put document bytes, local addresses or raw protocol data in logs.
        print("Physical scanner capture failed",file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
