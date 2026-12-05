"""Client für die PoE-Auto-Recovery-Schnittstelle der TP-Link Easy Smart Switches.

Der Switch (getestet: TL-SG108PE v3, Firmware 1.0.0 Build 20200415 Rel.54962)
spricht die klassische CGI-Schnittstelle seiner Weboberfläche:

- Anmelden:  POST logon.cgi  (username, password, logon=Login). Die Sitzung wird
  an die Quell-IP gebunden, der Switch setzt keinen Session-Cookie.
- Lesen:     GET  PoeRecoveryRpm.htm  ->  globalRecoveryConfig (global_status)
  und portRecoveryConfig (ip, startup, interval, retry, reboot, failure,
  restart, total, status) als JavaScript-Variablen im Seitenquelltext.
- Schreiben: POST poe_recovery_global_config.cgi (name_globalStatus +
  Button-Feld poe_auto_recovery_global_config=Apply) und
  POST poe_recovery_port_config.cgi (name_pStatus, die Felder der Portzeile und
  sel_<Port>=1, applay=Apply). Der Switch antwortet mit der neu gerenderten
  Seite und tip = "Operation successful.".

Der Switch schließt Verbindungen gelegentlich ohne Antwort ab; jeder Aufruf
daher mit einem Wiederholungsversuch. Bewusst nur Standardbibliothek, damit der
Client in asyncio.to_thread() laufen kann, ohne zusätzliche Abhängigkeiten.
"""

from __future__ import annotations

import http.client
import http.cookiejar
import logging
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

_LOGGER = logging.getLogger(__name__)

URL_LOGIN = "logon.cgi"
URL_POE_RECOVERY = "PoeRecoveryRpm.htm"
URL_DEVICE_INFO = "SystemInfoRpm.htm"
URL_SET_GLOBAL = "poe_recovery_global_config.cgi"
URL_SET_PORT = "poe_recovery_port_config.cgi"

TIP_SUCCESS = "Operation successful."

# Fehlercodes des logonInfo-Feldes aus der Login-Seite des Switches.
AUTH_MESSAGES = {
    1: "Invalid username or password.",
    2: "This user is not allowed to log in.",
    3: "The maximum number of allowed users is reached.",
    4: "The maximum number of simultaneous logins is reached.",
    5: "The session has expired.",
    6: "The switch requires a new password in its web interface first.",
}


class TpLinkPoeError(Exception):
    """Basisfehler dieses Clients."""


class TpLinkAuthError(TpLinkPoeError):
    """Anmeldung am Switch fehlgeschlagen."""


class TpLinkRequestError(TpLinkPoeError):
    """Der Switch hat nicht geantwortet oder die Änderung nicht bestätigt."""


@dataclass(frozen=True)
class PortRecovery:
    """PoE-Auto-Recovery einer einzelnen Portnummer."""

    number: int
    enabled: bool
    ping_ip: str
    startup_delay: int
    interval: int
    failure_threshold: int
    break_time: int
    failures: int
    reboots: int
    total_pings: int


@dataclass(frozen=True)
class RecoveryState:
    """Globaler Zustand und die Portliste des Switches."""

    global_enabled: bool
    ports: list[PortRecovery]

    def port(self, number: int) -> PortRecovery | None:
        """Port mit der gegebenen Nummer, oder None."""
        for port in self.ports:
            if port.number == number:
                return port
        return None


@dataclass(frozen=True)
class DeviceInfo:
    """Systeminformationen des Switches (SystemInfoRpm.htm)."""

    description: str
    mac: str
    ip: str
    netmask: str
    gateway: str
    firmware: str
    hardware: str


def _first_array_value(body: str, name: str) -> int | None:
    """Ersten Wert von `var <name> = new Array(...)` als Integer."""
    match = re.search(rf"{name}\s*=\s*new\s*Array\s*\(([^)]*)\)", body, re.S)
    if not match:
        return None
    values = [item.strip() for item in match.group(1).split(",") if item.strip()]
    if not values:
        return None
    try:
        return int(values[0])
    except ValueError:
        return None


def _tip(body: str) -> str:
    """Die Meldung `var tip = "..."` der Antwort."""
    match = re.search(r'var\s+tip\s*=\s*"(.*?)"', body, re.S)
    return match.group(1).strip() if match else ""


def _string_array(block: str, key: str) -> list[str]:
    """`key:["a","","b"]` als Liste, Leerfelder bleiben erhalten."""
    match = re.search(rf"{key}\s*:\s*\[(.*?)\]", block, re.S)
    if not match:
        return []
    items = [item.strip().strip('"') for item in match.group(1).split(",")]
    return [] if items == [""] else items


