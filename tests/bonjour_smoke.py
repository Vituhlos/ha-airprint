"""Publish and resolve the synthetic scanner in a disposable, isolated network.

Requires a private test network (no host networking or published ports),
a running private D-Bus/Avahi instance and the Avahi client utilities.
"""
import os
import subprocess
import threading
import time
import tempfile
from pathlib import Path
from tests.airscan_client_smoke import scan_client
from tests.virtual_lab.escl_http import make_server
from tests.test_scan_discovery import ID
from airprint.scanner.discovery import advertisement
from airprint.scanner.escl import Profile


def main():
    if os.environ.get("PBAS_ISOLATED_LAB") != "1":
        raise RuntimeError("Run only inside an isolated disposable test network")
    # Use the network's private address, not the host or a public listener.
    address = os.environ["PBAS_LAB_ADDRESS"]
    with make_server(bind=address) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        publisher = subprocess.Popen(
            advertisement("PBAS Virtual Scanner",server.server_port,ID,Profile()),
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
        try:
            for _ in range(3):
                if publisher.poll() is not None:
                    raise RuntimeError(publisher.stderr.read())
                result = subprocess.run(["avahi-browse","-rtp","_uscan._tcp"],
                                        capture_output=True,text=True,timeout=8)
                lines = [line for line in result.stdout.splitlines()
                         if line.startswith("=") and "PBAS" in line]
                if any(f";{address};{server.server_port};" in line
                       and "rs=eSCL" in line and "image/jpeg" in line and ID in line
                       for line in lines):
                    print("PASS: DNS-SD resolved synthetic AirScan service, port, resource path and UUID",flush=True)
                    with tempfile.TemporaryDirectory() as directory:
                        conf=Path(directory)
                        (conf/"dll.conf").write_text("airscan\n")
                        (conf/"airscan.conf").write_text("[devices]\n[options]\ndiscovery = enable\nws-discovery = off\n")
                        scan_client(dict(os.environ,SANE_CONFIG_DIR=directory))
                    return
                time.sleep(0.3)
            raise RuntimeError("AirScan service was not resolved: "+result.stdout[-1500:])
        finally:
            publisher.terminate()
            try:
                publisher.wait(timeout=3)
            except subprocess.TimeoutExpired:
                publisher.kill()
                publisher.wait(timeout=3)
            publisher.stderr.close()
            server.shutdown()
            thread.join(timeout=3)


if __name__=="__main__":
    main()
