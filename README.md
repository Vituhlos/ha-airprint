> **Development candidate — not a released or production-tested PBAS version.**

<img src="https://raw.githubusercontent.com/Vituhlos/ha-airprint/main/custom_components/airprint/brand/icon.png" width="96" alt="">

# AirPrint for Home Assistant

[![Release](https://img.shields.io/github/v/release/Vituhlos/ha-airprint)](https://github.com/Vituhlos/ha-airprint/releases)
[![HACS](https://img.shields.io/badge/HACS-Custom-orange)](https://hacs.xyz/docs/faq/custom_repositories)
[![CI](https://github.com/Vituhlos/ha-airprint/actions/workflows/ci.yml/badge.svg)](https://github.com/Vituhlos/ha-airprint/actions/workflows/ci.yml)

Share any network printer as an AirPrint printer, from Home Assistant.

---

> This is a fork of [aaronfagan/ha-airprint](https://github.com/aaronfagan/ha-airprint). It adds:
>
> - **Driverless printing** (IPP Everywhere) for printers no bundled driver matches — [Driverless printing](#driverless-printing)
> - **Printers that are switched off** most of the time: jobs wait 20 minutes, and the Queue sensor sees a job within ~30 s, so an automation can switch the printer on — [Does my printer need this?](#does-my-printer-need-this)
> - **Printing over a VPN** — [Printing over a VPN](#printing-over-a-vpn)
> - **Hardening:** printer control needs authentication, nothing probes the printer's print port, and the add-on restarts itself when a service it depends on stops — [Security](#security)

Home Assistant becomes the print server: it advertises your printer over AirPrint, runs the printer's driver, and gives you sensors for toner, page count and whether the thing is out of paper.

It works with printers that have **no AirPrint support at all** — including host-based printers that speak no IPP, no PostScript and no PCL, and cannot otherwise be printed to from a phone or tablet.

## Does my printer need this?

If your printer already does AirPrint, you don't need this — print to it directly.

If it doesn't, and you have been keeping a computer switched on so that everyone can print, this replaces it. Any printer reachable on your network over **port 9100 (socket) or 515 (LPD)** will work.

It also helps with an AirPrint printer that is **switched off** most of the time (on a smart plug, say). Home Assistant keeps the print queue, so the printer shows in the print dialogue anyway, and a job waits (up to 20 minutes) until the printer is back. An automation can switch the printer on as soon as a job arrives — see [Switch the printer on when a job arrives](#switch-the-printer-on-when-a-job-arrives).

## Which printers work

Any printer on your network, from any brand, in one of three ways — tried in this order:

| Your printer | What happens | Examples |
| --- | --- | --- |
| A **free driver** matches it | Set up automatically | Most HP (hpcups), Brother lasers (brlaser), Samsung (splix), Epson and Canon inkjets (Gutenprint), many Kyocera, Ricoh, Xerox (OpenPrinting PPDs) |
| It speaks **AirPrint / IPP Everywhere** | Set up **driverless** automatically | Almost every printer sold since about 2014, including models with no Linux driver (HP Laser MFP 13x) |
| Only a **vendor driver** drives it | You give a link to the driver once | Host-based Canon lasers (UFR II) — see [Drivers](#drivers) |

Not supported:

- **USB-only printers.** The add-on prints over the network; a printer plugged into the Home Assistant machine is not used.
- **Toner, page count and the reason behind a problem** need SNMP. A printer without it still prints and reports its queue; it reads **Online** while it is on the network (its Bonjour advert) and **Health** stays `OK`, because there is nothing to tell a problem from.

## Install

Two pieces: an **add-on** (the print server) and an **integration** (the setup screens and the sensors).

**1. Add-on** — Settings → Apps (or Add-ons) → store → ⋮ → **Repositories** → add:

```
https://github.com/Vituhlos/ha-airprint
```

Install **AirPrint** and start it. A prebuilt image is pulled — `amd64` and `aarch64`, nothing is compiled on your machine.

Turn on **Watchdog** on the add-on's page, so Home Assistant restarts it if its print server stops.

**2. Integration** — on Home Assistant 2026.11 or newer: Settings → **Marketplace** → **Add from link** → enter `Vituhlos/ha-airprint` (the Marketplace asks you to connect GitHub the first time), open **AirPrint** and select **Install**. On older versions, add the repository to [HACS](https://hacs.xyz) as an Integration, install **AirPrint**, then restart Home Assistant. (Or copy `custom_components/airprint` into your `config` folder and restart.)

**3. Add your printer** — Home Assistant finds the add-on by itself and shows an **AirPrint** card under Settings → Devices & Services. Click **Add**. Your printer is already filled in:

| Field | |
| --- | --- |
| **Printer** | The printer found on your network. For a printer that does not announce itself with Bonjour, its IP address (e.g. `192.168.1.50`). |
| **Name** | Pre-filled with the printer's make and model. This is the name shown in the print dialogue. Clear it to go back to the make and model. |
| **Location** | Optional. Shown under the name when printing. |
| **Icon** | Optional. One of 🖨️ 📠 📄 📁 ☁️ 🏢 🏠, shown in front of the name — see [Icons](#icons). |

If the Marketplace opens the AirPrint setup straight after installing, it asks for the add-on's address first: keep `127.0.0.1` and port `8099`. Your printer is offered next.

There is no IP address to type. The printer is found on the network, and stays found even if its address changes — see [How it finds your printer](#how-it-finds-your-printer).

If your printer is not found (it does not announce itself with Bonjour), the form asks for its **IP address** instead — see [Printers added by IP address](#printers-added-by-ip-address).

If no driver is available for your printer, you are asked for one here — see [Drivers](#drivers).

That's it. The printer now appears in the print dialogue on any device that speaks AirPrint.

## Sensors

Each printer becomes a device in Home Assistant:

| Entity | What it tells you |
| --- | --- |
| **Status** | `Ready`, `Printing`, `Out of paper`, `Paper jam`, `Toner low`, `Door open`, `Not accepting jobs`, `Offline`, `No driver` |
| **Health** | `OK` / `Problem` — the one to alert on |
| **Online** | Whether the printer answers on the network (SNMP), or for a printer without SNMP, whether it is advertising itself |
| **Queue** | Jobs waiting |
| **Toner** | Percentage remaining, with the cartridge name |
| **Printed** | The printer's lifetime page counter |

Toner, page count and the *reason* behind a problem come from **SNMP** (the standard Printer MIB). Printers that don't expose it don't get those sensors; everything else still works.

You also get a notification when a printer is refusing jobs with work queued behind it — *"Out of paper"* — and when a printer turns up on the network that isn't set up yet (once; dismiss it and it stays dismissed). A printer with no driver, which cannot print, raises a **repair** under Settings → System → Repairs; select **Fix** on it to add one.

## How to

The entity IDs below follow your printer's name (a printer called **HP Laser** has `sensor.hp_laser_toner`); replace `my_printer` with yours.

### Add another printer

Settings → Devices & services → **AirPrint** → **Add a printer**. Pick it from the printers found on your network and fill in the [fields](#install). The add-on restarts to set it up, which pauses printing for a few seconds.

### Change a printer's name, location, icon or driver

Settings → Devices & services → **AirPrint** → the gear icon ⚙️ in the printer's row (**Edit printer**). Saving restarts the add-on. After a rename, phones may list the printer under its old name for up to an hour: they keep Bonjour names that long.

### Remove a printer

Settings → Devices & services → **AirPrint** → the printer's **⋮** → **Delete**. The add-on restarts without its print queue.

### See what the add-on did

Settings → Apps → **AirPrint** → **Log**. Its own lines start with `[airprint]`: the driver it matched, the queue it created, drivers it downloaded, and why a printer has no queue yet.

### Get told when the printer needs attention

**Health** turns on (`Problem`) when the printer is out of paper, jammed, has its door open, has no driver or stops answering. Its `reason` attribute says which:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.my_printer_health
    to: "on"
    for:
      minutes: 2
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: Printer needs attention
      message: "{{ state_attr('binary_sensor.my_printer_health', 'reason') }}"
```

And to put toner on the shopping list before it runs out:

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.my_printer_toner
    below: 10
actions:
  - action: todo.add_item
    target:
      entity_id: todo.shopping_list
    data:
      item: Toner for the printer
```

### Switch the printer on when a job arrives

For a printer on a smart plug, the **Queue** sensor sees a new job within about 30 seconds:

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.my_printer_queue
    above: 0
conditions:
  - condition: state
    entity_id: switch.printer_plug
    state: "off"
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.printer_plug
```

With a **button presser** instead of a plug (a SwitchBot Bot or fingerbot pressing the printer's power button), every press toggles the printer. Check the printer's **Online** sensor rather than the switch, press only while it reads off, and don't press again for a few minutes while the printer starts up — a second press switches it straight back off. To switch it off again, wait until **Queue** has been `0` for a while.

### Update

The add-on and the integration are released together under one version, so update both: Settings → Apps → **AirPrint** → **Update**, then update the **AirPrint** integration (Settings → Updates, or the Marketplace / HACS) and restart Home Assistant.

### Uninstall

Delete the **AirPrint** integration (Settings → Devices & services), then uninstall the add-on (Settings → Apps → **AirPrint** → **Uninstall**). Downloaded drivers stay in `/share/airprint/drivers`; delete the folder if you don't need them.

## Drivers

Most printers need nothing here.

The free driver set is bundled — over 11,000 drivers (Gutenprint, brlaser, foomatic, the OpenPrinting PPDs) — and the right one is **matched to your printer automatically** from its device ID. If the add-on's log shows a driver and a queue, you're done.

**If your printer needs a driver from its manufacturer**, supply it yourself — vendor drivers are proprietary and cannot be shipped with the add-on. Two ways:

**Give Home Assistant a link to it.** If no driver is matched when you add the printer, you are asked for one. Paste a link and it is downloaded, cached and installed — it belongs to that printer. To add, change or remove it later: Settings → Devices & services → AirPrint → the gear icon ⚙️ in the printer's row → **Driver file URL** (and **Driver SHA-256**).

Skip it and the printer is still added, but its **Status** reads `No driver` and Home Assistant raises a repair until you supply one. Select **Fix** on the repair (Settings → System → Repairs) and paste the link there.

A `.deb`, a `.ppd` or a vendor `.tar.gz` all work — for a tarball, the packages inside that match your architecture are found and installed. Change the link and the old file is cleaned up.

The link must be **https** (the driver is installed with full rights, so it must not be swapped on the way) and end in the file's name: `.deb`, `.ppd`, `.ppd.gz`, `.tar.gz` or `.tgz`. Any such link works, so **host the driver yourself** if you can. Vendor links are usually version-pinned and break when the vendor ships an update. (A plain `http` link saved before this check keeps working; the add-on's log warns about it.)

**Driver SHA-256** (optional, next to the link) pins the exact file. https stops the file being swapped on the way; this also stops a changed file on the server being installed. Get it with `sha256sum <file>` on the file you checked. A download that does not match is not installed, and the log says so:

```
[airprint] linux-UFRII-drv-v630-m17n-10.tar.gz does not match the SHA-256 set for it; not installed
```

When you replace the file, set the new SHA-256 too. Leave it empty to skip the check. The add-on must be up to date to check it; the form says so if it is not.

**Or drop the file in.** Put a `.deb`, `.ppd` or `.tar.gz` into `/share/airprint/drivers` (Home Assistant's *share* folder, reachable with the Samba or File Editor add-on). It is installed on start.

If nothing matches your printer, the add-on says so in its log and skips it, rather than setting up a queue that cannot print.

### Driverless printing

If no bundled driver matches but the printer speaks IPP raster (it advertises `URF` or `image/pwg-raster` over Bonjour, as every AirPrint printer does), the add-on sets the queue up **driverless** (IPP Everywhere). You need no driver file. The log shows:

```
[airprint] 🖨️ HP Laser MFP 131 133 135-138: driver everywhere -> queue created (dnssd://HP%20Laser%20MFP%20131%20133%20135-138._ipp._tcp.local/)
```

This covers printers whose vendor driver cannot be installed here, such as the HP Laser MFP 13x: HPLIP does not support it and HP's Samsung-based ULD package has no `.deb`.

The driverless driver is built by asking the printer itself, so **the printer must be on once** when you add it. The add-on then keeps that driver in its config folder (`/addon_configs/<slug>/driverless/`) and rebuilds the queue from it after a restart, even if the printer is off by then. Jobs wait in the queue until the printer is back.

A printer that a bundled driver matches keeps that driver; driverless is only the fallback.

<details>
<summary><b>Example: a host-based Canon laser</b></summary>

<br>

Canon's imageCLASS / i-SENSYS lasers are host-based, and no free driver drives them. Canon publishes one Linux driver covering the whole family — a single package holds **429 PPDs**, with an arm64 build too.

1. Open Canon's [UFR II/UFRII LT Printer Driver for Linux](https://asia.canon/en/support/0100924010) page and copy the download link for the `.tar.gz`.
2. Paste it into the printer's **Driver file URL** field when Home Assistant asks for a driver (or select **Fix** on the repair).
3. The add-on restarts and installs it. Its log shows what it installed and the driver it matched:

```
[airprint] downloading driver linux-UFRII-drv-v630-m17n-10.tar.gz
[airprint] installing cnrdrvcups-ufr2-uk_6.30-1.10_amd64.deb
[airprint] 🖨️ Canon MF4800 Series: driver CNRCUPSMF4800ZK.ppd -> queue created (dnssd://Canon\032MF4800\032Series._pdl-datastream._tcp.local/)
```

The PPD for the MF4800 series is `CNRCUPSMF4800ZK.ppd` — **`CNR`**, not the `CNCUPS…` most guides (and some of Canon's own documentation) will tell you.

</details>

## How it finds your printer

The print queue holds the printer's Bonjour name, not its IP address:

```
dnssd://PRINTER._pdl-datastream._tcp.local/
```

A driverless queue prints over IPP instead, with the same kind of name: `dnssd://PRINTER._ipp._tcp.local/`.

CUPS resolves it to an address **at the moment you print** — the same *"Looking for printer…"* step a laptop does. The printer's IP can change and it is simply found again: nothing to reconfigure, no address to keep in sync.

If it cannot be found, the printer reports **Offline** and the job waits in the queue, retried for up to 20 minutes, so a printer switched on in the meantime still prints it.

### Printers added by IP address

A printer that does not announce itself with Bonjour is added by its IP address. The add-on then reads its model over **SNMP** and matches a driver from that, just as it does from the Bonjour advert; failing that, it sets the printer up **driverless** if it answers IPP (`ipp://<address>/ipp/print`, which every IPP Everywhere printer serves). So the printer needs SNMP or IPP switched on — most network printers have both on by default.

- **Give the printer a fixed address** (a DHCP reservation in your router). The queue holds the address you typed; if it changes, the printer reads **Offline** until you edit it.
- **The printer must be on when the add-on starts** (or switch it on later: the add-on keeps trying every minute). Its model is read from the printer itself. A driverless one is then kept, like any [driverless printer](#driverless-printing).
- **Online** follows SNMP: a printer that stops answering reads **Offline** (switched off), not **Problem**, because without an advert there is nothing to say it is still there. A printer with no SNMP at all reads **Online**.
- If neither works, its **Status** reads `No driver` and a repair asks for a driver link, as for any printer — see [Drivers](#drivers).

## Printing over a VPN

Away from home, through a VPN (WireGuard, say), the printer does not show up: phones find AirPrint printers with Bonjour, and VPNs do not carry it. Three steps make it work:

1. **Allow the VPN to print.** Add its subnet to the add-on's **Networks allowed to print** option (Settings → Apps → AirPrint → Configuration), e.g. `192.168.3.0/24`, and restart the add-on. Those addresses can print; the print server's admin pages stay limited to your home network.
2. **Open port 631 for it.** In your router's firewall, allow the VPN subnet to reach Home Assistant's address on **TCP 631**, nothing else.
3. **Add the printer to the phone once.** iOS takes a fixed AirPrint printer from a configuration profile, so it is there without Bonjour. Save this as `airprint.mobileconfig` with your Home Assistant's address and the printer's queue name (its name with anything but letters, digits, `-` and `_` turned into `_`; the add-on's log shows it), open it on the iPhone and install it under Settings → Profile Downloaded:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>PayloadType</key><string>Configuration</string>
  <key>PayloadVersion</key><integer>1</integer>
  <key>PayloadIdentifier</key><string>home-assistant.airprint</string>
  <key>PayloadUUID</key><string>2F0C9B44-6B63-4C1E-9D8A-3E2A61B7C501</string>
  <key>PayloadDisplayName</key><string>AirPrint over VPN</string>
  <key>PayloadContent</key>
  <array>
    <dict>
      <key>PayloadType</key><string>com.apple.airprint</string>
      <key>PayloadVersion</key><integer>1</integer>
      <key>PayloadIdentifier</key><string>home-assistant.airprint.printers</string>
      <key>PayloadUUID</key><string>7D1E4A52-0C3B-4F6E-A1B9-58C2D4E6F703</string>
      <key>AirPrint</key>
      <array>
        <dict>
          <key>IPAddress</key><string>192.168.1.100</string>
          <key>ResourcePath</key><string>printers/My_Printer</string>
          <key>Port</key><integer>631</integer>
          <key>ForceTLS</key><true/>
        </dict>
      </array>
    </dict>
  </array>
</dict>
</plist>
```

Keep **ForceTLS** on: without it iOS lists no printer from the profile when away ("No AirPrint Printers Found"), even though the print server is reachable. CUPS answers TLS on port 631 with its own certificate, so nothing else needs setting up. At home the printer may then be listed twice (from Bonjour and from the profile); both work.

## Security

- **Who can print:** your home network (the network Home Assistant is in), plus any network you list under **Networks allowed to print**. Nobody else.
- **What the add-on can reach:** it has no access to Home Assistant's API, so a flaw in the print drivers, which read jobs from anyone on your network, cannot reach the rest of your home. The integration sends the notifications.
- **Who can change the printer:** pausing it, making it reject jobs, cancelling other people's jobs, searching the network for printers and the admin pages need a signed-in administrator. Phones that may print can only print and manage their own jobs.
- **Nothing pokes the printer's print port.** Some printers (Canon MFPs especially) wake and beep whenever anything connects to port 9100. Status comes from SNMP and the printer is found from its Bonjour advert (or, added by IP, its model is read over SNMP), so only a real print job connects there.
- **Nothing is opened to the internet.** For printing away from home, use a VPN ([above](#printing-over-a-vpn)) and open only TCP 631 to Home Assistant in your firewall.
- **Self-healing:** if Avahi or the print server stops, the add-on stops too, and Home Assistant restarts it if **Watchdog** is on (the add-on's page; turn it on when you install). Its helpers (status feed, monitor) restart on their own, without interrupting printing.
- The image is scanned for vulnerabilities on every change and weekly. CUPS issues without a fix in Debian yet are tracked in [CLAUDE.md](CLAUDE.md#security-scanning). They need a PostScript or Foomatic queue and an attacker already on your network; a driverless queue is neither.

## Icons

**On iOS, a printer's "icon" is an emoji in its name.** The print picker shows the advertised name and ignores the icon image entirely. So pick an emoji in the **Icon** field and it is prefixed to the name — in the print dialogue and in Home Assistant, so the printer reads the same in both.

It is also a way to tell two printers apart when they share a name.

Desktop clients *do* fetch the icon image, and the add-on serves one automatically. Nothing to configure.

## Troubleshooting

- **The printer doesn't appear when I print.** Check the add-on's log: it should show a driver and a queue for your printer. If it says no driver matched, see [Drivers](#drivers).
- **Status reads `No driver`.** No bundled driver matches the printer. Select **Fix** on its repair (Settings → System → Repairs) and paste a link to the manufacturer's driver — see [Drivers](#drivers).
- **It appears, but jobs never print.** Check the **Status** sensor — out of paper, jammed and door-open are all reported there. Many printers refuse connections entirely when they are out of paper.
- **It never appears at all.** Home Assistant OS runs its own mDNS stack, and this add-on runs Avahi alongside it. It works, and it is [known to fail for some people](https://github.com/MaxWinterstein/homeassistant-addons/issues/508). That is the place to look.
- **The add-on stopped and stayed stopped.** Turn on **Watchdog** on the add-on's page: then Home Assistant restarts it when its print server or Avahi stops.
- **Home Assistant offers to set up an "IPP" integration.** That is Home Assistant discovering this add-on, which is now genuinely an IPP printer. Ignore the card.

## Notes

- **Multiple printers** — add as many as you like. Each becomes its own device.
- **CUPS 3.x** drops the classic driver model that proprietary vendor drivers rely on. The add-on is pinned to Debian bookworm (CUPS 2.4). Not urgent, but worth knowing.

## Additional Information
- Original project: [aaronfagan/ha-airprint](https://github.com/aaronfagan/ha-airprint)
- [Blog Article](https://www.aaronfagan.ca/blog/2026/airprint-for-home-assistant/)

## Licence

[MIT](LICENSE). Vendor drivers are downloaded from the vendor and covered by their own licences; none are redistributed here.

### PBAS advanced driver overrides (development candidate)
For a printer whose automatic driver or destination is incorrect, the app's
optional `driver_overrides` list maps an existing device identifier to an
exact CUPS model ID from `lpinfo -m` and an explicit print URI. This does
not change the Home Assistant device identity or queue name.

```yaml
driver_overrides:
  - device: 'dnssd://Example\032Printer._pdl-datastream._tcp.local/'
    ppd: example.ppd
    uri: socket://192.0.2.10:9100
```

These are illustrative values, not a working printer configuration.
The driver must already be installed. Invalid overrides do not fall back
to a different model. The printer's status is still derived from its
original identity; direct URI availability improvements are pending.
On AMD64, user-supplied i386 Debian vendor drivers can be installed when
their required dependencies are available. No proprietary Brother driver
is bundled, and ARM64 does not emulate i386.
