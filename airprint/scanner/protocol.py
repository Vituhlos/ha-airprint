"""Experimental CHMP scan sequence; no hardware entrypoint.

Protocol observations adapted from BEH WAI LUN's MIT-licensed G3010
reference (see docs/SCANNING.md). MG3000 compatibility is unverified.
The caller supplies a transport with bounded exchange operations.
"""
from dataclasses import dataclass
import struct
import sys
import time
import xml.etree.ElementTree as ET

ACK = bytes.fromhex("0606")
BUSY = bytes.fromhex("1414")
CAPABILITY = bytes.fromhex("f3200000000000000000000000000010")
START_SESSION = bytes.fromhex("db200001000000000000000000000000")
ABORT_SESSION = bytes.fromhex("ef200000000000000000000000000000")
START_SCAN = bytes.fromhex("d9200001000000000000000000000000")
STATUS = bytes.fromhex("da200000000000000000000000000008")
DIMENSIONS = bytes.fromhex("dc200000000000000000000000000008")
READ_IMAGE = bytes.fromhex("d4200000000000000000000000200000")
COMMON = "http://www.canon.com/ns/cmd/2008/07/common/"
VENDOR = "http://www.canon.com/ns/cmd/2008/07/canon/"
MAX_IMAGE = 32 * 1024 * 1024
EMPTY_IMAGE_ACK = ACK + bytes(14)
MAX_EMPTY_RETRIES = 8


class ScanError(RuntimeError):
    pass


class ScanCancelled(ScanError):
    pass


def xml_command(operation, job_id):
    if operation not in {"ModeShift", "StartJob", "EndJob"}:
        raise ValueError("Unsupported XML operation")
    if len(job_id) != 8 or not job_id.isascii() or not job_id.isdecimal():
        if not (operation == "ModeShift" and job_id == " "):
            raise ValueError("Invalid job ID")
    root = ET.Element("cmd", {"xmlns:ivec": COMMON, "xmlns:vcn": VENDOR})
    contents = ET.SubElement(root, "ivec:contents")
    ET.SubElement(contents, "ivec:operation").text = "VendorCmd" if operation == "ModeShift" else operation
    params = ET.SubElement(contents, "ivec:param_set", {"servicetype": "scan"})
    ET.SubElement(params, "ivec:jobID").text = job_id
    if operation == "ModeShift":
        ET.SubElement(params, "vcn:ijoperation").text = "ModeShift"
        ET.SubElement(params, "vcn:ijmode").text = "1"
    if operation == "StartJob":
        ET.SubElement(params, "ivec:bidi").text = "1"
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


@dataclass(frozen=True)
class ScanSettings:
    dpi: int = 150
    grayscale: bool = False

    def __post_init__(self):
        if type(self.dpi) is not int or self.dpi not in (150, 300, 600):
            raise ValueError("Experimental A4 profile supports 150, 300 or 600 DPI")
        if type(self.grayscale) is not bool:
            raise ValueError("Invalid color mode")


def scan_dimensions(settings):
    """Expected full-platen raster, including the observed 32-pixel alignment."""
    return ((int(210 / 25.4 * settings.dpi) + 31) & ~31,
            int(297 / 25.4 * settings.dpi))


def scan_parameters(settings):
    width, height = scan_dimensions(settings)
    data = bytearray(0x38)
    data[:3] = bytes([1, 1, 1])
    struct.pack_into(">HH", data, 8, settings.dpi | 0x8000, settings.dpi | 0x8000)
    struct.pack_into(">II", data, 0x14, width, height)
    data[0x1C:0x1E] = bytes([4, 8] if settings.grayscale else [8, 24])
    for offset, value in ((0x1F,1),(0x20,255),(0x21,0x82),(0x23,2),(0x24,1),(0x30,1)):
        data[offset] = value
    data[-1] = -sum(data[:-1]) & 255
    return struct.pack(">HH10xH", 0xD820, 0, len(data)) + data


def require_ack(response, step):
    if response[:2] != ACK:
        raise ScanError(f"{step}: rejected or malformed response")


def image_block(response):
    require_ack(response, "ReadImage")
    if len(response) < 16:
        raise ScanError("Short image block")
    size = int.from_bytes(response[12:16], "big")
    if size != len(response) - 16 or size > 2 * 1024 * 1024:
        raise ScanError("Invalid image block length")
    end = bool(response[8] & 0x20)
    if not size and not end:
        raise ScanError("Empty non-final image block")
    return end, response[16:]


