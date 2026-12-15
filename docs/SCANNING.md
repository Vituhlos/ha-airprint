Reference: https://github.com/wailun42/canon-g3010-chmp-scanner/tree/9bc5e59e949df4c53a1669a88b887cd6a605782e

# PBAS scanner development
The CHMP reference implementation is MIT licensed; see licenses/canon-g3010-chmp-scanner-MIT.txt.
The transport handshake was previously observed on MG3000. No image acquisition has been verified.
Phase A: implement a bounded, explicit opt-in handshake, with no job creation or scan commands.
Phase B: prove scanner capabilities and session cleanup on the physical test device before acquiring a user-authorized test image.
Phase C: add an isolated scanner worker and eSCL adapter in the existing AirPrint app, with opt-in Bonjour advertisement and no document persistence by default.
No automatic scanner process or network endpoint is enabled in this commit.

## Offline protocol laboratory
The experimental protocol module implements the reference A4 sequence with an
injected exchange function. It is not connected to the hardware handshake
transport and is not launched by the app. The simulator tests ordering,
parameter checksums, polling, image-block limits, cancellation and cleanup.
The synthetic image is a marker-framed test payload, not a decodable JPEG.
The reference G3010 response schema and capabilities are not proof of MG3000
compatibility; the XML acknowledgment parser and cleanup behavior require
hardware verification. An uncertain StartJob/StartSession outcome can leave
ownership unknown; do not retry automatically or abort an unconfirmed job.
Before hardware use, implement persistent bounded transport, exclusive
per-device job ownership and recovery, then validate with a nonprivate sample.

## Experimental eSCL service core
Implemented ScannerCapabilities, ScannerStatus, ScanJobs, NextDocument and
DELETE, using an in-memory single-page job with a 60-second expiration and
opaque random ID. Test HTTP adapter binds only to loopback inside a disposable
container. It executes the virtual CHMP sequence and returns a public
synthetic 128 x 128 RGB JPEG. Its fixed 300 DPI test profile deliberately
does not represent the physical Canon's capabilities or actual A4 image size.
No real scan worker, client authentication, Bonjour advertisement or
production endpoint is enabled. The synchronous virtual capture callback is
not suitable for real hardware; implement a bounded cancellable worker first.

Protocol references:
- https://github.com/OpenPrinting/go-mfp/blob/master/proto/escl/scannercapabilities.go
- https://github.com/alexpevzner/sane-airscan/blob/master/airscan-escl.c

## Asynchronous virtual scan worker
The synthetic capture callback runs in a single worker thread when ScanJobs
is created; status and cancellation requests do not acquire a lock held by
the capture. NextDocument returns 503 with Retry-After while capture is
pending, and releases the in-memory image after successful retrieval.
Cancellation is cooperative and the next job is rejected until the previous
worker has returned. Expiration is checked on incoming requests and on worker
completion, not by a separate timer. Shutdown rejects new work and requests
cancellation. No real device is wired to this worker: a blocked Python
thread cannot be forcibly terminated safely. A process-isolated transport
with hard deadlines and explicit recovery of uncertain CHMP sessions is
still required before enabling hardware. Native eSCL client compatibility
and retry behavior remain unverified.

## Subprocess lifecycle boundary
The experimental ProcessCapture adapter runs a trusted absolute executable
without a shell or inherited Supervisor credentials. Its output is bounded
and collected from a pipe, not persisted as a document. Cancellation or a
monotonic deadline terminates the child's process group, escalating to
SIGKILL if needed, and waits for the child. Errors after process creation
latch an in-memory recovery-required state; eSCL reports Stopped and rejects
new jobs. This intentionally does not assume that killing a local process
closed a remote Canon session. There is no automatic reset or hardware
command configured. Before real deployment, persist uncertain ownership
across restarts and design an explicit, verified recovery procedure. A
subprocess is not a privilege sandbox; run the future hardware backend
with restricted privileges. Actual device capability and session semantics
remain unverified, and the eSCL virtual image limit remains 1 MiB.

## Persistent scanner ownership
A configured RecoveryJournal creates an exclusive per-device pending marker
in a pre-existing, private (0700), locally owned directory before launching
the trusted backend. The marker and directory are fsynced before any device
operation. Successful backend exit and image validation permit marker removal;
the future hardware backend must include verified remote-session cleanup in
its success contract. Errors, abrupt owner exit and failed launches leave
ownership uncertain. Separate workers targeting the same stable identifier
cannot claim the scanner concurrently. eSCL reports Stopped after recreation
when the marker remains. The journal stores no image data, IP address or
credentials. The caller must select durable storage, not a temporary
directory, for production use. Local tests use temporary storage and verify
process exit/recreation, not actual power-loss durability on a specific disk.
No automatic unlock, recovery endpoint or physical recovery command exists
yet. A storage failure may prevent durable writes; recovery must be verified
against the device before any manual clearing. Hardware scanning remains
disabled.

## Bounded image export
The optional virtual eSCL profile now supports JPEG, PNG and single-page PDF.
The default profile remains JPEG-only. The add-on includes Debian's
python3-pil package for decoding and encoding. The separate export_pages
helper accepts explicitly acquired JPEG pages and can produce a multi-page
PDF in memory. It limits input and output to 32 MiB, total decoded pixels
to 40 million, and the number of pages to 20. Source EXIF and other image
metadata are stripped on export. JPEG passthrough in the existing eSCL
profile is unchanged and does not provide that metadata-stripping guarantee.
The format smoke suite validates real image decoding, PDF page count,
metadata removal, invalid input and eSCL format selection. Ghostscript
independent validation runs when available in the add-on image.
Multi-page export does not imply a scanner feeder or automatic consecutive
physical scans. The GUI workflow for collecting pages manually, hardware
capability negotiation, and native client compatibility remain pending.

