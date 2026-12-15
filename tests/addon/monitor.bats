#!/usr/bin/env bats
# Printer status from SNMP (monitor.sh).

load helpers

setup() {
	OID_UPTIME=.1.3.6.1.2.1.1.3.0
	OID_SUPPLY=.1.3.6.1.2.1.43.11.1.1.6.1.1
	OID_LEVEL=.1.3.6.1.2.1.43.11.1.1.9.1.1
	OID_CAPACITY=.1.3.6.1.2.1.43.11.1.1.8.1.1
	OID_PAGES=.1.3.6.1.2.1.43.10.2.1.4.1.1
	# shellcheck source=../../airprint/match.sh
	. "${ADDON}/match.sh"
	load_functions "${ADDON}/monitor.sh" snmp_status error_reasons host_of advertised job_counts printer_state supervisor_get direct_reachable snmp_answered
	declare -gA SNMP_SEEN=()
	fake_bin
}

@test "snmp_value matches by OID, not by line (CLAUDE.md: SNMPv1 drops missing objects)" {
	out=$(printf '%s\n' "${OID_UPTIME} 12345" "${OID_SUPPLY} \"Black Toner\"" "${OID_LEVEL} 640")
	[ "$(snmp_value "${out}" "${OID_SUPPLY}")" = "Black Toner" ]
	[ "$(snmp_value "${out}" "${OID_LEVEL}")" = "640" ]
	[ -z "$(snmp_value "${out}" .1.2.3)" ]
}

@test "error_reasons decodes hrPrinterDetectedErrorState" {
	fake snmpget <<'EOF2'
#!/bin/bash
echo '"48 "'
EOF2
	# 0x48 = 0x40 out of paper + 0x08 door open
	run error_reasons 10.0.0.5
	[ "${lines[0]}" = "Out of paper" ]
	[ "${lines[1]}" = "Door open" ]
	[ "${#lines[@]}" -eq 2 ]
}

@test "error_reasons: no answer, no reasons" {
	fake snmpget <<'EOF2'
#!/bin/bash
exit 1
EOF2
	run error_reasons 10.0.0.5
	[ -z "${output}" ]
}

