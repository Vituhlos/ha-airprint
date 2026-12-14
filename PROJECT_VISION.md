# PBAS AirPrint
A single Home Assistant app and companion integration for driverless and legacy printing, scanning, diagnostics and local device management.
## Non-negotiables
- Printing must continue if the scanner or diagnostics fail.
- Preserve the existing queue ID, integration domain, entity unique IDs and existing users' configuration during migration.
- Keep upstream attribution and MIT notices; separately verify vendor-driver redistribution rights and scanner backend licenses.
- Local-first, no cloud dependency; administrative actions authenticated and restricted to trusted networks.
- Czech and English translations; stable machine-readable states.
- Do not expose private addresses, configuration, tokens, credentials or physical scan contents in public commits.
## Scope
CUPS/IPP/AirPrint; Bonjour discovery; legacy vendor drivers and IPP Everywhere; separate supply readings; CUPS job controls; scanning via pluggable backends and eSCL only after physical compatibility is proven.
