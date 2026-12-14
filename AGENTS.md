# PBAS AirPrint — agent instructions
Read PROJECT_VISION.md, ROADMAP.md and docs/FORK_AUDIT.md before editing.
Work in topic branches. Prefer small auditable cherry-picks with attribution over wholesale merges. Never push to upstream or another contributor's fork.
Do not include local baseline snapshots or real installation configuration in Git. Use synthetic fixtures.
Keep printing, scanning and monitoring isolated even when they share one app. Use bounded requests, validated data and authenticated mutation endpoints.
Run regression tests and document what was actually tested; distinguish simulated results from physical tests. Do not deploy to production or remove existing entities as part of routine code edits.
