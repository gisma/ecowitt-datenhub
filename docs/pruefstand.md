# Prüfstand · 04.12.2026

Der Hub ist als eigenständiges Code-Repo vorbereitet. Die vier vom Betreiber benannten Stationen E-Forest One, WS3900A-Michelbach, Langendorf 25B und W1000-WIFI23C6 sind eingetragen. Gerätekennungen und räumliche Sensorzuordnungen wurden nicht geraten. Kontozugang oder Live-Messungen sind nicht nachgewiesen.

Die lokale Testsuite prüft mit synthetischen API-Antworten: mehrseitige Gerätelisten, Abrufabstände, sichere Fehlermeldungen, ausschließlich lesende Endpunkte, unveränderte Originalantworten, Trennung mehrerer Stationen, fehlende Werte und echte Nullwerte, UTC-/Intervallgrenzen, geänderte Werte und unterschiedliche Auflösungen, Paketbildung und Wiederherstellung sowie beschädigte und unzulässige ZIP-Pfade. Ein durchgängiger Abruf-/Archivtest verwendet einen ersetzten lokalen API-Client und verbindet keine echten Konten.

Ausführen:

```text
python3 -m unittest discover -s tests -v
python3 -m ecowitt_hub status
```

GitHub Actions enthält eine Testmatrix für Windows und Linux mit Python 3.11 und 3.13. Diese entfernten Läufe sind erst nach Veröffentlichung und Ausführung nachgewiesen. Das Windows-Startmenü ist vorbereitet; eine Bedienprüfung auf einem realen Windows-Rechner steht aus.

Für den Livebetrieb fehlen noch: bestätigte Gerätezuordnung, beide Ecowitt-Schlüssel als Actions Secrets, ein erfolgreicher realer Datenabruf und Kontrolle von Kanälen/Einheiten/Zeitbezug. Das Git-Remote zeigt auf `gisma/ecowitt-datenhub`; dessen Online-Stand wurde mangels gültiger GitHub-Authentifizierung nicht bestätigt (lesende API-Abfrage: HTTP 401). Der stündliche Zeitplan ist ohne `ECOWITT_HUB_ENABLED=true` deaktiviert. Die verwendeten offiziellen Schnittstellen wurden dokumentiert; ihre aktuelle Live-Verfügbarkeit ist damit nicht bestätigt.

Die Quellen sind im README und den jeweiligen Anleitungen verlinkt. Softwarelizenz: MIT. Eine Lizenz für veröffentlichte eigene Messdaten wird vom Dateninhaber festgelegt; die Softwarelizenz erklärt fremde oder eigene Wetterdaten nicht automatisch zu frei verwendbaren Daten.

Zusätzlich ist der getrennte Projektzugriff implementiert und lokal geprüft: nur angeforderte Stationen laden, fehlende Stationen/Jahre nicht durch die gesamte Datenmenge ersetzen, Datenstand festhalten, ausdrückliche Aktualisierung, Prüfsummenprüfung und Entfernung von GitHub-Authentifizierung bei Weiterleitungen auf den Asset-Host.

Der Worker ist auf vollständigen Erstabruf aller vier dokumentierten Auflösungen und inkrementelle Ergänzung umgestellt. Ausschließlich synthetische Tests prüfen die gesamte Aufbewahrung, Auflösungs- und Jahresgrenzen, Wiederaufnahme auf einem neuen Runner aus ZIP-Paketen nach mehrtägigem Ausfall, Lücken trotz jüngerer Abrufe, Teilstände bei Anfragelimit und API-Fehlern, Fortschritt selbst bei nur einer Historienanfrage pro Lauf, unbestätigte fehlgeschlagene Tabellenbildung, alte Manifeste, geänderte Messgruppenauswahl, Messgruppenentdeckung über `device/callbacks`, leere Antworten, abgelaufene Aufbewahrung und gezielte Nachabrufe. Die Zugangstest-Action verwendet nur die Geräteliste und zeigt keine Kennungen. Insgesamt bestehen 40 lokale Tests. Die Workflows werden zusätzlich lokal als YAML eingelesen und ihre Shell-Schritte mit `bash -n` geprüft; dies ersetzt keinen echten GitHub-Actions-Lauf.

Der Betreiber meldet für Michelbach Messwerte seit etwa Anfang Juni. Sein Laufprotokoll zeigt erfolgreiche `5min`-Abrufe ab September und Formatabbrüche bei den gröberen Auflösungen. Im Code war jeder nicht als Objekt gelieferte `data`-Wert ein Abbruch der gesamten Auflösung. Der Parser akzeptiert jetzt ausdrücklich leere Arrays, damit leere Zeiträume vor Stationsbeginn den weiteren historischen Abruf nicht stoppen. Synthetische Beispiele mit angenommenem Beginn am 01.06.2026 prüfen die Fortsetzung für `30min`, `4hour` und `1day` bis zum letzten angefragten Zeitpunkt. Das synthetische Datum bestätigt keinen tatsächlichen Stationsbeginn. Der konkrete Inhalt der fehlerhaften Live-Antworten ist noch nicht geprüft. Die Originalantworten werden unverändert archiviert; fehlendes `data`, `null` und nicht leere Arrays bleiben unbestätigte Formatfehler.

Bei einer erneuten lesenden GitHub-Prüfung war der Zugangstest vom 03.12.2026 (Run-ID `47221596222`) erfolgreich abgeschlossen und der Historienabruf (Run-ID `47222376287`) noch aktiv. Bei dieser Prüfung war noch kein Datenrelease oder Fehlerartefakt verfügbar. Es wurden keine lokalen Live-Abrufe an Ecowitt ausgeführt und keine Schlüssel gelesen. Diese spätere Statusprüfung aktualisiert den zuvor nicht bestätigten Online-Stand; sie bestätigt noch keine vollständige Historie oder fachlich geprüfte Messwerte.

Der Ablauf arbeitet stündlich mit temporären Runner-Dateien und dauerhaften Releases einschließlich Abrufbericht. Teilstände nach regulären Abruffehlern oder einem Anfragelimit werden fortgesetzt. Bei gescheiterter Veröffentlichung gilt der letzte veröffentlichte Stand; Fehlerartefakte sind eine zusätzliche, nicht automatisch importierte Sicherung. Ein vollständiger Lauf belegt bearbeitete Anfragen und keine garantierte Vollständigkeit des Messnetzes.
