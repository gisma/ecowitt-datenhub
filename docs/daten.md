# Daten und Stationszuordnung

## Eine ID pro benanntem Stationsverzeichnis

Du legst selbst fest, welche Stationen der Hub führt. Eine Station kann einem Ecowitt-Gateway entsprechen. Empfängt ein Gateway Sensoren an mehreren räumlichen Standorten, kann die Auswahl über `fields` aufgeteilt werden. Dafür muss bekannt sein, welcher Kanal zu welchem Sensor gehört. Der Hub erfindet diese Zuordnung nicht.

Die Stationsliste enthält nur `id`, `name`, `enabled` und `fields`. Schlüssel und Gerätekennungen werden separat konfiguriert. `config/stations.example.json` enthält nur deaktivierte Strukturbeispiele. Änderungen der Stationsliste sind unabhängig von Änderungen des Codes möglich.

## Rohantwort und Tabelle

`raw` enthält exakt die Bytes der erfolgreichen JSON-Antwort. Daneben steht eine Datei mit der Endung `.request.json`: Abrufzeit, angefragter Zeitraum, Auflösung, Messgruppenauswahl und SHA-256-Prüfsumme. Sie enthält keine API-Schlüssel und keine Gerätekennung.

Die Tagestabellen sind abgeleitete Dateien. Sie enthalten eine Zeile pro Zeitpunkt, Messgröße und Auflösung:

| Spalte | Bedeutung |
|---|---|
| `timestamp_utc` | Zeitpunkt aus der gelieferten Unix-Zeit, in UTC |
| `field` | Vollständiger Cloud-Kanal, z. B. `temp_ch1.temperature` |
| `value` | Empfangenes Ergebnis; keine automatische Messkorrektur |
| `unit_id` | Von Ecowitt gelieferte Einheitenkennung |
| `cycle` | Explizit angefragte Auflösung, standardmäßig `5min` |
| `qc` | Empfangsstatus: `received`, `missing`, `nonnumeric` oder `nonfinite` |
| `source_sha256` | Verweis auf die Originalantwort über deren Prüfsumme |

`received` bedeutet, dass ein endlicher Zahlenwert empfangen wurde. Es ist kein Urteil über Gerätegenauigkeit, plausible Wetterwerte oder wissenschaftliche Nutzbarkeit. Fehlende Werte werden nicht zu null. Werte unterschiedlicher Auflösung werden nicht stillschweigend zusammengelegt.

Der Abruf fordert metrische Einheiten an: °C, hPa, m/s und mm. Die tatsächliche Einheitenkennung der Antwort bleibt erhalten und ist beim ersten Live-Abruf zu prüfen. Für eine fachliche Auswertung wird der benannte Kanal zusätzlich einer Messgröße, Einheit, Sensor-ID, Höhe/Tiefe und einem gültigen Standortzeitraum zugeordnet.

## Änderungen und erneute Abrufe

Erneute Antworten bleiben zusätzlich archiviert. Für dieselbe Kombination aus Zeitpunkt, Kanal und Auflösung zeigt die Tabelle den zuletzt empfangenen Wert. Der frühere Wert und seine Herkunft bleiben in den Originalantworten erhalten. Ein bereits heruntergeladener Release-Stand ändert sich dadurch nicht.

Die API-Zeitgrenzen sind inklusive. Der Hub verwendet intern halboffene Zeiträume `[Beginn, Ende)` und fragt maximal einen UTC-Tag pro Request ab. Der letzte angefragte Sekundenzeitpunkt liegt eine Sekunde vor dem internen Ende. Die normalisierte Tabelle filtert zusätzlich auf das verlangte Intervall. Ob die Live-API die ISO8601-UTC-Anfrage exakt wie dokumentiert verarbeitet, muss beim ersten Abruf bestätigt werden.

Laut Ecowitt sind `5min`-Daten für die letzten 90 Tage verfügbar; ältere Daten werden nur in gröberer Auflösung angeboten. Der Hub fordert die gewünschte Auflösung ausdrücklich an und bricht bei unpassendem Alter ab, statt automatisch zu vergröbern. [Ecowitt: Historische Daten](https://doctest.ecowitt.net/device-data-api/getting-device-history-data).

## Provisorisches Messnetz und Feldaufnahme

Der Hub ist unabhängig davon, ob eine Station provisorisch oder endgültig aufgestellt ist. Bei einer Versetzung darf die Cloud-Zeitreihe nicht unvermerkt dem neuen Ort zugeschrieben werden.

Im späteren QField-Projekt werden deshalb tatsächlicher Standort, Datum, Fotos, Gerätezuordnung, Messhöhe/-tiefe und Kontrollbesuche dokumentiert. Ein Geräte-/Standortwechsel erhält einen zeitlich abgegrenzten Einsatz. Du planst das Messnetz; der Kandidat nimmt die Standorte auf, betreut sie und bringt Geräte gegebenenfalls nach deinem Plan aus.

Der vorliegende Hub stellt zunächst Cloud-Messreihen bereit. Die QField-Formulare und der automatische Abgleich mit zeitabhängigen Stationseinsätzen gehören in die nächste Ausbaustufe des Kursprojekts. Ein Ecowitt-Kanalname allein ersetzt diese Zuordnung nicht.