def _int_array(block: str, key: str) -> list[int]:
    """`key:[1,2,3]` als Liste von Integerwerten."""
    values = []
    for item in _string_array(block, key):
        try:
            values.append(int(item))
        except ValueError:
            values.append(0)
    return values


def parse_recovery_state(body: str) -> RecoveryState:
    """PoE-Auto-Recovery-Seite in einen Zustand übersetzen."""
    global_block = re.search(r"globalRecoveryConfig\s*=\s*\{(.*?)\}", body, re.S)
    port_block = re.search(r"portRecoveryConfig\s*=\s*\{(.*?)\};", body, re.S)
    if not global_block or not port_block:
        raise TpLinkRequestError(
            "The PoE Auto Recovery page could not be parsed."
        )

    status_match = re.search(r"global_status\s*:\s*(\d+)", global_block.group(1))
    if not status_match:
        raise TpLinkRequestError("The global status is missing from the switch's response.")
    global_enabled = status_match.group(1) == "1"

    block = port_block.group(1)
    arrays = {
        "ip": _string_array(block, "ip"),
        "startup": _int_array(block, "startup"),
        "interval": _int_array(block, "interval"),
        "retry": _int_array(block, "retry"),
        "reboot": _int_array(block, "reboot"),
        "failure": _int_array(block, "failure"),
        "restart": _int_array(block, "restart"),
        "total": _int_array(block, "total"),
        "status": _int_array(block, "status"),
    }
    count = len(arrays["status"])

    ports: list[PortRecovery] = []
    for index in range(count):
        ports.append(
            PortRecovery(
                number=index + 1,
                enabled=bool(_get(arrays["status"], index)),
                ping_ip=_get_str(arrays["ip"], index),
                startup_delay=_get(arrays["startup"], index),
                interval=_get(arrays["interval"], index),
                failure_threshold=_get(arrays["retry"], index),
                break_time=_get(arrays["reboot"], index),
                failures=_get(arrays["failure"], index),
                reboots=_get(arrays["restart"], index),
                total_pings=_get(arrays["total"], index),
            )
        )
    return RecoveryState(global_enabled=global_enabled, ports=ports)


def _get(values: list[int], index: int) -> int:
    """Sicherer Zugriff auf eine Listenposition, sonst 0."""
    return values[index] if index < len(values) else 0


def _get_str(values: list[str], index: int) -> str:
    """Sicherer Zugriff auf eine Listenposition, sonst leer."""
    return values[index] if index < len(values) else ""


def parse_device_info(body: str) -> DeviceInfo:
    """SystemInfoRpm.htm in DeviceInfo übersetzen."""
    block = re.search(r"info_ds\s*=\s*\{(.*?)\};", body, re.S)
    if not block:
        raise TpLinkRequestError("The system information is missing from the switch's response.")
    block = block.group(1)
    return DeviceInfo(
        description=_get_str(_string_array(block, "descriStr"), 0),
        mac=_get_str(_string_array(block, "macStr"), 0),
        ip=_get_str(_string_array(block, "ipStr"), 0),
        netmask=_get_str(_string_array(block, "netmaskStr"), 0),
        gateway=_get_str(_string_array(block, "gatewayStr"), 0),
        firmware=_get_str(_string_array(block, "firmwareStr"), 0),
        hardware=_get_str(_string_array(block, "hardwareStr"), 0),
    )


