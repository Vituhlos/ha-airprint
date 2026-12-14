"""Bounded, read-only supply diagnostics.

SNMP table approach adapted from Swegu/ha-airprint (da8eb38c, MIT).
Canon MG3000 Remote UI parsing is a PBAS addition.
"""
import http.client
import ipaddress
import json
import re
import subprocess
import sys

OID = "1.3.6.1.2.1.43.11.1.1"
TYPES = {3: "toner", 4: "waste_toner", 5: "ink", 6: "ink_cartridge",
         7: "ink_ribbon", 8: "waste_ink", 9: "drum", 10: "developer",
         15: "fuser", 20: "transfer_unit", 21: "ink_tank"}
MAX_BODY = 65536


def percent(level, capacity):
    try:
        level, capacity = int(level), int(capacity)
    except (ValueError, TypeError):
        return None
    return level * 100 // capacity if 0 <= level <= capacity and capacity > 0 else None


def parse_snmp(raw):
    entries = {}
    for line in raw.splitlines():
        match = re.fullmatch(r"\.?" + re.escape(OID) + r"\.(5|6|8|9)\.(\d+)\.(\d+)\s+(.+)", line.strip())
        if not match:
            continue
        column, device, index, value = match.groups()
        entries.setdefault((int(device), int(index)), {})[column] = value.strip().strip('"')
    result = []
    for (device, index), row in sorted(entries.items()):
        if "6" not in row and "9" not in row:
            continue
        kind = row.get("5", "")
        result.append(dict(id=f"snmp_{device}_{index}",
                           name=row.get("6") or f"Supply {index}",
                           type=TYPES.get(int(kind), "supply") if kind.isdecimal() else "supply",
                           level=percent(row.get("9"), row.get("8")), source="snmp"))
    return result


def parse_canon(raw):
    if not re.search(r"\bvar\s+inktank\s*=\s*\[\s*\]", raw):
        return []
    kinds = {"6": ("color", "Color ink"), "7": ("black", "Black ink")}
    result = {}
    duplicates = set()
    for code, level, state in re.findall(
            r"\binktank\[\d+\]\s*=\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]", raw):
        if code not in kinds:
            continue
        key, name = kinds[code]
        if key in result:
            duplicates.add(key)
        result[key] = dict(id=f"canon_{key}", name=name, type="ink_cartridge",
                           level=100 - 10 * int(level) if int(level) <= 10 and state in {"0", "1", "2"} else None,
                           source="canon_http")
    return [result[key] for key in ("black", "color") if key in result and key not in duplicates]


def collect(host, model, snmp_ok):
    # Numeric IPv4 only: never follow redirects or arbitrary URLs from a printer.
    try:
        address = str(ipaddress.IPv4Address(host))
    except ValueError:
        return []
    if re.search(r"\bMG30(?:00|50)\b", model, re.I):
        conn = http.client.HTTPConnection(address, 80, timeout=3)
        try:
            conn.request("GET", "/JS_MDL/model.js", headers={"Cache-Control": "no-cache"})
            response = conn.getresponse()
            if response.status == 200:
                data = response.read(MAX_BODY + 1)
                if len(data) <= MAX_BODY:
                    supplies = parse_canon(data.decode("utf-8", errors="replace"))
                    if len(supplies) == 2:
                        return supplies
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
    if not snmp_ok:
        return []
    try:
        response = subprocess.run(
            ["snmpwalk", "-v1", "-c", "public", "-t", "1", "-r", "0", "-Onq", address, OID],
            capture_output=True, text=True, timeout=5, check=False)
        return parse_snmp(response.stdout[:MAX_BODY])
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return []


if __name__ == "__main__":
    print(json.dumps(collect(sys.argv[1], sys.argv[2], sys.argv[3] == "true")))
