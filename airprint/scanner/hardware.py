"""Explicit MG3050 capture entrypoint; never started automatically.

The parent must hold a durable per-device lease via ProcessCapture.
Only the physically verified 150 DPI RGB profile is advertised by eSCL.
Higher resolutions and grayscale require explicit laboratory settings.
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
EXPECTED_SIZE = protocol.scan_dimensions(ScanSettings(150))
# Experimental physical tests only; production eSCL remains at 150 DPI RGB.
DEADLINES = {150: (35,45), 300: (85,100), 600: (145,165)}


def capture_image(host, *, settings=ScanSettings(), trace=lambda stage: None):
    from PIL import Image
    if not isinstance(settings, ScanSettings):
        raise ValueError("Invalid hardware settings")
    phase = "connect"
    trace(phase)
    with ChmpTransport(local_address(host)) as transport:
        def exchange(command):
            nonlocal phase
            phase = {
                protocol.CAPABILITY:"capability", protocol.START_SESSION:"session",
                protocol.START_SCAN:"start", protocol.STATUS:"status",
                protocol.DIMENSIONS:"dimensions", protocol.READ_IMAGE:"image",
                protocol.ABORT_SESSION:"abort", b"\x00":"handshake",
            }.get(command,"parameters" if command[:2]==bytes.fromhex("d820") else "xml")
            trace(phase)
            return transport.exchange(command)
        data = scan(exchange,settings,job_id="00000001",
                    deadline_seconds=DEADLINES[settings.dpi][0],
                    on_failure=lambda: trace("failed_"+phase))
    trace("decode")
    with Image.open(BytesIO(data),formats=["JPEG"]) as image:
        if image.size != protocol.scan_dimensions(settings) or image.mode != ("L" if settings.grayscale else "RGB"):
            raise ValueError("Unexpected physical scan dimensions or color mode")
        image.load()
    return data


def make_capture(host, journal_directory, device_id, *, diagnostic=None, settings=ScanSettings()):
    if not isinstance(settings,ScanSettings):
        raise ValueError("Invalid hardware settings")
    journal = RecoveryJournal(journal_directory,device_id)
    command = [sys.executable,"-m","airprint.scanner.hardware",
               "--host",local_address(host),"--confirmed-test-capture",
               "--dpi",str(settings.dpi)]
    if settings.grayscale:
        command.append("--grayscale")
    return ProcessCapture(command,timeout=DEADLINES[settings.dpi][1],
                          grace=2,journal=journal,diagnostic=diagnostic)


def main():
    parser = argparse.ArgumentParser(description="Explicit, journal-controlled MG3050 capture")
    parser.add_argument("--host",required=True)
    parser.add_argument("--confirmed-test-capture",action="store_true",required=True)
    parser.add_argument("--dpi",type=int,choices=(150,300,600),default=150)
    parser.add_argument("--grayscale",action="store_true")
    args = parser.parse_args()
    # Trusted internal entrypoint, not a network API. Caller owns the lease.
    try:
        def trace(stage):
            print("PBAS_STAGE "+stage,file=sys.stderr,flush=True)
        data = capture_image(args.host,settings=ScanSettings(args.dpi,args.grayscale),trace=trace)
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
