# Daten und Stationszuordnung

## Eine ID pro benanntem Stationsverzeichnis

Du legst selbst fest, welche Stationen der Hub führt. Eine Station kann einem Ecowitt-Gateway entsprechen. Empfängt ein Gateway Sensoren an mehreren räumlichen Standorten, kann die Auswahl über `fields` aufgeteilt werden. Dafür muss bekannt sein, welcher Kanal zu welchem Sensor gehört. Der Hub erfindet diese Zuordnung nicht.

Die Stationsliste enthält nur `id`, `name`, `enabled` und `fields`. Schlüssel und Gerätekennungen werden separat konfiguriert. `config/stations.example.json` enthält nur deaktivierte Strukturbeispiele. Änderungen der Stationsliste sind unabhängig von Änderungen des Codes möglich.

Ab dem 15.12.2026, 00:00 Uhr Europe/Berlin liegt der dauerhaft gesicherte Vollbestand ausschließlich verschlüsselt in SQLite. Die hier beschriebenen Stationspfade bleiben darin bytegetreu erhalten und werden für den nächsten Abruf in einen flüchtigen Arbeitsordner wiederhergestellt. [Sicherung und Wiederherstellung](sqlite.md).

## Rohantwort und Tabelle

`raw` enthält exakt die Bytes der erfolgreichen JSON-Antwort. Daneben steht eine Datei mit der Endung `.request.json`: Abrufzeit, angefragter Zeitraum, Auflösung, Messgruppenauswahl und SHA-256-Prüfsumme. Sie enthält keine API-Schlüssel und keine Gerätekennung. Bei Historienanfragen wird `archive_complete` erst nach erfolgreicher Tabellenbildung auf `true` gesetzt. Nur diese Bestätigung wird für die inkrementelle Abrufplanung verwendet. Auch eine erfolgreiche leere Antwort kann bestätigt sein; daraus folgt keine Messwertvollständigkeit.

Leere Objekte (`data: {}`) und leere Arrays (`data: []`) werden bei erfolgreicher API-Antwort als Zeitraum ohne gelieferte Werte verarbeitet. Auch eine leere Zeitreihe (`list: []`) ist zulässig. Solche Zeiträume können vor dem Beginn einer Station liegen und beenden nicht den historischen Abruf. Fehlendes oder `null` gesetztes `data`, nicht leere Arrays und unbekannte Zeitreihenformate bleiben Fehler; sie werden nicht als erfolgreicher Fortschritt bestätigt. Der Abrufbericht nennt bei Fehlern den angefragten Zeitraum und bei erfolgreichen Anfragen zusätzlich den ersten und letzten tatsächlich enthaltenen Messzeitpunkt (`first_observation_utc`, `last_observation_utc`), jeweils `null` bei leeren Antworten.

