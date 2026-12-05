# TP-Link PoE Auto Recovery for Home Assistant

Home Assistant custom integration for the **PoE Auto Recovery** page of TP-Link
Easy Smart switches (tested on a **TL-SG108PE v3**, firmware
`1.0.0 Build 20200415 Rel.54962`).

It talks to the switch's own web CGI, the same pages the browser uses, so no
extra Python package is required — everything runs on the standard library.

## What you get

| Entity | What it does |
| --- | --- |
| **PoE Auto Recovery** (switch) | Global enable/disable, exactly the "Global Config" of the switch's web page. |
| **Port N PoE Auto Recovery** (switch) | Enable/disable recovery for a single PoE port. |
| **Port N PoE Recovery Reboots / Pings / Failures** (sensors) | The counters from the Port Config table. |

The switch is registered as a device with its description, hardware version,
firmware version and MAC address, so all entities land on one device card.

## Installation

### HACS

1. Add this repository as a HACS **custom repository** (category
   *Integration*).
2. Install **TP-Link PoE Auto Recovery** and restart Home Assistant.

### Manual

Copy `custom_components/tplink_poe_recovery` into
`<home-assistant-config>/custom_components/` and restart Home Assistant.

## Logo

The integration ships its own brand images in
`custom_components/tplink_poe_recovery/brand/` (icon, logo, @2x and dark
variants). Home Assistant serves these for the integration's icon and device
card — custom integrations with a `brand` folder take precedence over the
brand CDN. The files are self-made (a teal tile with `poe`, a `poe recovery`
wordmark), in the style of TP-Link's brand colour, deliberately **not** the
TP-Link trademark, so there are no licensing issues.

Entity icons stay MDI (`mdi:autorenew` for the global switch,
`mdi:power-plug` for the port switches); Home Assistant entity icons cannot be
image files.

## Configuration

Settings → Integrations → **Add Integration** → **TP-Link PoE Auto Recovery**,
then enter:

- **Host** — the switch's IP address (e.g. `192.0.2.10`)
- **Username / Password** — the login of the switch's web interface
- **Update interval** — how often the state is read (default 30 s)
- **Per-port switches / sensors** — create them or not

The integration reads the device's MAC address, so a second entry for the same
switch is rejected.

## Notes on per-port recovery

TP-Link only accepts *Enable* for a port that has a **Ping IP Address**
configured; a port without one stays disabled and the switch answers
"Enter a valid IP address.". The integration shows that as an error, and the
port's switches for such ports are best disabled in the entity registry.

When a port switch is toggled, the integration sends the port's current
Startup Delay, Interval, Failure Threshold and Break Time values along with the
new status, so those settings are never overwritten.

Enabling recovery on a port makes the switch power-cycle the PoE port when the
pinged device does not answer. Check the ping IP before enabling it from
Home Assistant.

## Known limitations

- Only the PoE Auto Recovery page is implemented (global + per-port status and
  counters). PoE power limits, port control and VLAN settings are out of scope.
- The switch closes idle connections without answering; every request is
  retried once.
- The switch's login binds the session to the client's IP address, not to a
  cookie. Sessions expire, and the integration re-logs in automatically. If the
  password itself is rejected, Home Assistant offers a re-authentication flow.

## Development notes

`client.py` is the whole device interface and has no Home Assistant imports, so
it can be driven from a plain Python shell. The CGI endpoints used are:

```
POST logon.cgi                       username, password, logon=Login
GET  PoeRecoveryRpm.htm              globalRecoveryConfig / portRecoveryConfig
POST poe_recovery_global_config.cgi  name_globalStatus + Apply
POST poe_recovery_port_config.cgi    name_pStatus, port fields, sel_<n>, applay=Apply
GET  SystemInfoRpm.htm               info_ds (model, firmware, MAC)
```

Responses are GBK/GB2312 and are decoded with `gb18030` (replace). Success is
reported as `var tip = "Operation successful."`.
