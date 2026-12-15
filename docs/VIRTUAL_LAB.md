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
a synthetic marker fixture; JPEG decoding, eSCL and native macOS discovery
are pending. No physical device is contacted or scan contents collected.
