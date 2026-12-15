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
    formats: tuple = ("image/jpeg",)
    max_image_bytes: int = 1024*1024


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes = b""
    content_type: str = "text/plain"
    location: str | None = None
    retry_after: int | None = None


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
    formats = add(setting, SCAN, "DocumentFormats")
    for content_type in profile.formats:
        add(formats, PWG, "DocumentFormat", content_type)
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
        tag(SCAN,"ColorMode"):"RGB24",
        # macOS sends a document intent even without advertised intent options.
        # Treat TextAndGraphic as the default RGB capture, not a hardware mode.
        tag(SCAN,"Intent"):"TextAndGraphic",
        tag(SCAN,"XResolution"):str(profile.dpi), tag(SCAN,"YResolution"):str(profile.dpi),
    }
    regions_tag = tag(PWG,"ScanRegions")
    seen = set()
    requested_formats = set()
    for child in root:
        if child.tag in seen:
            raise ValueError("Duplicate setting")
        seen.add(child.tag)
        if child.tag in (tag(PWG,"DocumentFormat"),tag(SCAN,"DocumentFormatExt")):
            value = (child.text or "").strip()
            if len(child) or value not in profile.formats:
                raise ValueError("Unsupported document format")
            requested_formats.add(value)
        elif child.tag == regions_tag:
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
    if len(requested_formats) > 1:
        raise ValueError("Conflicting document formats")
    return next(iter(requested_formats), profile.formats[0])


class EsclService:
    """Experimental single-worker service with cooperative cancellation.

    The callback accepts a threading.Event. A ProcessCapture adapter can
    enforce a subprocess deadline and latch uncertain device ownership.
    Real hardware is not wired in.
    """

    def __init__(self, capture, *, profile=Profile(), clock=time.monotonic, report_jobs=False):
        if not callable(capture):
            raise ValueError("Expected a synthetic capture callback")
        self.capture = capture
        self.profile = profile
        self.clock = clock
        self.lock = threading.Lock()
        self.job = None
        self.closed = False
        self.report_jobs = report_jobs

    def _capture(self, job):
        image = None
        try:
            image = self.capture(job["cancel"])
            if (not isinstance(image, bytes) or len(image) > self.profile.max_image_bytes
                    or not image.startswith(bytes.fromhex("ffd8"))
                    or not image.endswith(bytes.fromhex("ffd9"))):
                image = None
            if image is not None and job["format"] != "image/jpeg":
                from .formats import export_pages
                image = export_pages([image],job["format"],dpi=self.profile.dpi)
        except Exception:
            image = None
        with self.lock:
            if job["cancel"].is_set() or self.clock() >= job["expires"]:
                job["state"] = "cancelled"
                job["image"] = None
            else:
                job["state"] = "ready" if image is not None else "failed"
                job["image"] = image
            job["done"].set()

    def _expire(self):
        if self.job and self.clock() >= self.job["expires"]:
            self.job["cancel"].set()
            self.job["image"] = None
            # Keep ownership until the worker has actually exited.
            if self.job["done"].is_set():
                self.job = None
            else:
                self.job["state"] = "cancelling"

    def close(self, timeout=3):
        """Stop accepting new work and request cancellation. Return completion."""
        with self.lock:
            self.closed = True
            job = self.job
            if job:
                job["cancel"].set()
                job["image"] = None
        return not job or job["done"].wait(timeout)

    def dispatch(self, method, path, body=b""):
        with self.lock:
            self._expire()
            if self.closed:
                return Reply(503)
            if method == "GET" and path == ROOT + "/ScannerCapabilities":
                return Reply(200, capabilities(self.profile), "text/xml; charset=utf-8")
            if method == "GET" and path == ROOT + "/ScannerStatus":
                root = ET.Element(tag(SCAN,"ScannerStatus"))
                add(root,PWG,"Version","2.0")
                busy = self.job and self.job["state"] in {"capturing","cancelling","ready"}
                add(root,PWG,"State","Stopped" if getattr(self.capture,"requires_recovery",False) else "Processing" if busy else "Idle")
                if self.report_jobs:
                    jobs = add(root,SCAN,"Jobs")
                    if self.job:
                        job = self.job
                        info = add(jobs,SCAN,"JobInfo")
                        state = job["state"]
                        job_state, reason = {
                            "capturing":("Processing","JobScanning"),
                            "ready":("Processing","JobScanningAndTransferring"),
                            "delivered":("Completed","JobCompletedSuccessfully"),
                            "failed":("Aborted","AbortedBySystem"),
                            "cancelling":("Processing","JobCanceledByUser"),
                            "cancelled":("Canceled","JobCanceledByUser"),
                        }[state]
                        add(info,PWG,"JobUri",ROOT+"/ScanJobs/"+job["id"])
                        add(info,PWG,"JobUuid",job["id"])
                        add(info,SCAN,"Age",max(0,int(self.clock()-job["created"])))
                        add(info,PWG,"ImagesCompleted",int(state in {"ready","delivered"}))
                        add(info,PWG,"ImagesToTransfer",int(state=="ready"))
                        add(info,PWG,"JobState",job_state)
                        add(add(info,PWG,"JobStateReasons"),PWG,"JobStateReason",reason)
                return Reply(200,xml(root),"text/xml; charset=utf-8")
            if method == "POST" and path == ROOT + "/ScanJobs":
                if getattr(self.capture,"requires_recovery",False):
                    return Reply(503)
                try:
                    content_type = validate_settings(body,self.profile)
                except (ValueError, ET.ParseError):
                    return Reply(400)
                if self.job and (not self.job["done"].is_set() or self.job["state"] == "ready"):
                    return Reply(503,retry_after=1)
                ident = uuid.uuid4().hex
                job = {"id":ident,"state":"capturing","created":self.clock(),"expires":self.clock()+JOB_TTL,
                       "cancel":threading.Event(),"done":threading.Event(),"image":None,
                       "format":content_type}
                self.job = job
                try:
                    threading.Thread(target=self._capture,args=(job,),daemon=True,
                                     name="pbas-synthetic-scan").start()
                except RuntimeError:
                    self.job = None
                    return Reply(503,retry_after=1)
                return Reply(201,location=ROOT+"/ScanJobs/"+ident)
            match = re.fullmatch(ROOT+r"/ScanJobs/([0-9a-f]{32})(/NextDocument)?",path)
            if not match or not self.job or match[1] != self.job["id"]:
                return Reply(404)
            job = self.job
            if method == "DELETE" and not match[2]:
                job["cancel"].set()
                job["image"] = None
                if job["done"].is_set():
                    self.job = None
                else:
                    job["state"] = "cancelling"
                return Reply(200)
            if method == "GET" and match[2]:
                if job["state"] == "capturing":
                    return Reply(503,retry_after=1)
                if job["state"] == "failed":
                    self.job = None
                    return Reply(500)
                if job["state"] != "ready":
                    return Reply(404)
                image = job["image"]
                job["image"] = None
                job["state"] = "delivered"
                return Reply(200,image,job["format"])
            return Reply(405)
