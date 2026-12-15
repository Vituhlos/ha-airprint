# Scanner architecture audit (2026-12-15)

Goal: a single Home Assistant add-on for existing CUPS printing plus native
network AirScan on Canon MG3050, no client-side vendor software. Preserve
physical Wi-Fi operation, recovery isolation, and the HA integration.

## Alternatives

- [pixma-rs](https://github.com/pdrgds/pixma-rs), reviewed commit
  abfedf64af341a14d280822e5c237db6ae1a8ca1, MIT OR Apache-2.0.
  Closest direct alternative: Rust CHMP/eSCL bridge for G3010 on macOS.
  Its translator scales 1/300-inch regions to device pixels and passes
  resolution and color mode. Its session implementation recognizes transient
  status 0x01 in addition to 0x00/0x02; it also bounds the status wait.
  Its HTTP layer uses a shorter NextDocument wait with retry. It is not
  verified on MG3050 and its documented deployment is a Mac daemon, not HA.
  The reviewed session uses early returns before final cleanup on some
  failures, and the shown image block loop does not impose a byte limit.
  Preserve PBAS bounded capture and recovery instead of replacing blindly.
  The 0x01 observation informed our own protocol change; the MIT notice is
  retained under docs/licenses/pixma-rs-MIT.txt.
- [AirSane](https://github.com/SimulPiscator/AirSane), GPL-3.0.
  Mature SANE-to-eSCL bridge with JPEG/PNG/PDF, mDNS, and web UI.
  A candidate if a SANE backend can actually acquire images over this
  scanner's Wi-Fi. Standard pixma backend did not discover our device
  in prior direct network testing. Do not equate USB support with verified
  CHMP Wi-Fi support. Review license obligations before any code reuse.
- [scangearmp2-sane](https://github.com/pvanderlinden/scangearmp2-sane):
  MG3000 is listed; documentation describes 75/150/300/600 DPI, color,
  grayscale and Wi-Fi, with Canon proprietary libraries and GPL backend.
  This is the strongest candidate for a separate, disposable comparison
  of SANE-based operation. Binary dependencies, provenance, redistribution
  terms, architectures and actual network acquisition must be verified.
  No vendor binaries bundled or installed in PBAS by this audit.
- [ishioni/hass-addons](https://github.com/ishioni/hass-addons): separate
  CUPS and AirSane HA add-ons, GPL-3.0. Useful packaging reference; not
  evidence of direct CHMP support.
- [mfp-print-scan-server](https://github.com/bogdik/mfp-print-scan-server):
  MIT, printing, eSCL, SANE/WIA and web UI. The documented physical Canon
  validation is MG2500 USB, not MG3050 CHMP Wi-Fi.
- [airscan-wsd-bridge](https://github.com/amrehabmohamed/airscan-wsd-bridge):
  MIT, Mac-local WSD/eSCL bridge with documented G3010 testing. Requires
  working WSD; not yet demonstrated on our MG3050. Notes about preventing
  concurrent printing/scanning and high-resolution timing are relevant.
- [canon-g3010-chmp-scanner](https://github.com/wailun42/canon-g3010-chmp-scanner):
  already attributed in SCANNING.md; reference CHMP capture, not a complete
  HA AirScan service.

## Decision and remaining validation

Keep the currently demonstrated PBAS CHMP path while measuring alternatives.
No claim of being first or unique. Prefer replacing components only after
an independent comparative hardware test demonstrates equivalent function
and acceptable licensing/deployment constraints. Investigate SANE/ScanGear
plus AirSane rather than assuming it cannot work; prefer direct CHMP if it
avoids proprietary runtime dependencies and meets reliability requirements.

Native macOS has already discovered PBAS and retrieved real JPEG documents.
The operator confirmed the saved result looks correct. A later overview
scan returned HTTP 500 and latched recovery; its underlying failure was not
logged by the old worker. The new status-0x01 tolerance is a hypothesis,
not a confirmed cause or hardware fix. Add bounded stage diagnostics;
verify repeated scans after explicit recovery before expanding resolution.
Prioritize 300 DPI then 600 DPI, grayscale, full-platen geometry,
preview, crop, cancellation, offline behavior, print/scan arbitration,
and production packaging. No device claim or advertised capability
without test evidence; no blind unlocking or new hardware scan during
uncertain ownership.

### Additional ScanGear candidate
The ThierryHFR/scangearmp2 upstream explicitly describes a GPL SANE
backend built on Canon binary libraries; libmfp2-canon separates the
GPL backend from the proprietary runtime. Both list MG3000. The regular
sane-pixma support table also lists MG3000 USB/Wi-Fi up to 600 DPI,
but its documented BJNP/MFNP transport did not work in our previous
network test. These are different implementations, so the alternative
remains worth testing. No installation or scan has been attempted
while the physical scanner ownership journal is pending. Use an
isolated, temporary Linux environment and inspect the actual Canon
license and architecture support before bundling any dependency.