@test "host_of takes the address discovery resolved, or the socket:// IP" {
	found='[{"device":"dnssd://HP\\032Laser._pdl-datastream._tcp.local/","address":"192.168.1.50"}]'
	[ "$(host_of 'dnssd://HP\032Laser._pdl-datastream._tcp.local/' "${found}")" = "192.168.1.50" ]
	[ "$(host_of "socket://10.0.0.7:9100" "[]")" = "10.0.0.7" ]
	[ -z "$(host_of 'dnssd://Gone._pdl-datastream._tcp.local/' "${found}")" ]
}

@test "job_counts counts waiting jobs per queue" {
	fake lpstat <<'EOF2'
#!/bin/bash
echo "HP_Laser-12   root   1024   Tue 04 Nov 2026"
echo "HP_Laser-13   root   1024   Tue 04 Nov 2026"
echo "Office_2-3    root   1024   Tue 04 Nov 2026"
EOF2
	[ "$(job_counts | jq -c -S .)" = '{"HP_Laser":2,"Office_2":1}' ]
}

# One scan's decision, as scan() makes it, through the faked snmpget. Not in
# a subshell: SNMP_SEEN must carry over to the next scan.
scan_once() {
	local answered=false
	snmp_answered "$(snmp_status 10.0.0.5)" && answered=true
	printer_state "$1" "$2" "${answered}"
}

@test "printer_state: advertised printer without SNMP is Online, no Problem" {
	fake snmpget <<'EOF2'
#!/bin/bash
exit 1
EOF2
	scan_once dnssd://NoSnmp true
	[ "${ONLINE} ${PROBLEM}" = "true false" ]
	# Still fine on the next scan: it never answered, so silence means nothing.
	scan_once dnssd://NoSnmp true
	[ "${ONLINE} ${PROBLEM}" = "true false" ]
}

@test "printer_state: SNMP printer that goes silent while advertised is a Problem" {
	fake snmpget <<EOF2
#!/bin/bash
echo "${OID_UPTIME} 12345"
EOF2
	scan_once dnssd://Hp true
	[ "${ONLINE} ${PROBLEM}" = "true false" ]

	fake snmpget <<'EOF2'
#!/bin/bash
exit 1
EOF2
	scan_once dnssd://Hp true
	[ "${ONLINE} ${PROBLEM}" = "true true" ]
	# Gone from the network as well: Offline, not a Problem.
	scan_once dnssd://Hp false
	[ "${ONLINE} ${PROBLEM}" = "false false" ]
}

@test "printer_state: one printer answering SNMP does not make another a Problem" {
	printer_state dnssd://Hp true true
	printer_state dnssd://NoSnmp true false
	[ "${ONLINE} ${PROBLEM}" = "true false" ]
}

@test "printer_state: not advertised and silent is Offline" {
	printer_state dnssd://Gone false false
	[ "${ONLINE} ${PROBLEM}" = "false false" ]
}

@test "advertised: a Bonjour printer is on the network when discovery found it" {
	[ "$(advertised dnssd://Hp 192.168.1.50)" = true ]
	[ "$(advertised dnssd://Hp "")" = false ]
}

@test "printer_state: a direct IP printer needs positive reachability evidence" {
	printer_state socket://10.0.0.5 false false false
	[ "${ONLINE} ${PROBLEM}" = "false false" ]
	printer_state socket://10.0.0.5 false false true
	[ "${ONLINE} ${PROBLEM}" = "true false" ]
	printer_state socket://10.0.0.5 false false false
	[ "${ONLINE} ${PROBLEM}" = "false false" ]
	[ "$(advertised socket://10.0.0.5 10.0.0.5)" = false ]
}

@test "direct reachability uses read-only IPP and ICMP, not raw port" {
	fake timeout <<'EOF2'
#!/bin/bash
echo "$*" >> "${BATS_TEST_TMPDIR}/probe"
[[ "$2" = ping ]]
EOF2
	direct_reachable socket://10.0.0.5:9100 10.0.0.5
	grep -q 'python3 /ipp-probe.py check ipp://10.0.0.5/ipp/print' "${BATS_TEST_TMPDIR}/probe"
	grep -q 'ping -n' "${BATS_TEST_TMPDIR}/probe"
	! grep -q 9100 "${BATS_TEST_TMPDIR}/probe"
	! direct_reachable ipp://10.0.0.5:631/custom 10.0.0.5
	[ "$(host_of 'ipp://10.0.0.5:631/custom' '[]')" = 10.0.0.5 ]
}

@test "SNMP uptime must be numeric, including zero" {
	snmp_answered "${OID_UPTIME} 0"
	snmp_answered "${OID_UPTIME} 12345"
	! snmp_answered "${OID_UPTIME} No Such Object"
	! snmp_answered ""
}

@test "printer_state: an IP printer that stops answering SNMP is Offline, not a Problem" {
	fake snmpget <<EOF2
#!/bin/bash
echo "${OID_UPTIME} 12345"
EOF2
	scan_once socket://10.0.0.5 "$(advertised socket://10.0.0.5 10.0.0.5)"
	[ "${ONLINE} ${PROBLEM}" = "true false" ]

	# Switched off: no advert to say it is still there, so not "stuck".
	fake snmpget <<'EOF2'
#!/bin/bash
exit 1
EOF2
	scan_once socket://10.0.0.5 "$(advertised socket://10.0.0.5 10.0.0.5)"
	[ "${ONLINE} ${PROBLEM}" = "false false" ]
}

@test "supervisor_get never puts the token in curl's arguments (readable by any process)" {
	fake curl <<'EOF2'
#!/bin/bash
echo "$*" > "${BATS_TEST_TMPDIR}/argv"
for ((i = 1; i <= $#; i++)); do
	if [ "${!i}" = "-H" ]; then
		j=$((i + 1))
		case "${!j}" in @*) cat "${!j#@}" > "${BATS_TEST_TMPDIR}/header" ;; esac
	fi
done
echo '{"data":{"slug":"0f9301c3_airprint"}}'
EOF2
	SUPERVISOR_TOKEN=secret-token-123
	run supervisor_get /addons/self/info
	[ "${status}" -eq 0 ]
	[[ "${output}" == *"0f9301c3_airprint"* ]]
	! grep -q "secret-token-123" "${BATS_TEST_TMPDIR}/argv"
	grep -qx "Authorization: Bearer secret-token-123" "${BATS_TEST_TMPDIR}/header"
	grep -q "http://supervisor/addons/self/info" "${BATS_TEST_TMPDIR}/argv"
}

@test "supply_percent rejects unknown and invalid values" {
	eval "$(sed -n '/^supply_percent() {/,/^}/p' "${ADDON}/monitor.sh")"
	[ "$(supply_percent 60 100)" = 60 ]
	[ "$(supply_percent 0 100)" = 0 ]
	[ "$(supply_percent 100 100)" = 100 ]
	[ "$(supply_percent -2 100)" = null ]
	[ "$(supply_percent 110 100)" = null ]
	[ "$(supply_percent 5 0)" = null ]
	[ "$(supply_percent unknown 100)" = null ]
}

@test "error_reasons rejects invalid SNMP response" {
	fake snmpget <<'EOF2'
#!/bin/bash
echo 'No Such Object available'
EOF2
	run error_reasons 10.0.0.5
	[ -z "${output}" ]
}
