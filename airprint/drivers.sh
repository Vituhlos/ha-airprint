#!/usr/bin/env bash
set -uo pipefail

# Overridable for the tests only.
OPTIONS=${AIRPRINT_TEST_OPTIONS:-/data/options.json}
DRIVERS=${AIRPRINT_TEST_DRIVERS:-/share/airprint/drivers}
WORK=${AIRPRINT_TEST_WORK:-/tmp/airprint-drivers}
DOWNLOADED="${DRIVERS}/.downloaded"

mkdir -p "${DRIVERS}" "${WORK}"
touch "${DOWNLOADED}"

# Fields between jq and read: never tabs, an empty SHA-256 would collapse.
SEP=$'\x1f'

# matches FILE SHA256 -> true when no SHA-256 is set, or the file has it.
matches() {
	[ -z "$2" ] && return 0
	[ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ]
}

WANTED=""

while IFS="${SEP}" read -r url sha256; do
	[ -n "${url}" ] || continue

	path="${url%%[?#]*}"
	name="${path##*/}"

	# The file is named after the link, so the link must end in a file name.
	# Nothing starting with "." either: that would hide it (or overwrite
	# .downloaded). The integration's form checks this too.
	case "${name}" in
	"" | .*)
		echo "[airprint] ignoring driver link ${url}: it must end in the driver's file name"
		continue
		;;
	esac

	file="${DRIVERS}/${name}"
	WANTED="${WANTED}${name}"$'\n'

	if [ -f "${file}" ]; then
		matches "${file}" "${sha256}" && continue
		# Downloaded before the SHA-256 was set or changed: fetch it again.
		echo "[airprint] ${name} does not match its SHA-256, downloading it again"
		rm -f "${file}" "${WORK}/${name}.extracted"
	fi

	# Installed as root, so an https link must not be redirected to http.
	# Plain http links still work (saved before the form required https).
	redirect=(--proto-redir "=https")
	case "${url}" in
	http://*)
		echo "[airprint] warning: ${name} is downloaded over plain http; change the printer's Driver file URL to an https link"
		redirect=()
		;;
	esac

	echo "[airprint] downloading driver ${name}"
	if ! curl -fsSL "${redirect[@]}" -o "${file}.part" "${url}"; then
		echo "[airprint] could not download ${url}"
		rm -f "${file}.part"
		continue
	fi
	if ! matches "${file}.part" "${sha256}"; then
		echo "[airprint] ${name} does not match the SHA-256 set for it; not installed"
		rm -f "${file}.part"
		continue
	fi
	mv "${file}.part" "${file}"
done < <(jq -r --arg sep "${SEP}" '
	[(.printers // [])[] | select((.driver // "") != "")]
	| group_by(.driver)
	| map(.[0].driver + $sep + ([.[].driver_sha256 // "" | select(. != "")] | first // ""))
	| .[]' "${OPTIONS}")

while read -r stale; do
	[ -n "${stale}" ] || continue
	printf '%s' "${WANTED}" | grep -qxF "${stale}" && continue
	echo "[airprint] removing driver ${stale}, no longer listed"
	rm -f "${DRIVERS}/${stale}" "${WORK}/${stale}.extracted"
done < "${DOWNLOADED}"

printf '%s' "${WANTED}" > "${DOWNLOADED}"

# Inspect actual package metadata rather than relying on vendor filenames.
can_install_arch() {
	local native=$1 package=$2
	case "$package" in
	all) return 0 ;;
	"") return 1 ;;
	esac
	[ "$native" = "$package" ] && return 0
	[ "$native" = amd64 ] && [ "$package" = i386 ] &&
		dpkg --print-foreign-architectures | grep -qxF i386
}

install_deb() {
	local arch native
	arch=$(dpkg-deb -f "$1" Architecture 2>/dev/null) || {
		echo "[airprint] ignoring invalid Debian package ${1##*/}"
		return 0
	}
	native=$(dpkg --print-architecture)
	if ! can_install_arch "$native" "$arch"; then
		echo "[airprint] skipping ${1##*/}: unsupported architecture $arch on $native"
		return 0
	fi
	echo "[airprint] installing ${1##*/}"
	dpkg -i "$1" >/dev/null 2>&1 || {
		echo "[airprint] ${1##*/} needs extra packages, fetching them"
		apt-get update -qq >/dev/null 2>&1
		apt-get -y -qq -f install >/dev/null 2>&1 || echo "[airprint] could not install ${1##*/}"
	}
}

shopt -s nullglob

for archive in "${DRIVERS}"/*.tar.gz "${DRIVERS}"/*.tgz; do
	name=${archive##*/}
	stamp="${WORK}/${name}.extracted"
	if [ ! -f "${stamp}" ]; then
		echo "[airprint] unpacking ${name}"
		rm -rf "${WORK}/${name}.d"
		mkdir -p "${WORK}/${name}.d"
		tar xzf "${archive}" -C "${WORK}/${name}.d" 2>/dev/null || {
			echo "[airprint] could not unpack ${name}"
			continue
		}
		touch "${stamp}"
	fi

	while read -r deb; do
		install_deb "${deb}"
	done < <(find "${WORK}/${name}.d" -name "*.deb" | sort)
done

for package in "${DRIVERS}"/*.deb; do
	install_deb "${package}"
done

for ppd in "${DRIVERS}"/*.ppd "${DRIVERS}"/*.ppd.gz; do
	echo "[airprint] adding ${ppd##*/}"
	install -m 0644 "${ppd}" /usr/share/cups/model/
done

shopt -u nullglob
