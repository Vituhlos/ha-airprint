"""Experimental, in-memory eSCL service core.

No network listener, no physical backend, no Bonjour publication. The
initial profile intentionally advertises only the virtual test image.
"""
from dataclasses import dataclass
import re
import threading
import time
import uuid
import xml.etree.ElementTree as ET

SCAN = "http://schemas.hp.com/imaging/escl/2011/05/03"
PWG = "http://www.pwg.org/schemas/2010/12/sm"
ET.register_namespace("scan", SCAN)
ET.register_namespace("pwg", PWG)
ROOT = "/eSCL"
MAX_XML = 16384
JOB_TTL = 60


def tag(namespace, name):
    return f"{{{namespace}}}{name}"


def add(node, namespace, name, value=None):
    child = ET.SubElement(node, tag(namespace, name))
    if value is not None:
        child.text = str(value)
    return child


def xml(node):
    return ET.tostring(node, encoding="utf-8", xml_declaration=True)


@dataclass(frozen=True)
class Profile:
    width: int = 128
    height: int = 128
    dpi: int = 300
    model: str = "PBAS Virtual Scanner"


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes = b""
    content_type: str = "text/plain"
    location: str | None = None


def capabilities(profile):
    root = ET.Element(tag(SCAN, "ScannerCapabilities"))
    add(root, PWG, "Version", "2.0")
    add(root, PWG, "MakeAndModel", profile.model)
    platen = add(root, SCAN, "Platen")
    caps = add(platen, SCAN, "PlatenInputCaps")
    for name, value in (("MinWidth",profile.width),("MaxWidth",profile.width),
                        ("MinHeight",profile.height),("MaxHeight",profile.height)):
        add(caps, SCAN, name, value)
    setting = add(add(caps, SCAN, "SettingProfiles"), SCAN, "SettingProfile")
    add(add(setting, SCAN, "ColorModes"), SCAN, "ColorMode", "RGB24")
    add(add(setting, SCAN, "DocumentFormats"), PWG, "DocumentFormat", "image/jpeg")
    resolution = add(add(add(setting, SCAN, "SupportedResolutions"), SCAN, "DiscreteResolutions"),
                     SCAN, "DiscreteResolution")
    add(resolution, SCAN, "XResolution", profile.dpi)
    add(resolution, SCAN, "YResolution", profile.dpi)
    return xml(root)


def validate_settings(payload, profile):
    """Reject unsupported settings rather than pretending to honor them."""
    if not payload or len(payload) > MAX_XML:
        raise ValueError("Invalid XML length")
    # UTF-8 only; reject DTDs/entities, including UTF-16 encoded bypasses.
    text = payload.decode("utf-8")
    if "<!" in text or "\x00" in text:
        raise ValueError("Unsupported XML")
    root = ET.fromstring(text)
    if root.tag != tag(SCAN, "ScanSettings"):
        raise ValueError("Invalid root")
    permitted = {
        tag(PWG,"Version"):"2.0", tag(PWG,"InputSource"):"Platen",
        tag(SCAN,"ColorMode"):"RGB24", tag(PWG,"DocumentFormat"):"image/jpeg",
        tag(SCAN,"DocumentFormatExt"):"image/jpeg",
        tag(SCAN,"XResolution"):str(profile.dpi), tag(SCAN,"YResolution"):str(profile.dpi),
    }
    regions_tag = tag(PWG,"ScanRegions")
    seen = set()
    for child in root:
        if child.tag in seen:
            raise ValueError("Duplicate setting")
        seen.add(child.tag)
        if child.tag == regions_tag:
            if len(child) != 1 or child[0].tag != tag(PWG,"ScanRegion"):
                raise ValueError("Only one full region is supported")
            expected = {tag(PWG,k):str(v) for k,v in (
                ("XOffset",0),("YOffset",0),("Width",profile.width),("Height",profile.height),
                ("ContentRegionUnits","escl:ThreeHundredthsOfInches"))}
            region_seen = set()
            for item in child[0]:
                if item.tag in region_seen or item.tag not in expected or len(item) or (item.text or "").strip() != expected[item.tag]:
                    raise ValueError("Unsupported region")
                region_seen.add(item.tag)
        elif child.tag not in permitted or len(child) or (child.text or "").strip() != permitted[child.tag]:
            raise ValueError("Unsupported scan setting")


class EsclService:
    """Single synthetic page, one outstanding job, expiring memory-only state."""

    def __init__(self, capture, *, profile=Profile(), clock=time.monotonic):
        # Only a fast synthetic callback is supported. A real device requires
        # a separately bounded worker and asynchronous cancellation.
        if not callable(capture):
            raise ValueError("Expected a synthetic capture callback")
        self.capture = capture
        self.profile = profile
        self.clock = clock
        self.lock = threading.Lock()
        self.job = None

    def dispatch(self, method, path, body=b""):
        with self.lock:
            if self.job and self.clock() >= self.job["expires"]:
                self.job = None
            if method == "GET" and path == ROOT + "/ScannerCapabilities":
                return Reply(200, capabilities(self.profile), "text/xml; charset=utf-8")
            if method == "GET" and path == ROOT + "/ScannerStatus":
                root = ET.Element(tag(SCAN,"ScannerStatus"))
                add(root,PWG,"Version","2.0")
                add(root,PWG,"State","Processing" if self.job and not self.job["delivered"] else "Idle")
                # Deliberately omit job identifiers from the status document.
                return Reply(200,xml(root),"text/xml; charset=utf-8")
            if method == "POST" and path == ROOT + "/ScanJobs":
                try:
                    validate_settings(body,self.profile)
                except (ValueError, ET.ParseError):
                    return Reply(400)
                if self.job and not self.job["delivered"]:
                    return Reply(503)
                ident = uuid.uuid4().hex
                self.job = {"id":ident,"delivered":False,"expires":self.clock()+JOB_TTL}
                return Reply(201,location=ROOT+"/ScanJobs/"+ident)
            match = re.fullmatch(ROOT+r"/ScanJobs/([0-9a-f]{32})(/NextDocument)?",path)
            if not match or not self.job or match[1] != self.job["id"]:
                return Reply(404)
            if method == "DELETE" and not match[2]:
                self.job = None
                return Reply(200)
            if method == "GET" and match[2]:
                if self.job["delivered"]:
                    return Reply(404)
                try:
                    image = self.capture()
                    if (not isinstance(image, bytes) or len(image) > 1024*1024
                            or not image.startswith(bytes.fromhex("ffd8"))
                            or not image.endswith(bytes.fromhex("ffd9"))):
                        raise ValueError("Invalid synthetic JPEG")
                except Exception:
                    self.job = None
                    return Reply(500)
                self.job["delivered"] = True
                return Reply(200,image,"image/jpeg")
            return Reply(405)
