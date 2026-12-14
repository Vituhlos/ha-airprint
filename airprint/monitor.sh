#!/usr/bin/env bash
set -uo pipefail

QUEUES=/tmp/airprint-queues
STATUS=/srv/status.json

# Print jobs are counted every TICK seconds, so a job for a switched-off printer
# shows up fast (an automation can switch it on). The full scan - mDNS discovery,
# SNMP, driver matching - is slower and runs every SCAN_EVERY ticks.
TICK=15
SCAN_EVERY=4

# SNMP objects read in one request per printer.
OID_UPTIME=.1.3.6.1.2.1.1.3.0
OID_SUPPLY=.1.3.6.1.2.1.43.11.1.1.6.1.1
OID_CAPACITY=.1.3.6.1.2.1.43.11.1.1.8.1.1
OID_LEVEL=.1.3.6.1.2.1.43.11.1.1.9.1.1
OID_PAGES=.1.3.6.1.2.1.43.10.2.1.4.1.1

# shellcheck source=match.sh
. /match.sh

# Notifications are sent by the integration now: the add-on holds no Home
# Assistant API access. The list of those it sent is no longer needed.
rm -f /data/airprint-notified

# Logged once per add-on start, not every scan.
declare -A LOGGED=()

log_once() {
	local key=$1
	shift
	[ -n "${LOGGED[${key}]:-}" ] && return 0
	LOGGED["${key}"]=1
	echo "[airprint] $*"
}

PRINTERS="[]"
DISCOVERED="[]"
SLUG=""

# Last address seen per device. A sleeping printer sometimes misses an mDNS
# browse; it still answers SNMP at its last address, so it stays Online.
declare -A KNOWN_HOSTS=()

# Devices that answered SNMP since the add-on started. Only for these is
# silence evidence of a problem: a printer without SNMP never answers at all.
declare -A SNMP_SEEN=()

# GET from the Supervisor API. The token goes to curl through a file
# descriptor, never as an argument: any process can read another's arguments
# (/proc/<pid>/cmdline), including the print filters, which run as lp and
# parse jobs from anyone on the network.
supervisor_get() {
	curl -sS -m 10 -H @<(printf 'Authorization: Bearer %s\n' "${SUPERVISOR_TOKEN}") \
		"http://supervisor$1" 2>/dev/null
}

# All status objects in one request. -On prints "OID value" per line, so an
# object the printer lacks is just missing (SNMPv1 retries without it).
snmp_status() {
	snmpget -v1 -c public -t 2 -r 0 -Oqn "$1" \
		"${OID_UPTIME}" "${OID_SUPPLY}" "${OID_CAPACITY}" "${OID_LEVEL}" "${OID_PAGES}" 2>/dev/null
}

# Only known, bounded numeric values are percentages. Printer MIB uses
# negative sentinel values for unknown/unavailable supply levels.
supply_percent() {
	local level=$1 capacity=$2
	if [[ "$level" =~ ^(0|[1-9][0-9]{0,8})$ && "$capacity" =~ ^[1-9][0-9]{0,8}$ ]] &&
		(( level <= capacity )); then
		printf '%s\n' "$((level * 100 / capacity))"
	else
		printf 'null\n'
	fi
}

