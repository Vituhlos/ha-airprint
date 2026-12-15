Reference: https://github.com/wailun42/canon-g3010-chmp-scanner/tree/9bc5e59e949df4c53a1669a88b887cd6a605782e

# PBAS scanner development
The CHMP reference implementation is MIT licensed; see licenses/canon-g3010-chmp-scanner-MIT.txt.
The transport handshake was previously observed on MG3000. No image acquisition has been verified.
Phase A: implement a bounded, explicit opt-in handshake, with no job creation or scan commands.
Phase B: prove scanner capabilities and session cleanup on the physical test device before acquiring a user-authorized test image.
Phase C: add an isolated scanner worker and eSCL adapter in the existing AirPrint app, with opt-in Bonjour advertisement and no document persistence by default.
No automatic scanner process or network endpoint is enabled in this commit.
