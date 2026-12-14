#!/usr/bin/env bats
# Downloading the drivers named in the printers' Driver file URL (drivers.sh).

load helpers

setup() {
	fake_bin
	export AIRPRINT_TEST_OPTIONS="${BATS_TEST_TMPDIR}/options.json"
	export AIRPRINT_TEST_DRIVERS="${BATS_TEST_TMPDIR}/drivers"
	export AIRPRINT_TEST_WORK="${BATS_TEST_TMPDIR}/work"
	fake curl <<'EOF2'
#!/bin/bash
echo "$*" >> "${BATS_TEST_TMPDIR}/curl"
while [ $# -gt 1 ]; do [ "$1" = "-o" ] && { echo data > "$2"; }; shift; done
EOF2
	# Nothing is installed in these tests.
	fake dpkg-deb <<'EOF2'
#!/bin/bash
echo amd64
EOF2
	fake dpkg <<'EOF2'
#!/bin/bash
echo amd64
EOF2
	fake install <<'EOF2'
#!/bin/bash
echo "install $*" >> "${BATS_TEST_TMPDIR}/installed"
EOF2
}

options() {
	jq -n --args '{printers: [$ARGS.positional[] | {name: "P", driver: .}]}' "$@" > "${AIRPRINT_TEST_OPTIONS}"
}

@test "an https driver is downloaded, refusing a redirect to http" {
	options "https://cdn.example.com/canon_amd64.deb"
	run bash "${ADDON}/drivers.sh"
	[ "${status}" -eq 0 ]
	[ -f "${AIRPRINT_TEST_DRIVERS}/canon_amd64.deb" ]
	grep -q -- "--proto-redir =https" "${BATS_TEST_TMPDIR}/curl"
}

@test "a plain http driver still works, with a warning" {
	options "http://cdn.example.com/canon.ppd"
	run bash "${ADDON}/drivers.sh"
	[[ "${output}" == *"warning: canon.ppd is downloaded over plain http"* ]]
	[ -f "${AIRPRINT_TEST_DRIVERS}/canon.ppd" ]
	! grep -q -- "--proto-redir" "${BATS_TEST_TMPDIR}/curl"
}

@test "the file is named after the link's path, not its query" {
	options "https://cdn.example.com/dl/Canon.tar.gz?token=a/b#x"
	run bash "${ADDON}/drivers.sh"
	[ -f "${AIRPRINT_TEST_DRIVERS}/Canon.tar.gz" ]
}

@test "a link without a file name is skipped" {
	options "https://cdn.example.com/" "https://cdn.example.com/.downloaded"
	run bash "${ADDON}/drivers.sh"
	[[ "${output}" == *"ignoring driver link https://cdn.example.com/:"* ]]
	[[ "${output}" == *"ignoring driver link https://cdn.example.com/.downloaded:"* ]]
	[ ! -f "${BATS_TEST_TMPDIR}/curl" ]
	# .downloaded is the list of downloads, not overwritten.
	[ -f "${AIRPRINT_TEST_DRIVERS}/.downloaded" ]
}

@test "a driver no longer listed is removed" {
	options "https://cdn.example.com/old.ppd"
	bash "${ADDON}/drivers.sh"
	[ -f "${AIRPRINT_TEST_DRIVERS}/old.ppd" ]
	options "https://cdn.example.com/new.ppd"
	run bash "${ADDON}/drivers.sh"
	[ ! -f "${AIRPRINT_TEST_DRIVERS}/old.ppd" ]
	[ -f "${AIRPRINT_TEST_DRIVERS}/new.ppd" ]
}

# The fake curl downloads "data\n".
DATA_SHA256=6667b2d1aab6a00caa5aee5af8ad9f1465e567abf1c209d15727d57b3e8f6e5f
OTHER_SHA256=0000000000000000000000000000000000000000000000000000000000000000

printer_with_sha256() {
	jq -n --arg url "$1" --arg sha "$2" '{printers: [{name: "P", driver: $url, driver_sha256: $sha}]}' > "${AIRPRINT_TEST_OPTIONS}"
}

@test "a driver that matches its SHA-256 is kept" {
	printer_with_sha256 "https://cdn.example.com/canon.ppd" "${DATA_SHA256}"
	run bash "${ADDON}/drivers.sh"
	[ "${status}" -eq 0 ]
	[ -f "${AIRPRINT_TEST_DRIVERS}/canon.ppd" ]
	grep -q "canon.ppd" "${BATS_TEST_TMPDIR}/installed"
}

@test "a driver that does not match its SHA-256 is not installed" {
	printer_with_sha256 "https://cdn.example.com/canon.ppd" "${OTHER_SHA256}"
	run bash "${ADDON}/drivers.sh"
	[ "${status}" -eq 0 ]
	[[ "${output}" == *"canon.ppd does not match the SHA-256 set for it; not installed"* ]]
	[ ! -e "${AIRPRINT_TEST_DRIVERS}/canon.ppd" ]
	[ ! -e "${AIRPRINT_TEST_DRIVERS}/canon.ppd.part" ]
	[ ! -f "${BATS_TEST_TMPDIR}/installed" ]
}

@test "a cached driver that matches its SHA-256 is not downloaded again" {
	mkdir -p "${AIRPRINT_TEST_DRIVERS}"
	printf 'data\n' > "${AIRPRINT_TEST_DRIVERS}/canon.ppd"
	printer_with_sha256 "https://cdn.example.com/canon.ppd" "${DATA_SHA256}"
	run bash "${ADDON}/drivers.sh"
	[ ! -f "${BATS_TEST_TMPDIR}/curl" ]
	grep -q "canon.ppd" "${BATS_TEST_TMPDIR}/installed"
}

@test "a cached driver that does not match its SHA-256 is downloaded again" {
	mkdir -p "${AIRPRINT_TEST_DRIVERS}"
	printf 'old\n' > "${AIRPRINT_TEST_DRIVERS}/canon.ppd"
	printer_with_sha256 "https://cdn.example.com/canon.ppd" "${DATA_SHA256}"
	run bash "${ADDON}/drivers.sh"
	[[ "${output}" == *"canon.ppd does not match its SHA-256, downloading it again"* ]]
	grep -q "canon.ppd" "${BATS_TEST_TMPDIR}/curl"
	[ "$(cat "${AIRPRINT_TEST_DRIVERS}/canon.ppd")" = "data" ]
}

@test "the SHA-256 of a link shared by two printers is the one that is set" {
	jq -n --arg sha "${OTHER_SHA256}" '{printers: [
		{name: "A", driver: "https://cdn.example.com/canon.ppd"},
		{name: "B", driver: "https://cdn.example.com/canon.ppd", driver_sha256: $sha}]}' > "${AIRPRINT_TEST_OPTIONS}"
	run bash "${ADDON}/drivers.sh"
	[[ "${output}" == *"canon.ppd does not match the SHA-256 set for it"* ]]
	[ ! -e "${AIRPRINT_TEST_DRIVERS}/canon.ppd" ]
}

@test "legacy i386 packages are allowed only on enabled amd64" {
	load_functions "${ADDON}/drivers.sh" can_install_arch
	fake dpkg <<'EOF2'
#!/bin/bash
[ "$1" = --print-foreign-architectures ] && echo i386
EOF2
	can_install_arch amd64 i386
	can_install_arch amd64 amd64
	can_install_arch arm64 arm64
	can_install_arch arm64 all
	! can_install_arch arm64 i386
	! can_install_arch amd64 arm64
	! can_install_arch amd64 ""
}

@test "foreign architecture must be enabled" {
	load_functions "${ADDON}/drivers.sh" can_install_arch
	fake dpkg <<'EOF2'
#!/bin/bash
exit 0
EOF2
	! can_install_arch amd64 i386
}