Bei `fields: "all"` wird die unveränderte Antwort des offiziellen lesenden Endpunkts `device/callbacks` ebenfalls archiviert, erkennbar an `.callbacks.json`. Die daraus abgeleiteten tatsächlichen Gruppennamen stehen bei den anschließenden Historienanfragen in `field_selection`. Die Abfrage liefert keine räumliche Sensorzuordnung. [Ecowitt: verfügbare historische Messgruppen](https://doctest.ecowitt.net/device-data-api/get-available-device-history-data-groups).

Die Tagestabellen sind abgeleitete Dateien. Sie enthalten eine Zeile pro Zeitpunkt, Messgröße und Auflösung:

| Spalte | Bedeutung |
|---|---|
| `timestamp_utc` | Zeitpunkt aus der gelieferten Unix-Zeit, in UTC |
| `field` | Vollständiger Cloud-Kanal, z. B. `temp_ch1.temperature` |
| `value` | Empfangenes Ergebnis; keine automatische Messkorrektur |
| `unit_id` | Von Ecowitt gelieferte Einheitenkennung |
| `cycle` | Explizit angefragte Auflösung: `5min`, `30min`, `4hour` oder `1day` |
| `qc` | Empfangsstatus: `received`, `missing`, `nonnumeric` oder `nonfinite` |
| `source_sha256` | Verweis auf die Originalantwort über deren Prüfsumme |

`received` bedeutet, dass ein endlicher Zahlenwert empfangen wurde. Es ist kein Urteil über Gerätegenauigkeit, plausible Wetterwerte oder wissenschaftliche Nutzbarkeit. Fehlende Werte werden nicht zu null. Werte unterschiedlicher Auflösung werden nicht stillschweigend zusammengelegt.

Der Abruf fordert metrische Einheiten an: °C, hPa, m/s und mm. Die tatsächliche Einheitenkennung der Antwort bleibt erhalten und ist beim ersten Live-Abruf zu prüfen. Für eine fachliche Auswertung wird der benannte Kanal zusätzlich einer Messgröße, Einheit, Sensor-ID, Höhe/Tiefe und einem gültigen Standortzeitraum zugeordnet.

## Arbeitsbestand und freigegebene Datenstände

Der laufende Arbeitsbestand liegt getrennt vom Programmcode in einem eigenen GitHub-Datenrepository. Rohantworten, Herkunft, Tabellen und Abrufberichte werden dort nach jedem Lauf gesichert. Die Wiederaufnahme verwendet diesen Archivstand und benötigt nach der einmaligen Übernahme alter Releases keine veröffentlichten Datenpakete.

Die neue Freigabe erstellt eine öffentliche SQLite-Datenbank aus erlaubten Messreihen und Metadaten. Sie ruft keine neuen Ecowitt-Daten ab. Eine Zeitkennung bezeichnet den öffentlichen Datenstand. Der Downloadclient erzeugt daraus ausgewählte Stationstabellen mit zusätzlicher gelieferter Einheit `unit` und `public_version` als Herkunft. Private Originalantworten werden nicht mitveröffentlicht. Bisherige ZIP-Vorlaufpakete mit `hub-index.json` bleiben lesbar. [Betrieb und Umstellung](github.md).

## Änderungen und erneute Abrufe

Erneute Antworten bleiben zusätzlich archiviert. Für dieselbe Kombination aus Zeitpunkt, Kanal und Auflösung zeigt die Tabelle den zuletzt empfangenen Wert. Der frühere Wert und seine Herkunft bleiben in den Originalantworten erhalten. Ein bereits heruntergeladener Release-Stand ändert sich dadurch nicht.

Die API-Zeitgrenzen sind inklusive. Der Hub verwendet intern halboffene Zeiträume `[Beginn, Ende)`. Die Anfragen umfassen höchstens einen Tag bei `5min`, sieben Tage bei `30min`, 28 Tage bei `4hour` oder 365 Tage bei `1day`. Jahresgrenzen werden zusätzlich getrennt, damit Originale und Tabellen in den passenden Jahrespaketen bleiben. Der letzte angefragte Sekundenzeitpunkt liegt eine Sekunde vor dem internen Ende. Die normalisierte Tabelle filtert zusätzlich auf das verlangte Intervall. Ob die Live-API die ISO8601-UTC-Anfrage exakt wie dokumentiert verarbeitet, muss beim ersten Abruf bestätigt werden.

Laut Ecowitt sind `5min`-Daten 90 Tage, `30min`-Daten 365 Tage, `4hour`-Daten 730 Tage und `1day`-Daten 1460 Tage verfügbar. Der Erstabruf schöpft alle vier Reihen separat aus. Folgeläufe ergänzen fehlende erfolgreich archivierte Zeiträume und prüfen den letzten Tag am bisherigen Anschluss erneut. Bereits gesicherte Daten bleiben unabhängig von der Cloud-Aufbewahrung erhalten. Explizite Nachabrufe mit `--von` und `--bis` verwenden ohne `--cycle` die Auflösung `5min` und lehnen dafür zu alte Zeiträume ab. [Ecowitt: Historische Daten](https://doctest.ecowitt.net/device-data-api/getting-device-history-data).

## Provisorisches Messnetz und Feldaufnahme

Der Hub ist unabhängig davon, ob eine Station provisorisch oder endgültig aufgestellt ist. Bei einer Versetzung darf die Cloud-Zeitreihe nicht unvermerkt dem neuen Ort zugeschrieben werden.

Im [QField- und Webformular](qfield.md) werden deshalb tatsächlicher Standort, Datum, Fotos, Gerätezuordnung und Messhöhe/-tiefe dokumentiert. Die Hub-Installation ist die Wurzel; die Sensorgruppentabs führen getrennte Messorte und zeitlich abgegrenzte Belegungen. Ein Geräte-/Standortwechsel erhält einen neuen Einsatz. Datierte Kontrollprotokolle werden zusätzlich aufbewahrt. Du planst das Messnetz; der Kandidat nimmt die Standorte auf, betreut sie und bringt Geräte gegebenenfalls nach deinem Plan aus.

Der Hub stellt Cloud-Messreihen und die Feldformulare bereit. Der SQLite-Vollbestand kann geprüfte lokale Feldaufnahmen übernehmen und Messwerte über bestätigte Zuordnungen und Gültigkeitszeiträume mit Sensoreinsätzen verbinden. Das schreibt keine Abrufkonfiguration um. Die automatische QFieldCloud-Verbindung ist nicht eingerichtet. Ein Ecowitt-Kanalname allein ersetzt diese Zuordnung nicht.
