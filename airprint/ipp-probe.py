#!/usr/bin/env python3
"""Read-only IPP reachability probe, adapted from bbc8282/ha-airprint 301f76a (MIT)."""
import http.client
import struct
import sys
from urllib.parse import urlsplit


def endpoint(uri):
    if any(ord(c) < 33 or ord(c) == 127 for c in uri):
        raise ValueError("Invalid whitespace in printer URI")
    value = urlsplit(uri)
    if value.scheme not in ("ipp", "ipps", "http", "https") or not value.hostname:
        raise ValueError("Expected an IPP or HTTP printer URI")
    if value.username or value.password or value.fragment:
        raise ValueError("Credentials/fragments in printer URIs are not supported")
    secure = value.scheme in ("ipps", "https")
    defaults = {"ipp": 631, "ipps": 631, "http": 80, "https": 443}
    port = value.port if value.port is not None else defaults[value.scheme]
    if port in (515, 9100) or not 1 <= port <= 65535:
        raise ValueError("Not an IPP port")
    path = value.path or "/"
    if value.query:
        path += "?" + value.query
    return value.hostname, port, secure, path


def attribute(tag, name, value):
    name, value = name.encode("utf-8"), value.encode("utf-8")
    return bytes([tag]) + struct.pack(">H", len(name)) + name + struct.pack(">H", len(value)) + value


def request_body(uri):
    # IPP 1.1, Get-Printer-Attributes, request-id 1.
    return (struct.pack(">BBHI", 1, 1, 0x000B, 1) + b"\x01"
            + attribute(0x47, "attributes-charset", "utf-8")
            + attribute(0x48, "attributes-natural-language", "en")
            + attribute(0x45, "printer-uri", uri)
            + attribute(0x44, "requested-attributes", "printer-state") + b"\x03")


def valid_attributes(data):
    """Check group/attribute boundaries and a real printer-state enum."""
    offset = 0
    group = None
    state = False
    while offset < len(data):
        tag = data[offset]
        offset += 1
        if tag == 3:
            return state and offset == len(data)
        if tag < 16:
            if tag not in (1, 2, 4, 5, 6, 7, 9):
                return False
            group = tag
            continue
        if group is None or offset + 2 > len(data):
            return False
        length = int.from_bytes(data[offset:offset+2], "big")
        offset += 2
        if offset + length + 2 > len(data):
            return False
        name = data[offset:offset+length]
        offset += length
        length = int.from_bytes(data[offset:offset+2], "big")
        offset += 2
        if offset + length > len(data):
            return False
        value = data[offset:offset+length]
        offset += length
        if group == 4 and tag == 0x23 and name == b"printer-state":
            state = length == 4 and int.from_bytes(value, "big") in (3, 4, 5)
    return False


def check(uri):
    host, port, secure, path = endpoint(uri)
    connection_type = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    connection = connection_type(host, port, timeout=3)
    try:
        connection.request("POST", path, body=request_body(uri),
                           headers={"Content-Type": "application/ipp"})
        response = connection.getresponse()
        body = response.read(65537)
        if response.status != 200 or response.getheader("Content-Type", "").split(";", 1)[0].strip().lower() != "application/ipp":
            return False
        if not 9 <= len(body) <= 65536:
            return False
        major, minor, status, request_id = struct.unpack(">BBHI", body[:8])
        # Success status range; a plain HTTP page or rejected queue is not online.
        return major in (1, 2) and request_id == 1 and status < 0x0100 and valid_attributes(body[8:])
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        command, uri = sys.argv[1:]
        if command == "resolve":
            host, port, _, _ = endpoint(uri)
            print(f"{host}\t{port}")
        elif command == "check":
            sys.exit(0 if check(uri) else 1)
        else:
            raise ValueError("Unknown command")
    except (ValueError, OSError, http.client.HTTPException) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
