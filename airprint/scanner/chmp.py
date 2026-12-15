"""Minimal CHMP handshake, adapted from BEH WAI LUN's MIT-licensed reference.

This is not a scanner driver yet. No StartJob, ScanStart or ReadImage.
"""
import argparse
import http.client
import ipaddress

PATH = "/canon/ij/command2/port3"
MAX_RESPONSE = 4096


class ChmpError(RuntimeError):
    """Invalid or unsupported CHMP response."""


def local_address(host):
    address = ipaddress.IPv4Address(host)
    networks = tuple(ipaddress.IPv4Network(net) for net in
                     ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
    if not any(address in net for net in networks):
        raise ValueError("Expected an RFC1918 IPv4 printer address")
    return str(address)


def read_response(connection):
    response = connection.getresponse()
    if response.status != 200:
        raise ChmpError(f"Unexpected CHMP HTTP status: {response.status}")
    body = response.read(MAX_RESPONSE + 1)
    if len(body) > MAX_RESPONSE:
        raise ChmpError("Oversized handshake response")
    return body


def handshake(host):
    address = local_address(host)
    headers = {"X-CHMP-Version": "1.4.0", "X-CHMP-Timeout": "5",
               "Content-Type": "application/octet-stream", "Connection": "Keep-Alive"}
    connection = http.client.HTTPConnection(address, 80, timeout=3)
    try:
        connection.request("POST", PATH, body=bytes([0]), headers=headers)
        if read_response(connection):
            raise ChmpError("Unexpected POST response")
        connection.request("GET", PATH, headers=headers)
        if read_response(connection) != bytes([0]):
            raise ChmpError("Invalid handshake acknowledgement")
        return True
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Explicit CHMP handshake only; no scanning")
    parser.add_argument("host")
    args = parser.parse_args()
    # Invoke with an external process deadline, e.g. timeout 10s.
    try:
        handshake(args.host)
    except (ValueError, OSError, http.client.HTTPException, ChmpError):
        print("CHMP handshake failed")
        raise SystemExit(1)
    print("CHMP handshake confirmed; scan capability not yet verified")
