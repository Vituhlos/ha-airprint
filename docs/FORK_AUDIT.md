# Fork inventory
Inventory as of 2026-12-14. Counts are relative to upstream/main; unique commits include merge/release commits and overlapping functionality.

| Remote | Ahead | Behind | Pinned head |
|---|---:|---:|---|
| Gyang91 | 73 | 4 | `be2b125a93ce2fa04378100f9ebce44ab1b52bd5` |
| Swegu | 26 | 4 | `0f3ccd46a9deb7ae824e72ac50591d8e18709f9c` |
| bbc8282 | 9 | 4 | `eeedd0390c7330eedf0f5025b85d51d199b1809d` |
| t75f7mj74n-hash | 6 | 4 | `e2504182f2340dabf7a781d840c78a3a1f5da901` |
| Felixre7 | 6 | 4 | `728beb60fdf8908b7fa8c705b4d3391b822a49ba` |

Upstream main: `a04294269f2f6c1196e3d62f079034da44c14042`

## Selection strategy
- Gyang91: primary evaluation candidate (driverless IPP, queue matching, retries, security, CI). Review as a whole; do not assume all changes are compatible.
- Swegu: multi-supply data, controls, broader discovery. Preserve the existing domain rather than importing its rebranding blindly.
- bbc8282: authenticated CUPS administration, job diagnostics, manual IPP.
- t75f7mj74n-hash: legacy i386 support and supplies. Do not redistribute proprietary binaries without verifying their own licenses.
- Felixre7: mDNS resolver fix 730701de imported with attribution. Retain its regression tests.
- PBAS: recovered state enum and localized states. Local monitor and queue overrides are preserved separately and must be generalized.
- Never cherry-pick automation that assumes another maintainer's credentials or organization. Review release workflows before enabling them.

## Gyang91 — commit inventory

