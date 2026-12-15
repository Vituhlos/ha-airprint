"""Strict stateful CHMP simulator, not a claim about actual MG3000 firmware."""
import struct
import xml.etree.ElementTree as ET

from airprint.scanner import protocol as p

from tests.virtual_lab.fixture import JPEG as IMAGE
OK = b"<response><status>OK</status></response>"
REJECT = b"<response><status>BUSY</status></response>"


class VirtualScanner:
    def __init__(self, fault=None):
        self.fault = fault
        self.commands = []
        self.job = False
        self.session = False
        self.started = False
        self.params = False
        self.polls = 0
        self.blocks = 0
        self.reads = 0
        self.handshakes = 0
        self.mode = False
        self.pre_capability = False
        self.session_capability = False
        self.dimensions = False

    def exchange(self, cmd):
        if cmd == bytes([0]):
            self.commands.append("handshake")
            if self.fault == "offline":
                raise TimeoutError("Virtual scanner offline")
            self.handshakes += 1
            return cmd
        if cmd.startswith(b"<?xml"):
            root = ET.fromstring(cmd)
            operation = root.findtext(f".//{{{p.COMMON}}}operation")
            job_id = root.findtext(f".//{{{p.COMMON}}}jobID")
            if operation == "VendorCmd":
                self.commands.append("mode")
                assert self.handshakes >= 2
                assert (job_id == " " and not self.job) or (self.job and job_id != " ")
                self.mode = True
            elif operation == "StartJob":
                self.commands.append("job")
                assert self.pre_capability and not self.job
                if self.fault == "busy":
                    return REJECT
                self.job = True
                self.mode = False
            elif operation == "EndJob":
                self.commands.append("end")
                assert self.job
                if self.fault == "cleanup":
                    return REJECT
                self.job = False
                self.session = False
            else:
                raise AssertionError("Unexpected XML command")
            return OK

        code = int.from_bytes(cmd[:2], "big")
        self.commands.append(code)
        if cmd == p.CAPABILITY:
            assert self.mode
            if self.session:
                self.session_capability = True
            else:
                assert not self.job
                self.pre_capability = True
            return p.ACK + bytes(22)
        if cmd == p.START_SESSION:
            assert self.job and self.mode
            self.session = True
            return p.ACK
        if cmd == p.ABORT_SESSION:
            assert self.session
            self.session = False
            self.started = False
            return p.ACK
        assert self.session
        if code == 0xD820:
            assert self.session_capability and len(cmd) == 72
            assert sum(cmd[16:]) % 256 == 0
            self.params = True
            return p.ACK
        if cmd == p.START_SCAN:
            assert self.params
            self.started = True
            return p.ACK
        assert self.started
        if cmd == p.STATUS:
            self.polls += 1
            state = 2 if self.polls < 2 or self.fault == "never_ready" else 3
            if self.fault == "preparing" and self.polls == 1:
                state = 1
            if self.fault == "bad_status":
                state = 99
            return p.ACK + bytes(6) + bytes([state])
        if cmd == p.DIMENSIONS:
            assert self.polls >= 2
            self.dimensions = True
            return p.ACK + bytes(14)
        if cmd == p.READ_IMAGE:
            assert self.dimensions
            self.reads += 1
            if self.fault == "empty_forever" or (self.fault == "mg3050_empty" and self.reads % 2):
                return p.EMPTY_IMAGE_ACK
            self.blocks += 1
            last = self.blocks == 2
            chunk = IMAGE[:8] if not last else IMAGE[8:]
            if self.fault == "bad_jpeg" and last:
                chunk = b"bad"
            size = len(chunk) + (1 if self.fault == "truncated" else 0)
            return p.ACK + bytes(6) + bytes([32 if last else 0]) + bytes(3) + struct.pack(">I", size) + chunk
        raise AssertionError(f"Unexpected command {code:04x}")
