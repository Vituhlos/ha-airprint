# PBAS Virtual Print & Scan Lab

Development-only fixtures; no printer, network, persistent service or extra
production container required.

Run from the repository root with Python 3.11+:

    python3 -m unittest -v tests.test_scan_lab tests.test_print_lab

The same suite runs on the built AMD64 and ARM64 images in CI, with networking
disabled and a read-only source mount. The fixtures are outside the Docker
build context and are never installed in the production image.

| Scenario | Verification |
|---|---|
| Full CHMP sequence | Command order, checksum, polling, image block assembly, cleanup |
| Scanner unavailable / busy | No scan, no abort of an unconfirmed job |
| Cancel / timeout / malformed status | Confirmed session and job cleanup |
| Truncated or oversize image | Rejection without publishing a result |
| Failed cleanup | No false success |
| Printer power cycle | Offline / printing / ready state logic and queued-job model |
| Paper jam / empty tray | State mapping and simulated cancellation |
| Ink 60%, 0%, unknown | Canon and SNMP production parsers |

The print queue is a simulated state model, not an emulated CUPS scheduler.
Actual CUPS held-job cancellation is covered by the separate CUPS smoke test.
The IPP HTTP exchange is covered by tests/ipp_probe_smoke.py. The scan image is
a synthetic JPEG; full JPEG decoding and native macOS discovery
are pending. No physical device is contacted or scan contents collected.

## eSCL extension
The CHMP simulator now returns a valid synthetic JPEG rather than a marker
fixture. The eSCL HTTP smoke test drives the virtual CHMP sequence via
ScanJobs and NextDocument. It verifies the returned JPEG byte-for-byte, and
tests cancellation, expiry, unsupported settings and capture failure in
separate service tests. The HTTP listener exists only during the test,
binds to 127.0.0.1, and is never part of production startup.

    python3 -m unittest -v tests.test_escl tests.escl_smoke

The eSCL worker concurrency tests exercise pending retrieval, cancellation,
ownership during delayed cancellation, expiration and shutdown. A loopback
HTTP test holds the virtual capture open while independent status, retrieval,
cancel and new-job requests are made. No production service is started.

    python3 -m unittest -v tests.test_scan_worker tests.escl_smoke

## Process worker regression
The synthetic subprocess suite verifies successful capture and reuse,
cancellation, hard deadlines, rejection of concurrent work, malformed or
oversized output, absence of inherited Supervisor credentials, and
fail-closed eSCL state after a worker failure. A synthetic worker ignores
SIGTERM to exercise forced termination. Run on Linux in an isolated
container; the suite is separate from Home Assistant's socket-guarded tests.

    python3 -m unittest -v tests.worker_smoke

## Recovery journal regression
Storage tests cover exclusive ownership, directory permissions, symlink
markers, fsync failure and successful release. Process smoke tests verify
that a new worker rejects a pending marker left by a timed-out worker or
abruptly exiting owner. Test storage is disposable; no HA data is changed.

    python3 -m unittest -v tests.test_recovery tests.worker_smoke

## Image format regression
The codec smoke tests require Pillow and test actual JPEG/PNG decoding,
a three-page PDF, source metadata stripping, limits, and eSCL content-type
selection. They run in the actual add-on build on both architectures;
Ghostscript validates the PDF when available. They are separate from HA's
integration tests to avoid adding Pillow as an integration dependency.

    python3 -m unittest -v tests.formats_smoke

## Independent AirScan client and DNS-SD
The Linux client smoke test uses sane-airscan via scanimage and checks a
decoded 128 x 128 RGB PNM image rather than merely comparing HTTP bytes.
The Bonjour smoke test publishes the synthetic service on a dedicated
internal Docker network and runs the same client with discovery enabled and
no static device configuration. These tests are isolated from the LAN; do not
run the Bonjour test on the host network. The test image requires sane-airscan,
sane-utils, avahi-utils, avahi-daemon and dbus. The CI job provisions and
removes its own network.

## Physical-device regression
The MG3050 can return an exact empty non-final ACK before the next
image block. Virtual tests reproduce intermittent empty blocks and
permanent empty replies. The protocol retries at most eight times per
block with a 250 ms delay and retains its overall deadline and cleanup.
Transport tests verify the observed Canon XML acknowledgement schema
and forbid automatic reconnection after socket loss.

## Hardware bridge wiring regression
Hardware bridge tests check the fixed physically verified profile, the
journal-controlled subprocess configuration, and rejection of non-loopback
physical HTTP binding. The HTTP smoke tests also cover delayed document
retrieval without blocking status queries. These tests do not activate
physical hardware in CI.