error_reasons() {
	local hex
	hex=$(snmpget -v1 -c public -t 2 -r 0 -Oqvx "$1" 1.3.6.1.2.1.25.3.5.1.2.1 2>/dev/null) || return 0
	hex=$(printf '%s' "${hex}" | tr -d '[:space:]"')
	[[ "${hex}" =~ ^([0-9A-Fa-f]{2})+$ ]] || return 0

	local bits=$((16#${hex:0:2}))
	local reasons=()

	((bits & 0x80)) && reasons+=("Paper low")
	((bits & 0x40)) && reasons+=("Out of paper")
	((bits & 0x20)) && reasons+=("Toner low")
	((bits & 0x10)) && reasons+=("Out of toner")
	((bits & 0x08)) && reasons+=("Door open")
	((bits & 0x04)) && reasons+=("Paper jam")
	((bits & 0x02)) && reasons+=("Offline")
	((bits & 0x01)) && reasons+=("Needs attention")

	printf '%s\n' "${reasons[@]}"
}

# Waiting jobs per queue, as JSON: {"Drucker_B_ro": 1}. One lpstat for all queues.
job_counts() {
	lpstat -o 2>/dev/null |
		awk '{ sub(/-[0-9]+$/, "", $1); n[$1]++ } END { for (q in n) print q "\t" n[q] }' |
		jq -Rn '[inputs | split("\t") | {(.[0]): (.[1] | tonumber)}] | add // {}'
}

# The printer's address. discover.sh already resolved every dnssd printer, so
# only a socket:// printer (entered as an IP) is parsed here.
host_of() {
	local device=$1 found=$2
	case "${device}" in
	dnssd://*)
		printf '%s' "${found}" | jq -r --arg d "${device}" '.[] | select(.device == $d) | .address' | head -1
		;;
	socket://*) socket_host "${device}" ;;
	esac
}

# advertised DEVICE HOST -> true if the printer is known to be on the network.
# A Bonjour printer is when discovery found it (HOST is set). A printer added by
# IP has no advert: until it answers SNMP nothing says it is off, but once it
# has, silence means it was switched off, not that it is stuck.
advertised() {
	case "$1" in
	socket://*) [ -z "${SNMP_SEEN["$1"]:-}" ] && echo true || echo false ;;
	*) [ -n "$2" ] && echo true || echo false ;;
	esac
}

# printer_state DEVICE ADVERTISED ANSWERED -> sets ONLINE and PROBLEM.
# ANSWERED is true when SNMP sysUpTime answered this scan.
printer_state() {
	local device=$1 advertised=$2 answered=$3
	if [ "${answered}" = "true" ]; then
		SNMP_SEEN["${device}"]=1
		ONLINE=true
		PROBLEM=false
	elif [ "${advertised}" = "true" ] && [ -n "${SNMP_SEEN["${device}"]:-}" ]; then
		# Answered SNMP before, still on the network, silent now: stuck or
		# showing an error.
		ONLINE=true
		PROBLEM=true
	elif [ "${advertised}" = "true" ]; then
		# No SNMP agent (or it is off): the advert is all we know.
		ONLINE=true
		PROBLEM=false
	else
		ONLINE=false
		PROBLEM=false
	fi
}

scan() {
	local found configured="" jobs_by_queue
	local QUEUE DEVICE LABEL LOCATION DRIVER MATCH URI HOST ADVERTISED SNMP ANSWERED ONLINE PROBLEM JOBS MODEL
	local TONER SUPPLY SUPPLIES PAGES REASONS LEVEL CAPACITY COUNT ROW SERVICE

	found=$(/discover.sh)
	jobs_by_queue=$(job_counts)
	PRINTERS="[]"

	: > "${QUEUES}.next"

	while IFS="${SEP}" read -r QUEUE DEVICE LABEL LOCATION DRIVER; do
		[ -n "${QUEUE}" ] || continue
		configured="${configured} ${DEVICE}"
		LOCATION=${LOCATION:-}
		DRIVER=${DRIVER:-}

		# The one place queues are created: at start (run.sh only lists the
		# printers) and whenever a printer that had no driver gets one.
		if [ -z "${DRIVER}" ]; then
			IFS="${SEP}" read -r MATCH URI < <(match "${found}" "${DEVICE}" "${QUEUE}")
			if [ -z "${MATCH}" ]; then
				log_once "nodriver_${QUEUE}" "${LABEL}: no driver matched yet - will keep trying"
			elif /queue.sh "${QUEUE}" "${URI}" "${LABEL}" "${LOCATION}" "${MATCH}"; then
				echo "[airprint] ${LABEL}: driver ${MATCH} -> queue created (${URI})"
				DRIVER=${MATCH}
			else
				log_once "noqueue_${QUEUE}" "${LABEL}: could not create the print queue - will keep trying"
			fi
		fi

		row "${QUEUE}" "${DEVICE}" "${LABEL}" "${LOCATION}" "${DRIVER}" >> "${QUEUES}.next"

		HOST=$(host_of "${DEVICE}" "${found}")
		ADVERTISED=$(advertised "${DEVICE}" "${HOST}")
		if [ -n "${HOST}" ]; then
			KNOWN_HOSTS["${DEVICE}"]=${HOST}
		else
			HOST=${KNOWN_HOSTS["${DEVICE}"]:-}
		fi

		SNMP=""
		[ -n "${HOST}" ] && SNMP=$(snmp_status "${HOST}")

		ANSWERED=false
		[ -n "$(snmp_value "${SNMP}" "${OID_UPTIME}")" ] && ANSWERED=true
		printer_state "${DEVICE}" "${ADVERTISED}" "${ANSWERED}"
		[ "${ONLINE}" = "true" ] || HOST=""

		JOBS=$(printf '%s' "${jobs_by_queue}" | jq --arg q "${QUEUE}" '.[$q] // 0')
		MODEL=$(printf '%s' "${found}" | jq -r --arg d "${DEVICE}" '.[] | select(.device == $d) | .name' | head -1)

		TONER=null
		SUPPLY=""
		SUPPLIES="[]"
		PAGES=null
		REASONS="[]"

		# Only a printer that answered: another SNMP read of one without an
		# agent would just wait out its timeout every scan.
		if [ "${ANSWERED}" = "true" ]; then
			SUPPLY=$(snmp_value "${SNMP}" "${OID_SUPPLY}")
			LEVEL=$(snmp_value "${SNMP}" "${OID_LEVEL}")
			CAPACITY=$(snmp_value "${SNMP}" "${OID_CAPACITY}")
			COUNT=$(snmp_value "${SNMP}" "${OID_PAGES}")

			TONER=$(supply_percent "${LEVEL}" "${CAPACITY}")
			[ -n "${COUNT}" ] && [ "${COUNT}" -ge 0 ] 2>/dev/null && PAGES=${COUNT}

			REASONS=$(error_reasons "${HOST}" | jq -Rc '[., inputs] | map(select(length > 0))' 2>/dev/null || echo '[]')
			[ -n "${REASONS}" ] || REASONS="[]"
		fi

		if [ "${ONLINE}" = "true" ] && [ -n "${HOST}" ]; then
			SUPPLIES=$(timeout 10 python3 /supplies.py "${HOST}" "${MODEL:-${DEVICE}}" "${ANSWERED}" 2>/dev/null) || SUPPLIES="[]"
			printf '%s' "${SUPPLIES}" | jq -e 'type == "array"' >/dev/null 2>&1 || SUPPLIES="[]"
			# Preserve the legacy toner sensor when the Brother fallback has a value.
			if [ "${TONER}" = null ]; then
				TONER=$(printf '%s' "${SUPPLIES}" | jq -c '[.[] | select(.source == "brother_private_snmp") | .level][0] // null')
			fi
		fi

		PRINTERS=$(printf '%s' "${PRINTERS}" | jq -c \
			--arg id "${QUEUE}" --arg device "${DEVICE}" --arg name "${LABEL}" --arg host "${HOST}" \
			--arg model "${MODEL}" --arg supply "${SUPPLY}" --arg driver "${DRIVER}" \
			--argjson online "${ONLINE}" --argjson problem "${PROBLEM}" --argjson jobs "${JOBS}" \
			--argjson toner "${TONER}" --argjson supplies "${SUPPLIES}" --argjson pages "${PAGES}" --argjson reasons "${REASONS}" \
			'. + [{id:$id, device:$device, name:$name, model:$model, driver:$driver, host:$host, online:$online, problem:$problem, jobs:$jobs, toner:$toner, supply:$supply, supplies:$supplies, pages:$pages, reasons:$reasons}]')
	done < "${QUEUES}"

	mv "${QUEUES}.next" "${QUEUES}"

	DISCOVERED="[]"

	while read -r ROW; do
		[ -n "${ROW}" ] || continue
		DEVICE=$(printf '%s' "${ROW}" | jq -r '.device')

		case " ${configured} " in
		*" ${DEVICE} "*) continue ;;
		esac

		# Same Bonjour name as a configured printer, another service type: the
		# same printer. While it switches off, its _pdl-datastream advert goes
		# first and the _ipp one lingers, which looked like a new IPP-only printer.
		SERVICE=${DEVICE#dnssd://}
		SERVICE=${SERVICE%%._*}
		case " ${configured} " in
		*"dnssd://${SERVICE}._"*) continue ;;
		esac

		DISCOVERED=$(printf '%s' "${DISCOVERED}" | jq -c --argjson found "${ROW}" '. + [$found]')
	done < <(printf '%s' "${found}" | jq -c '.[]')

	# The slug never changes while the add-on runs.
	[ -n "${SLUG}" ] || SLUG=$(supervisor_get /addons/self/info | jq -r '.data.slug // ""')
}

# Between scans only the job counts change.
refresh_jobs() {
	PRINTERS=$(printf '%s' "${PRINTERS}" | jq -c --argjson jobs "$(job_counts)" 'map(.jobs = ($jobs[.id] // 0))')
}

# Written only when something changed: most ticks change nothing, and this is
# the add-on's disk. A failed jq must not replace the feed with an empty file.
write_status() {
	local status
	status=$(jq -nc --argjson printers "${PRINTERS}" --argjson discovered "${DISCOVERED}" --arg slug "${SLUG}" \
		'{printers:$printers, discovered:$discovered, slug:$slug}') || return 0
	[ "${status}" = "$(cat "${STATUS}" 2>/dev/null)" ] && return 0
	printf '%s\n' "${status}" > "${STATUS}.tmp"
	mv "${STATUS}.tmp" "${STATUS}"
}

TICKS=0
while true; do
	if [ $((TICKS % SCAN_EVERY)) -eq 0 ]; then
		scan
	else
		refresh_jobs
	fi
	write_status
	TICKS=$((TICKS + 1))
	sleep "${TICK}"
done