class TpLinkPoeClient:
    """Klient für die CGI-Schnittstelle eines TP-Link Easy Smart Switches."""

    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        timeout: float = 10.0,
    ) -> None:
        """Merkt sich den Switch und legt die (noch nicht geöffnete) Sitzung an."""
        self.host = host
        self.username = username
        self.password = password
        self.timeout = timeout
        self._base_url = f"http://{host}/"
        self._jar: http.cookiejar.CookieJar | None = None
        self._opener: urllib.request.OpenerDirector | None = None
        self._lock = threading.Lock()
        self._logged_in = False

    def _get_opener(self) -> urllib.request.OpenerDirector:
        """Die Sitzung erst im Ausführungsthread anlegen (kein Blockieren im Event-Loop)."""
        if self._opener is None:
            self._jar = http.cookiejar.CookieJar()
            self._opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(self._jar)
            )
        return self._opener

    def close(self) -> None:
        """Sitzung verwerfen; der nächste Aufruf meldet sich neu an."""
        self._logged_in = False
        self._opener = None
        self._jar = None

    # ------------------------------------------------------------------
    #  HTTP
    # ------------------------------------------------------------------
    def _raw(self, path: str, data: dict | None = None) -> str:
        """Ein Aufruf mit einem Wiederholungsversuch; Antwort als Text."""
        request = urllib.request.Request(self._base_url + path)
        if data is not None:
            request.data = urllib.parse.urlencode(data).encode()
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                with self._get_opener().open(request, timeout=self.timeout) as response:
                    return response.read().decode("gb18030", "replace")
            except (
                http.client.RemoteDisconnected,
                ConnectionResetError,
                ConnectionError,
                urllib.error.URLError,
                socket.timeout,
                OSError,
            ) as error:
                last_error = error
                _LOGGER.debug(
                    "%s (%s) fehlgeschlagen: %s — Versuch %d", path, attempt + 1, error, attempt + 1
                )
                self._logged_in = False
                time.sleep(0.4)
        raise TpLinkRequestError(
            f"The switch did not answer {path}: {last_error}"
        )

    def _page(self, path: str, data: dict | None = None) -> str:
        """Aufruf im angemeldeten Zustand; meldet sich bei verlorener Sitzung neu an."""
        with self._lock:
            if not self._logged_in:
                self.login()
            body = self._raw(path, data)
            if "logonInfo" in body:
                _LOGGER.debug("Sitzung verloren, neue Anmeldung")
                self._logged_in = False
                self.login()
                body = self._raw(path, data)
                if "logonInfo" in body:
                    raise TpLinkAuthError("Logging in to the switch failed.")
            return body

    def login(self) -> None:
        """Anmelden; wirft TpLinkAuthError bei abgelehnten Zugangsdaten."""
        body = self._raw(
            URL_LOGIN,
            {"username": self.username, "password": self.password, "logon": "Login"},
        )
        code = _first_array_value(body, "logonInfo")
        if code == 0:
            self._logged_in = True
            _LOGGER.debug("Angemeldet am Switch %s", self.host)
            return
        self._logged_in = False
        raise TpLinkAuthError(AUTH_MESSAGES.get(code, "Login failed."))

    def _check_tip(self, body: str) -> None:
        """Die Bestätigung des Switches prüfen."""
        tip = _tip(body)
        if tip == TIP_SUCCESS:
            return
        raise TpLinkRequestError(tip or "The switch did not confirm the change.")

    # ------------------------------------------------------------------
    #  Öffentliche Funktionen
    # ------------------------------------------------------------------
    def get_recovery_state(self) -> RecoveryState:
        """Aktuellen Zustand der PoE Auto Recovery lesen."""
        return parse_recovery_state(self._page(URL_POE_RECOVERY))

    def set_global_recovery(self, enabled: bool) -> RecoveryState:
        """PoE Auto Recovery global ein- oder ausschalten; neuer Zustand zurückgeben."""
        body = self._page(
            URL_SET_GLOBAL,
            {
                "name_globalStatus": "1" if enabled else "0",
                "poe_auto_recovery_global_config": "Apply",
            },
        )
        self._check_tip(body)
        return parse_recovery_state(body)

    def set_port_recovery(self, port: PortRecovery, enabled: bool) -> RecoveryState:
        """PoE Auto Recovery eines Ports ein- oder ausschalten.

        Die übrigen Felder der Portzeile (Ping-IP, Startverzögerung, Interval,
        Failure-Schwelle, Break-Time) werden mit den zuletzt gelesenen Werten
        mitschickt, damit der Switch nichts überschreibt.
        """
        if enabled and not port.ping_ip:
            raise TpLinkRequestError(
                f"Port {port.number} has no Ping IP Address configured, so PoE Auto "
                "Recovery cannot be enabled for this port."
            )
        body = self._page(
            URL_SET_PORT,
            {
                "name_pStatus": "2" if enabled else "1",
                "name_pIp": port.ping_ip,
                "name_pStartup": port.startup_delay,
                "name_pInterval": port.interval,
                "name_pRetry": port.failure_threshold,
                "name_pBreak": port.break_time,
                f"sel_{port.number}": 1,
                "applay": "Apply",
            },
        )
        self._check_tip(body)
        state = parse_recovery_state(body)
        # Ein Port ohne Ping-IP bleibt abgeschaltet, auch wenn der Switch
        # die Meldung nur zurückgibt, ohne die Seite neu zu rendern.
        if enabled:
            new_port = state.port(port.number)
            if new_port is None or not new_port.enabled:
                raise TpLinkRequestError(
                    f"Port {port.number} was not enabled — check its Ping IP Address."
                )
        return state

    def get_device_info(self) -> DeviceInfo:
        """Systeminformationen (Modell, Firmware, MAC) des Switches lesen."""
        return parse_device_info(self._page(URL_DEVICE_INFO))

    def supports_poe_recovery(self) -> bool:
        """Der Switch hat die PoE-Auto-Recovery-Seite."""
        try:
            body = self._page(URL_POE_RECOVERY)
        except TpLinkRequestError:
            return False
        return "globalRecoveryConfig" in body