def xml_ok(response):
    # The reference observes OK replies but does not document an exact schema.
    # Require a well-formed XML element containing an exact OK text, not a substring.
    if len(response) > 4096 or b"<!" in response:
        return False
    try:
        root = ET.fromstring(response)
    except ET.ParseError:
        return False
    return any((node.text or "").strip() == "OK" for node in root.iter())


def scan(exchange, settings, *, job_id, cancelled=lambda: False,
         clock=time.monotonic, sleep=time.sleep, deadline_seconds=180, on_failure=lambda: None):
    """Run a bounded experimental A4 job against an injected transport.

    No file writes, no automatic retries, no hardware transport exposed here.
    Caller must serialize jobs and impose a hard process deadline as well.
    """
    if not 0 < deadline_seconds <= 180:
        raise ValueError("Invalid scan deadline")
    if not isinstance(settings, ScanSettings):
        raise ValueError("Invalid settings")
    start = xml_command("StartJob", job_id)
    end = xml_command("EndJob", job_id)
    expires = clock() + deadline_seconds
    job_open = False
    session_open = False
    failed = True

    def send(command):
        if cancelled():
            raise ScanCancelled("Scan cancelled")
        if clock() >= expires:
            raise ScanError("Scan deadline exceeded")
        response = exchange(command)
        if clock() >= expires:
            raise ScanError("Scan deadline exceeded")
        return response

    def xml_send(command):
        if not xml_ok(send(command)):
            raise ScanError("XML command rejected")

    try:
        for _ in range(2):
            if send(bytes([0])) != bytes([0]):
                raise ScanError("Handshake rejected")
        xml_send(xml_command("ModeShift", " "))
        require_ack(send(CAPABILITY), "Capability pre")
        # Mark confirmed ownership only, never abort an unrelated busy job.
        xml_send(start)
        job_open = True
        xml_send(xml_command("ModeShift", job_id))
        require_ack(send(START_SESSION), "StartSession")
        session_open = True
        require_ack(send(CAPABILITY), "Capability session")
        require_ack(send(scan_parameters(settings)), "ScanParam3")
        require_ack(send(START_SCAN), "ScanStart3")
        for _ in range(360):
            status = send(STATUS)
            require_ack(status, "Status3")
            if len(status) < 9:
                raise ScanError("Short scan status")
            if status[8] == 3:
                break
            if status[8] not in (0, 1, 2):
                raise ScanError("Unexpected scan status")
            sleep(0.5)
        else:
            raise ScanError("Scan polling limit exceeded")
        require_ack(send(DIMENSIONS), "GetDimensions")
        image = bytearray()
        for _ in range(200):
            response = send(READ_IMAGE)
            # Observed on physical MG3050: a completely empty ACK is
            # temporary while the device produces another image block.
            for _ in range(MAX_EMPTY_RETRIES):
                if response != EMPTY_IMAGE_ACK:
                    break
                sleep(0.25)
                response = send(READ_IMAGE)
            last, block = image_block(response)
            if len(image) + len(block) > MAX_IMAGE:
                raise ScanError("Image exceeds configured limit")
            image.extend(block)
            if last:
                break
        else:
            raise ScanError("Image block limit exceeded")
        if not image.startswith(bytes.fromhex("ffd8")) or not image.endswith(bytes.fromhex("ffd9")):
            raise ScanError("Image is not framed as JPEG")
        failed = False
        return bytes(image)
    except Exception:
        # Capture the failing phase before finally overwrites the trace with cleanup.
        try:
            on_failure()
        except Exception:
            pass
        raise
    finally:
        # Cleanup bypasses cancellation and is attempted independently for
        # each confirmed resource. Failed cleanup is never treated as success.
        cleanup_failed = False
        if session_open:
            try:
                require_ack(exchange(ABORT_SESSION), "AbortSession")
            except Exception:
                cleanup_failed = True
        if job_open:
            try:
                if not xml_ok(exchange(end)):
                    raise ScanError("EndJob rejected")
            except Exception:
                cleanup_failed = True
        if job_open:
            try:
                if exchange(bytes([0])) != bytes([0]):
                    raise ScanError("Cleanup handshake rejected")
            except Exception:
                cleanup_failed = True
        if cleanup_failed:
            if not failed:
                raise ScanError("Scan acquired but session cleanup failed")
            active = sys.exception()
            if active is not None:
                active.add_note("CHMP cleanup failed; device state is uncertain")