## DNS-SD and independent AirScan client
The discovery module constructs an Avahi _uscan._tcp advertisement for an
explicit scanner profile and stable UUID. It does not publish on import or
at add-on startup. A disposable internal-network lab starts its own D-Bus
and Avahi, resolves the service using avahi-browse, and verifies the port,
UUID, resource path and MIME type. An independent sane-airscan client uses
automatic discovery with no static scanner entry and retrieves the synthetic
128 x 128 RGB image through the eSCL-to-virtual-CHMP chain. A separate
loopback test also verifies manually addressed access. Both tests passed on
the development server. Test packages, container and internal Docker network
were disposable. CI builds a separate client-test image on AMD64; the
production image does not gain SANE client packages. This proves one
independent Linux client can discover and scan with the virtual profile;
macOS Image Capture, actual hardware and production network policy are not
yet verified. The current announcement is IPv4, HTTP-only, color, platen,
and must not be enabled for an unverified hardware profile.

## Physical MG3050 validation — 2026-12-15
The actual device accepted both handshakes, blank ModeShift, the 24-byte
capability response, StartJob, session setup, 150 DPI color parameters,
physical scan start, status polling and dimensions query. The first
capture failed on an empty, non-final 16-byte ACK during ReadImage.
AbortSession, EndJob and the final handshake were confirmed; the
conservative ownership marker was retained until that explicit review.
A subsequent capture with bounded 250 ms retries for exactly the observed
empty ACK returned a JPEG of 1248 x 1753 pixels, 249679 bytes, in 7.9 s.
The corrected protocol and persistent HTTP transport were then exercised
directly on the same physical device: a second successful image of
249337 bytes in 8.4 s decoded fully as RGB JPEG (1248 x 1753). The
session closed and the ownership marker was released.
No scan content, private address, serial number or document metadata
is stored in the repository. The test did not change production HA.
Only 150 DPI RGB has been validated physically. Other resolutions,
grayscale, region/preview scanning and full capability decoding remain
unverified. Native macOS discovery and the production hardware worker
integration remain pending. A real network loss is not retried as a
new connection; the ownership journal must remain locked until recovery
is explicitly verified.

## Physical eSCL bridge — 2026-12-15
The hardware module creates a trusted subprocess with the existing durable
ownership journal and the validated CHMP transport. Its successful exit
requires a complete 150 DPI RGB JPEG decode and clean protocol shutdown.
The experimental fixed full-platen profile uses 2496 x 3506 units of
1/300 inch, corresponding to the observed 1248 x 1753 raster at 150 DPI
(including the Canon alignment padding). Only JPEG is advertised.
The HTTP adapter waits for NextDocument outside the service lock, permitting
independent status and cancellation requests. Its physical configuration
binds to loopback only; the virtual lab explicitly opts into isolated
network binding. It is not a production authenticated or resource-limited
LAN service.

A disposable Docker container with no published ports sent an HTTP
ScanJobs request to the loopback adapter. The subprocess captured and
decoded the physical device's JPEG, and the HTTP client received status
200, image/jpeg, 249901 bytes, 1248 x 1753 RGB, in 9.2 seconds. A second
NextDocument returned 404, status returned Idle, deletion succeeded,
and the durable ownership marker was released. No image was saved.
Production Home Assistant was not modified. The host address and scan
contents are not committed. Before exposing this service to macOS,
restrict access to the intended client/network and test native client
negotiation, job timing and supported geometry. Additional resolutions
and grayscale still require physical validation.

## Native macOS trials and interoperability
A temporary source-IP-gated LAN listener advertised the fixed MG3050 test
profile. Image Capture discovered it, read capabilities and submitted
TextAndGraphic intent. Accepting that observed intent and adding optional
per-job status fields enabled actual document acquisition: two jobs
returned NextDocument 200, with subsequent 404 end-of-pages and DELETE
200. The operator confirmed a saved document looked correct. A later
overview scan returned 500 and retained the ownership marker. The cause
is not established. The lab was stopped while ownership was uncertain.

See SCANNER_ALTERNATIVES.md for the upstream comparison and the basis for
accepting transient CHMP status 0x01. The worker now optionally captures
a bounded stderr prefix and exposes only allowlisted static phase labels;
no scan contents or raw error text are logged. This is diagnostic evidence
only, not proof of recovery. The LAN lab is manual, temporary, IP-gated,
and HTTP without client authentication or encryption; it is not the final
production service.

## Higher-resolution laboratory preparation
The trusted hardware worker now accepts explicit 150/300/600 DPI and
grayscale laboratory settings. The parameter generator and expected
raster calculation share the same 32-pixel alignment rule. Full-platen
expected dimensions are 1248 x 1753, 2496 x 3507, and 4960 x 7015.
Only 150 DPI RGB is confirmed on MG3050; other dimensions and actual
grayscale output are hypotheses until decoded on the physical device.
Per-resolution protocol and process deadlines are bounded separately
(35/45, 85/100, 145/165 seconds). These are direct worker test settings,
not yet selectable through eSCL. Native client job expiry and retry
handling must be adapted before high-resolution advertisement.

Diagnostics preserve an allowlisted failing protocol phase before
cleanup and retain a bounded rolling stderr tail, rather than losing
late failures after many status polls. No raw device responses or scan
contents are logged. New tests reproduce a late failure followed by
cleanup and verify higher-resolution argument propagation.
