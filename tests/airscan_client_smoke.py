"""Independent SANE client against loopback eSCL. Run in isolated Linux container."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
from tests.virtual_lab.escl_http import make_server


def scan_client(env):
    result=subprocess.run(["scanimage","-L"],env=env,capture_output=True,text=True,timeout=20,check=True)
    print(result.stdout.strip(),flush=True)
    match=re.search(r"device `([^']+)'",result.stdout)
    assert match and "PBAS Virtual Scanner" in result.stdout, "Virtual scanner not detected"
    result=subprocess.run(["scanimage","-d",match[1],"--format=pnm","--resolution","300","--mode","Color"],
                          env=env,capture_output=True,timeout=20)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    assert result.stdout.startswith(b"P6"), "Not a decoded RGB image"
    header=re.match(rb"P6\s+(?:#[^\n]*\n\s*)*(\d+)\s+(\d+)\s+255\s",result.stdout)
    assert header and header.groups()==(b"128",b"128"), "Unexpected dimensions"
    assert len(result.stdout)-header.end()==128*128*3, "Incomplete image"
    print("PASS: sane-airscan acquired and decoded a 128x128 RGB image",flush=True)


def main():
    with tempfile.TemporaryDirectory() as directory, make_server() as server:
        conf = Path(directory)
        (conf/"dll.conf").write_text("airscan\n")
        (conf/"airscan.conf").write_text(
            f'[devices]\n"PBAS Virtual Scanner" = http://127.0.0.1:{server.server_port}/eSCL\n'
            '[options]\ndiscovery = disable\nws-discovery = off\n')
        env = dict(os.environ,SANE_CONFIG_DIR=directory)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            scan_client(env)
        finally:
            server.shutdown()
            thread.join(timeout=3)


if __name__=="__main__":
    main()