- `30b1dae` feat: driverless printing (IPP Everywhere) when no bundled driver matches
- `ebe7c28` ci: release-please pipeline, auto-merge and Dependabot like the other forks
- `958f353` chore: point add-on, integration and links to the Gyang91 fork
- `b8e8749` fix: resolve printers whose Bonjour name contains spaces
- `c394699` fix: build driverless PPDs with cups-filters and print them over IPP
- `7a6aba2` chore(main): release 1.13.0 (#1)
- `7701693` docs: GHCR package inherits the repository's public visibility
- `8e67564` ci: current action versions and a weekly image vulnerability scan
- `a832f56` chore(main): release 1.13.1 (#2)
- `cee1d13` ci: run Trivy from its container image
- `0f5a925` chore(deps): apply Debian security updates on every image build
- `c512bba` fix: keep jobs for a switched-off printer waiting for 20 minutes
- `84e9780` chore(main): release 1.13.2 (#3)
- `c42e52e` fix: never offer the add-on's own AirPrint queue as a new printer
- `c78503f` chore(main): release 1.13.3 (#4)
- `d8900c5` chore: note the own-advert and job-retry traps in CLAUDE.md
- `638c4f8` fix: a configured printer that is switching off is not a new printer
- `79be36a` chore(main): release 1.13.4 (#5)
- `294a40b` perf: see print jobs within 30 s and restart when a service dies
- `a167593` chore(main): release 1.13.5 (#6)
- `92d28f5` fix: a sleeping printer that misses one mDNS browse stays Online
- `bc50b29` chore(main): release 1.13.6 (#7)
- `c7f20ce` fix: a helper bug never takes printing down; quieter log, fewer writes
- `df6f325` chore(main): release 1.13.7 (#8)
- `2cca5e5` fix: an empty location no longer shifts the driver into it
- `6e6f4ec` docs: fix escaped tab in CLAUDE.md
- `504e09c` chore(main): release 1.13.8 (#9)
- `5551200` feat: print over a VPN with a "networks allowed to print" option
- `f6061ea` chore(main): release 1.14.0 (#10)
- `d1e3282` docs: a VPN profile printer needs ForceTLS on iOS
- `4248b76` chore(main): release 1.14.1 (#11)
- `700f063` fix: printer control needs authentication; keep the TLS certificate
- `4f1f8bf` chore(main): release 1.14.2 (#12)
- `7c28f7d` docs: which printers work, security, and what the fork adds
- `af5986a` chore(main): release 1.14.3 (#13)
- `3e94795` fix: check driver links in the form, and point at the right place for them
- `7c1c46c` fix: keep device discovery away from the printer's raw port, and stop repeating notifications
- `dba461f` test: shell tests, integration tests in CI, blocking shellcheck, image checks
- `af8fa41` chore(main): release 1.14.4 (#15)
- `4a7434e` ci: delete the release branch when the Release workflow merges it
- `6efc52a` ci: delete merged branches by hand too, and document who deletes what
- `4a01325` ci: prune branches nothing needs any more
- `82853d4` feat: fix "needs a driver" from the repair itself
- `01c98d2` feat: switch the printer on for a print job, and off again when idle
- `a1ab955` chore(main): release 1.15.0 (#19)
- `a5762b2` fix: remove power control again, and bring the docs up to date
- `1001bfd` chore(main): release 1.15.1 (#21)
- `5b2aa58` fix: a printer without SNMP no longer reads Problem forever
- `f0918e1` chore(main): release 1.15.2 (#23)
- `3d64613` docs: README header that renders in the Marketplace
- `6d5d2e8` chore(main): release 1.15.3 (#25)
- `103c82f` ci: README-only changes no longer cut a release
- `3fe0212` docs: how-tos for everyday use, and say plainly that printers need Bonjour
- `7527c01` fix: give printers added by IP address a print queue
- `ce49da1` chore(main): release 1.15.4 (#29)
- `0ecafe6` docs: Document the Printer field and the available icons
- `1e004b1` ci: restrict CI workflow permissions
- `f3c89f8` fix: listen on IPv6 so iPhones on the home network find the printer
- `b6a8e38` chore(main): release 1.15.5 (#31)
- `92b0dbf` fix: advertise IPv4 only so iPhones do not time out on an IPv6 address
- `2c5358d` chore(main): release 1.15.6 (#33)
- `fb6db84` fix: take Debian's security updates on every release build
- `545f5fc` chore(main): release 1.15.7 (#35)
- `037f564` ci: scan the published image at the end of every release
- `d12a665` feat: Optional SHA-256 for a printer's driver file
- `e16811e` fix: Refuse a driver SHA-256 the add-on is too old to check
- `5cbb8c9` fix: Take Home Assistant API access away from the add-on
- `130de7c` ci: Wait a week before taking a new dependency version
- `51cb8cc` ci: Pin every released action to a commit SHA
- `7f45927` build: Keep line endings LF in every checkout
- `9b4b916` docs: Edit a printer with the gear icon, not the menu
- `2bbb4d9` fix: Driver SHA-256 error text that hassfest rejected as HTML
- `be2b125` chore(main): release 1.16.0 (#38)

## Swegu — commit inventory

- `5d3b40e` fix: migrate Supervisor API to get_supervisor_client and set up Swegu/ha-airprint fork
- `da8eb38` feat: add multi-cartridge supplies, button controls, and Epson ESC/P-R 1.8.8 drivers
- `7b29057` feat: rebrand to Swegu AirPrint (swegu_airprint, port 8199) for side-by-side install and fix escpr autoreconf
- `33a1d4e` fix: build printer-driver-escpr 1.8.8-1 via Debian source package and patches
- `74788ee` fix: install patch, xz-utils, and fakeroot in escpr-builder stage
- `590e3a3` fix: fetch latest epson-inkjet-printer-escpr via apt-get source from Debian sid
- `4bd2bc5` chore: version 1.13.0
- `deda1be` fix: shorten mDNS service type to _swegu-airprint._tcp (RFC 6763 <=15 chars)
- `6934f32` chore: version 1.13.1
- `dff7c2b` feat: discover printers over IPP and LPD in addition to PDL, and document required printer settings
- `a4fe03f` chore: version 1.13.2
- `369cdfe` chore: rename project to AirPrint Bridge (airprint_bridge, _airprint-br._tcp)
- `6ebc1c9` chore: version 1.14.0
- `e63ba68` fix: eliminate startup discovery race so discovered printers pre-fill the setup form
- `c9c58f5` chore: version 1.14.1

## bbc8282 — commit inventory

- `301f76a` Support manually configured IPP printers and verified M2020 drivers
- `6ff214f` Trigger CI after enabling workflows in the fork
- `0c58033` Scope HACS registry metadata checks to the personal fork
- `deb693e` Expose CUPS job cancellation and debug diagnostics in app logs
- `ac00573` Add dedicated configurable CUPS web administrator and authentication smoke tests
- `eeedd03` Release 1.13.0 so installed apps receive the CUPS administrator schema

## t75f7mj74n-hash — commit inventory

- `22fede3` feat: bundle the Brother DCP-1610W driver and support i386 vendor drivers
- `cb6a1ec` fix: printers with spaces in their Bonjour name showed Offline
- `dacf772` fix: take the printer's address from this cycle's discovery scan
- `a4f6ad6` fix: advertise printers on the HA host's real name, not "home-assistant"
- `59f0553` fix: jobs to printers with spaces in their name failed "Unable to locate printer"
- `e250418` fix: report toner for Brother lasers

## Felixre7 — commit inventory

- `730701d` Fix escaped mDNS service matching in monitor
- `59fb558` chore: version 1.12.1
- `b6626d4` ci: lowercase the release image name
- `d5af908` build: build the add-on locally; version 1.12.2
- `728beb6` fix: restore the published image with the correct ghcr.io path; version 1.12.3

## Initial merge analysis
A three-way dry run of PBAS develop with Gyang91 main identified eight conflicting paths: CI, development instructions, add-on configuration, monitor, integration constants, coordinator, manifest and sensor. Do not resolve these wholesale with ours/theirs.
Gyang91 vs current upstream has four conflicting paths: add-on configuration, constants, coordinator and manifest.
The candidate branch pbas/eval/gyang91 pins Gyang91 1.16.0 for review. The PBAS baseline branch remains separate.
The empty-location fix in Gyang91 depends on its new match.sh format; port the matching layer as a coherent unit, not an isolated patch.
The recovered local printer override includes installation-specific IP addresses. It is intentionally excluded from tracked source and needs generalization.

## Candidate integration
Gyang91 1.16.0 merged into an isolated topic branch with ancestry preserved.
Retain PBAS polling and enum states, use the newer runtime_data integration API, and preserve the original status entity key and icon mapping.
The candidate deliberately excludes Gyang91 automated merge/release/pruning workflows. CI is adopted for testing only.
SNMP sentinel values are rejected and error bitfields are validated before decoding.
No installation-specific overrides or private configuration are tracked. The live HA version is unchanged.

## Supply diagnostics adaptation
Swegu commit da8eb38c inspired the multi-supply table parser and dynamic HA
entities. PBAS preserves the legacy toner field, separates both Printer MIB
indexes, retains unknown values as null, and adds a bounded MG3000 Remote UI
read-only adapter. The live MG3000 query worked in a separate test process.
Swegu's unauthenticated POST control endpoints are not imported. Design an
authenticated control mechanism before adding print/cancel/refresh buttons.
No live HA configuration was changed.

## CUPS administration adaptation
bbc8282's commits deb693e0 and ac00573c provide the basis for scheduler log
routing and dedicated web administration. PBAS rejects the upstream default
password, keeps the account disabled until a strong password is configured,
locks the account before rotating credentials, and requires encrypted access
to the configuration endpoint. Diagnostic logging defaults to warn.
Administrative changes use CUPS authentication, not an unauthenticated custom
HTTP control endpoint. Added local unit tests and isolated CI smoke tests.

## Legacy drivers and explicit transport
Adapted t75f7mj74n-hash commits 22fede3 and e250418: AMD64 enables i386
runtime support; archive packages are classified by Debian package metadata,
not filename, and incompatible architectures are skipped. No proprietary
Brother packages copied. Brother private SNMP toner is used only for a
Brother model with one unambiguous black toner row whose level is unknown;
physical Brother validation remains pending. Escaped Bonjour URI handling
is already present in the Gyang91 foundation.
Adapted bbc8282 301f76a manual-driver concept into exact installed PPD and
explicit socket/IPP/IPPS/LPD transport mapping keyed by existing device
identity. Invalid/ambiguous overrides fail closed rather than silently
matching another driver. The option is available in app configuration;
an HA integration editor and full IPP availability probing remain pending.

## Direct transport monitoring
Adapted bbc8282 301f76a read-only IPP probing, validating the response
content type, request ID, status and printer-state attribute. Direct
transports no longer assume a configured IP means online. Positive SNMP,
IPP or (for socket/LPD) ICMP evidence is required; an unreachable or
nonresponding host is reported offline. Raw print ports are not probed.
Recover the effective queue URI after an independent monitor restart;
keep the original integration identity. TLS verification remains enabled.
Devices that reject all these probes may appear offline even if able to
print; ICMP reachability does not prove a working print service.
Actual printer migration, IPv6 transport handling, and driverless
capability selection remain separate work.
