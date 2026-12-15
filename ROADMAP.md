# Roadmap
## Phase 0 — reproducible baseline
- [x] Clone upstream and all five forks; preserve commit ancestry.
- [x] Preserve deployed source privately outside the Git repository.
- [x] Import Felixre7 escaped-mDNS fix and regression tests.
- [x] Recover PBAS enum states, Czech state translations and 10-second polling.
- [x] Create GitHub fork and attach authenticated origin.
- [ ] Pin public release baseline and capture test results.
## Phase 1 — print foundation
- [ ] Evaluate Gyang91 1.16.0 and reconcile with current upstream.
- [ ] Audit and integrate driver selection, manually configured URI, Bonjour deduplication, retry, queue recovery, authentication and least-privilege changes.
- [ ] Review Swegu multi-supply telemetry and authenticated controls; bbc8282 CUPS admin and job diagnostics; t75f7mj74n-hash legacy driver support.
- [ ] Replace site-specific overrides with generic explicit configuration and stable printer identities.
- [x] Bring Canon HTTP supply parser into the shared diagnostics layer; distinguish unknown from empty.
- [ ] Complete CZ/EN translation coverage, CI and AMD64/ARM64 builds.
## Phase 2 — scan
- [x] Add an offline virtual printer and CHMP scan sequence simulator with fault scenarios.
- [x] Add an experimental eSCL service core and loopback HTTP smoke test backed by virtual CHMP.
- [x] Add a cooperative asynchronous virtual scan worker with cancellation and concurrent HTTP tests.
- [x] Add an experimental subprocess worker boundary, deadline, and in-memory recovery latch (virtual tests).
- [x] Add an optional persistent per-device ownership journal and restart regression tests.
- [x] Add bounded JPEG/PNG/PDF conversion and multi-page PDF export with virtual format tests.
- [x] Generate AirScan DNS-SD records and verify discovery and image acquisition with an independent SANE client on an isolated network.
- [ ] Verify native macOS discovery and scanning; select production announcement policy only after hardware validation.
- [ ] Add manual multi-page collection UI; validate format negotiation with native clients.
- [ ] Configure production durable storage, verified hardware recovery and least-privilege execution.
- [ ] Connect the experimental scan sequence to a bounded real CHMP transport after verifying capability/session responses on hardware.
- [x] Verify CHMP capability acknowledgement and controlled physical 150 DPI RGB scan on MG3050 (full JPEG decode).
- [x] Verify real eSCL HTTP -> isolated CHMP worker -> physical MG3050 -> decoded JPEG over loopback.
- [ ] Restrict LAN access and validate native macOS AirScan against real backend.
- [ ] Decode full capability fields; validate additional resolutions, grayscale, regions and preview.
- [ ] Review scanner backend licenses; implement an isolated, bounded-time adapter in the same container.
- [ ] Implement and test eSCL endpoints and Bonjour advertisement, then validate macOS Image Capture.
- [ ] Add local web UI, authenticated management, optional PDF export; never persist scans by default.
## Phase 3 — deployment
- [ ] Build/test on an isolated instance; plan config and entity migration and rollback.
- [ ] Verify queue name, IPP, AirPrint, power cycle, cancellation, supply readings, scanner failure isolation.
- [ ] Only after approval of any irreversible changes, migrate the active HA installation.

### Scanner interoperability follow-up
- [x] Native macOS discovery and physical JPEG retrieval confirmed with user.
- [x] Audit existing direct CHMP, SANE and eSCL alternatives (docs/SCANNER_ALTERNATIVES.md).
- [ ] Resolve intermittent physical scan failure; validate repeated scans and preview.
- [ ] Compare ScanGear/SANE with AirSane in disposable hardware lab.
- [ ] Verify and expose 300/600 DPI, grayscale and region settings individually.
- [ ] Finalize print/scan arbitration, persistent recovery, production network policy and HA setup.
