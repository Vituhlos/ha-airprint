"""Experimental persistent HTTP transport, tested on MG3050.

Explicit invocation only. A caller must enforce a process deadline, stable
device ownership and verified recovery. No automatic reconnect or scan.
"""
import http.client
import xml.etree.ElementTree as ET

from .chmp import PATH, ChmpError, local_address
from . import protocol as p


def check_xml_ack(command, response):
    if len(response) > 4096 or b"<!" in response or bytes([0]) in response:
        raise ChmpError("Invalid XML acknowledgement")
    try:
        sent = ET.fromstring(command)
        received = ET.fromstring(response)
    except ET.ParseError as exc:
        raise ChmpError("Malformed XML acknowledgement") from exc
    op = sent.findtext(f".//{{{p.COMMON}}}operation")
    content = received.find(f"./{{{p.COMMON}}}contents")
    if received.tag != "cmd" or content is None:
        raise ChmpError("Unexpected XML response")
    params = content.find(f"./{{{p.COMMON}}}param_set")
    if (op not in ("VendorCmd", "StartJob", "EndJob") or params is None
            or params.get("servicetype") != "scan"
            or content.findtext(f"./{{{p.COMMON}}}operation") != op + "Response"
            or params.findtext(f"./{{{p.COMMON}}}response") != "OK"):
        raise ChmpError("CHMP XML command not acknowledged")
    if op == "VendorCmd" and (params.findtext(f"./{{{p.VENDOR}}}ijoperation") != "ModeShiftResponse"
            or params.findtext(f"./{{{p.VENDOR}}}ijresponse") != "OK"):
        raise ChmpError("ModeShift not acknowledged")
    returned_id = params.findtext(f"./{{{p.COMMON}}}jobID")
    requested_id = sent.findtext(f".//{{{p.COMMON}}}jobID")
    if returned_id is not None and returned_id.strip() != requested_id.strip():
        raise ChmpError("Unexpected response job ID")


class ChmpTransport:
    def __init__(self, host):
        self.connection = http.client.HTTPConnection(local_address(host),80,timeout=4)
        self.socket = None
        self.headers = {"X-CHMP-Version":"1.4.0","X-CHMP-Timeout":"10",
                        "Content-Type":"application/octet-stream","Connection":"Keep-Alive"}

    def __enter__(self):
        try:
            self.connection.connect()
            self.socket = self.connection.sock
            return self
        except BaseException:
            self.connection.close()
            raise

    def __exit__(self, *exc):
        self.connection.close()
        self.socket = None

    def _same_connection(self):
        if self.socket is None or self.connection.sock is not self.socket:
            raise ChmpError("CHMP connection lost; no automatic reconnect")

    def _response(self, limit):
        response = self.connection.getresponse()
        if response.status != 200:
            raise ChmpError("Unexpected CHMP HTTP response")
        data = response.read(limit+1)
        if len(data) > limit:
            raise ChmpError("CHMP response exceeds limit")
        self._same_connection()
        return data

    def exchange(self, command):
        self._same_connection()
        if not isinstance(command, bytes) or not 1 <= len(command) <= 4096:
            raise ValueError("Invalid CHMP command length")
        self.connection.request("POST",PATH,body=command,headers=self.headers)
        if self._response(4096):
            raise ChmpError("Unexpected CHMP POST body")
        self.connection.request("GET",PATH,headers=self.headers)
        data = self._response(2*1024*1024+16 if command == p.READ_IMAGE else 4096)
        if command.startswith(b"<?xml"):
            check_xml_ack(command,data)
        return data
