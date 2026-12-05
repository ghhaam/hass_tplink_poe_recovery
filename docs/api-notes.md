# Die CGI-Schnittstelle der PoE Auto Recovery

Getestet am TL-SG108PE v3, Firmware `1.0.0 Build 20200415 Rel.54962`
(`hardwareStr = "TL-SG108PE 3.0"`). Die Weboberfläche des Switches ist ein
Frameset in GBK/GB2312; die interessanten Daten stehen in `var`-Definitionen
eines `<script>`-Blocks am Seitenanfang. Alle Antworten sind mit `gb18030`
(replace) dekodiert.

## Anmelden

```
POST /logon.cgi
  username=<benutzer>&password=<passwort>&logon=Login
```

Der Switch antwortet mit der Login-Seite; ihr `logonInfo = new Array(N, 0, 0)`
trägt den Fehlercode: `0` = angemeldet, `1` = Benutzer/Passwort falsch,
`2` = Benutzer gesperrt, `3`/`4` = zu viele Anmeldungen, `5` = Session abgelaufen,
`6` = Standardpasswort muss geändert werden.

Die Sitzung wird **an die Quell-IP gebunden**, der Switch setzt keinen
Session-Cookie. Ein Neustart des Switches oder eine Sitzungspause entwertet
die Sitzung; die Seite antwortet dann wieder mit `logonInfo` und man meldet
sich einfach neu an.

## Lesen

```
GET /PoeRecoveryRpm.htm
```

```
var poe_port_num = 4;
var globalRecoveryConfig = { global_status:1 };
var portRecoveryConfig = {
  ip:["192.0.2.10","","","192.0.2.10"],            // Ping-IP je Port
  startup:[120,60,60,120],                        // Startup Delay (30-600 s)
  interval:[10,60,60,86],                         // Interval (10-120 s)
  retry:[2,5,5,7],                                // Failure Threshold (1-10)
  reboot:[20,15,15,20],                           // Break Time (3-120 s)
  failure:[0,0,0,0],                              // aktuelle Fehlschläge
  restart:[3,0,0,0],                              // gezählte PoE-Neustarts
  total:[69,0,0,0],                               // Pings insgesamt
  status:[0,0,0,0],                               // 0 = aus, 1 = an
};
var tip = "";
```

`global_status` ist der Zustand der globalen PoE Auto Recovery.

Die Systeminformationen liegen auf `GET /SystemInfoRpm.htm` in `info_ds`
(`descriStr`, `macStr`, `ipStr`, `netmaskStr`, `gatewayStr`, `firmwareStr`,
`hardwareStr`), jeweils ein Ein-Element-Array.

## Schreiben

```
POST /poe_recovery_global_config.cgi
  name_globalStatus=1|0&poe_auto_recovery_global_config=Apply

POST /poe_recovery_port_config.cgi
  name_pStatus=2|1            (2 = Enable, 1 = Disable — nicht die Werte aus
                               portRecoveryConfig.status!)
  &name_pIp=<ping-ip>&name_pStartup=<n>&name_pInterval=<n>
  &name_pRetry=<n>&name_pBreak=<n>&sel_<port>=1&applay=Apply
```

Beide Antworten sind die neu gerenderte Seite; die Bestätigung ist
`var tip = "Operation successful."`. Bei einem Port ohne Ping-IP lautet sie
`"Enter a valid IP address."` und der Status bleibt unverändert.

Die Portfelder werden bei einem Schreibbefehl immer mit den zuletzt gelesenen
Werten mitgeschickt, sonst schreibt der Switch die Zeile des Ports leer.

## Verbindungsverhalten

Der Switch beantwortet jede Anfrage und schließt die Verbindung danach;
unbekannte Pfadnamen quittiert er mit einer geschlossenen Verbindung statt
einem HTTP-Fehler. Daher jeder Aufruf mit einem Wiederholungsversuch. Die Seite
braucht keine `Referer`- oder CSRF-Angaben.
