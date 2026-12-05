# Prüfstand · 05.12.2026

## Gemergte Fassung und produktiver Betrieb

`main` enthält seit `f97a95f` die Umstellung auf das private Klartext-Git-Archiv. Das frühere SQLCipher-Format, die Binärstückelung und die Stichtagslogik sind aus dem aktiven Quellcode entfernt. Der öffentliche Auszug entsteht direkt aus den freigegebenen Stationstabellen. Feldaufnahmen verwenden Schema v3. `sync-field` ersetzt eine bestehende `installation.json` atomar und lässt vorhandene Altanhänge bei einem Abbruch erhalten. [Archiv- und Freigabeanleitung](sqlite.md) · [Feldaufnahme](qfield.md).

| Nachweis | Quellstand und Ergebnis |
|---|---|
| Ecowitt-Zugang | `9a404d3`, lesender Abruf der Geräteliste am 05.12.2026 erfolgreich. [Zugangstest](https://github.com/gisma/ecowitt-datenhub/actions/runs/47452501040) |
| Automatisierte Tests | `f97a95f`, alle vier Jobs auf Ubuntu und Windows mit Python 3.11 und 3.13 erfolgreich. [Tests](https://github.com/gisma/ecowitt-datenhub/actions/runs/47454968666) |
| Produktiver Abruf und Git-Sicherung | `f97a95f`, Abrufschritt und Sicherung im privaten Datenrepository erfolgreich. Der Drive-Schritt wurde in diesem Lauf übersprungen. [Abruflauf](https://github.com/gisma/ecowitt-datenhub/actions/runs/47455451631) |
| Produktive Veröffentlichung | `f97a95f`, Release-Erstellung und GitHub Pages erfolgreich. Der öffentliche Index `data-20261205T003708598972Z` meldet `complete` für den Abruf vom 05.12.2026 um 00:35:27 UTC. Der Anfang der zugehörigen SQLite-Datei war per HTTP-Teilabruf (`206`) erreichbar. [Veröffentlichungslauf](https://github.com/gisma/ecowitt-datenhub/actions/runs/47455546657) · [Datenrelease](https://github.com/gisma/ecowitt-datenhub/releases/tag/data-20261205T003734Z-47455546657-1) |

Der Status `complete` bezieht sich auf den Abrufbericht. Die Prüfung umfasst keine fachliche Validierung der Messwerte, vollständige Abdeckung aller Zeiträume oder Einsicht in private Rohdateien. Offen bleiben der Upload und die Wiederherstellung über Google Drive, der Test auf einem physischen QField-Mobilgerät und die Bestätigung konkreter Sensor-, Kanal- und Standortzuordnungen im Feld.

## Lokale Prüfungen mit synthetischen Daten

- **87 Python-Tests** prüfen unter anderem Originalbytes und Herkunft, getrennte Stationsbestände, Wiederaufnahme mit temporären Git-Archiven, SQLite-Aufbau und Wiederherstellung, `exclude_fields` und den Erhalt der bisherigen Feldaufnahme bei einem simulierten Schreibfehler. Die `rclone`-Aufrufe für `sync-field` wurden simuliert.
- **Workflow-Schritte lokal** erzeugten aus einem synthetischen Archiv einen vollständigen und einen bewusst freigegebenen Teilstand. Ohne `teilstand` wurde die Veröffentlichung bei offenen Anfragen übersprungen. Die Drive-Freigabe wurde mit und ohne simuliertes Secret geprüft.
- **PyQGIS/GDAL** prüfte 20 Tabellen, 36 Beziehungen, 18 Gruppentabs, maximale Kanalbelegung, JSON-Import und -Export, Doppelimport und relative Quellen nach einem Ordnerwechsel.
- **JavaScript und Chrome** prüften Sprach- und Zeitanzeige, Filter, CSV-Herkunft und den Formularaustausch. Der Dashboard-Browsertest bestand mit je 16 Prüfungen bei 1440×1080 und 430×932 Pixeln. Je neun Teilabrufe übertrugen 40.960 von 2.150.400 Bytes der synthetischen SQLite-Datei. Der Webformular-Browsertest bestand mit 567 Einzelprüfungen.
- **Vorlagenexport** mit `scripts/build-template.py` prüfte neutrale Konfigurationen und Schema v3. Die Python-Tests bestanden auch im exportierten Vorlagenordner.

```bash
python3 -m unittest discover -s tests -v
node tests/pruefe_dashboard.mjs
node tests/pruefe_formular_web.mjs
python3 tests/pruefe_dashboard_browser.py
QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/pruefe_qfield.py
```

## Historische Prüfungen vor dem Merge

Die folgenden Einträge beschreiben frühere Implementierungen und damalige Einschränkungen. Der SQLCipher-Testaufbau und die damalige Stichtagsplanung gehören zum historischen Stand.

### Dynamische SQLite-Abfragen

Die öffentliche Oberfläche fragt eine kompakte SQLite-Datenbank per WebAssembly und HTTP-Range ab. Es gibt keine zusätzliche JSON-Kopie der Messhistorie. Numerische Verweise und eine nach Messreihe, Auflösung und Zeit sortierte Tabelle ohne zusätzlichen Rowid-/Zeitindex reduzieren die Dateigröße. Die bisherige Sicht `observations` bleibt für den Downloadclient erhalten.

85 lokale Python-Tests bestehen. Der HTTP-Browsertest besteht mit je 13 Prüfungen auf Desktop und Mobil: Tag, Woche, Monat, CSV, SQLite-Download und Breite. Die ausdrücklich synthetische Prüfdatenbank enthält zusätzlich 100.000 ältere Messpunkte. Für die geprüften Abfragen wurden je 9 Range-Anfragen und 40.960 von 2.150.400 Datenbankbytes übertragen. Der gesamte Datenbestand wurde im Browser nicht heruntergeladen. Das ist noch kein produktiver Pages-Nachweis dieser neuen Version.

### Öffentlichen Ablauf verschlankt

Der erste produktive Veröffentlichungslauf scheiterte beim Aufbau der zusätzlichen temporären Vollkopie mit „Verschlüsselte Datenbank besteht die Integritätsprüfung nicht“. Der öffentliche Vorlaufexport liest jetzt direkt die ausgewählten Stationstabellen. Er kopiert keine API-Originale in eine verschlüsselte Zwischendatenbank. Die eigentliche vollständige Sicherung und deren Prüfungen bleiben bestehen.

Der Browser lädt kompakte Messreihen mit einmaliger Spaltenliste und nutzt den Cache. SHA-Prüfungen und das Laden der gesamten SQLite-Datei vor einem Download entfallen. Veröffentlichte Datenstände tragen eine Zeitkennung. Der Downloadclient und der Winterwald-Import unterstützen diese Kennung. Gleiche bereits erfolgreich veröffentlichte Archiv-, Freigabe- und Programmstände werden über eine kleine Markierung übersprungen. Die vollständige Testsuite läuft bei Codeänderungen statt bei jeder Veröffentlichung.

Die folgenden Angaben dokumentieren den zuvor geprüften SQLite-Ausgangsstand. Für die Verschlankung bestehen insgesamt 85 lokale Python-Tests sowie je 11 Desktop-/Mobil-Browserprüfungen. Der direkte Export ist mit ausdrücklich synthetischen Beispielen ohne SQLCipher-Zugang, mit echten Nullwerten, Einheiten, Ausschluss privater Gruppen und Stichtagsgrenze geprüft.

### SQLite-Ausgangsstand

Die neue Datenstrecke ist lokal implementiert: SQLCipher-Vollbestand, bytegetreue Wiederherstellung, bestätigte zeitabhängige Feldzuordnungen, öffentlicher SQLite-Auszug, Dashboard und neuer Downloadclient. Die Freigabe umfasst die vier benannten Stationen mit dokumentierten Außenmessreihen. Indoor, Batterie, AD-Rohwerte, Diagnose und unbekannte Zusatzfelder fehlen im öffentlichen Export. Präzise Feldmetadaten sind nicht automatisch freigegeben.

Die Umschaltung ist ausschließlich auf **15.12.2026, 00:00 Uhr Europe/Berlin** festgelegt. Tests frieren die Zeit für das alte Format ausdrücklich vor diesem Stichtag ein und prüfen die genaue Grenze separat. Sie erzeugen keine realen Messdaten.

Lokal bestehen **81 Python-Tests**, darunter echte SQLCipher-Prüfungen mit ausschließlich synthetischen Inhalten: richtige/falsche/fehlende Passphrase, Wiederherstellung aller Datei-Bytes, Herkunft, Null-/Fehlwerte, wiederholter Aufbau, Feldzuordnung, Ausschluss privater Inhalte aus den tatsächlichen Ausgabedateien, Teilstandsfreigabe, SQLite-Download und Versionsbindung. Temporäre lokale Bare-Repositories prüfen Archivwechsel, Wiederaufnahme ohne Releases, ausschließlich verschlüsselte neue Git-Dateien, Aufteilung und Prüfsummen, defekte Sicherungen sowie Erhalt bisheriger Originale.

Zusätzlich bestehen die JavaScript-Prüfungen für Filter, Auflösungs-/Einheitentrennung, Lücken, Verdichtung und CSV-Herkunft sowie **je 11 Browserprüfungen** bei Desktop- und 430-Pixel-Fensterbreite. Alle Dashboarddaten sind ausdrücklich synthetisch. Die Browserprüfung kontrolliert Kacheln, Werte-/Datumswahl, Tabelle, CSV, SQLite-Download und horizontalen Überlauf. Die Workflows wurden als YAML gelesen und ihre Shell-Schritte mit `bash -n` geprüft.

Im benachbarten Winterwald-Projekt wurden der Tabellenimport und die Anleitung an öffentliche SQLite-Auszüge angepasst. Dort bestehen 27 Python-Tests und die R-Integration mit synthetischen alten und neuen Tabellen, Einheiten, Zeitgrenzen und getrennten Herkunftsangaben.

Der damalige Testaufbau unter Linux verwendete SQLCipher, Node und für die Browserprüfung Chrome/Chromium. Diese Befehle gehören zum damaligen Quellstand.

```bash
python -m pip install '.[verschluesselung]'
python -m unittest discover -s tests -v
node tests/pruefe_dashboard.mjs
python tests/pruefe_dashboard_browser.py
```

Eine aktuelle GitHub-Abfrage ausschließlich der Secret-Namen wurde mit HTTP 401 abgewiesen. Die Pages-Abfrage lieferte HTTP 404; bei diesem Zugang lässt sich daraus keine sicher fehlende Pages-Einrichtung ableiten. Es wurden keine Secret-Werte gelesen oder Einstellungen geändert.

**Noch kein produktiver Nachweis dieser Version:** GitHub-Actions-Lauf, neuer Archivsnapshot mit echten Daten, GitHub-Pages-Veröffentlichung, Passphrase-Wiederherstellung durch den Betreiber, tatsächliche Datenmenge/Laufzeit und SQLCipher-Bedienung unter Windows. Ein physischer QField-Test und die Einrichtung von QFieldCloud bleiben ebenfalls offen. Lokale Erfolge werden nicht als Live-Abnahme ausgegeben.

### Frühere Sitzungsnachweise

Die folgenden Einträge dokumentieren vorherige Entwicklungsstände; Aussagen über damalige ZIP-Veröffentlichung und fehlende Einrichtung beschreiben nicht die neue SQLite-Datenstrecke.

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

Der Worker ist auf vollständigen Erstabruf aller vier dokumentierten Auflösungen und inkrementelle Ergänzung umgestellt. Ausschließlich synthetische Tests prüfen die gesamte Aufbewahrung, Auflösungs- und Jahresgrenzen, Wiederaufnahme auf einem neuen Runner aus ZIP-Paketen nach mehrtägigem Ausfall, Lücken trotz jüngerer Abrufe, Teilstände bei Anfragelimit und API-Fehlern, Fortschritt selbst bei nur einer Historienanfrage pro Lauf, unbestätigte fehlgeschlagene Tabellenbildung, alte Manifeste, geänderte Messgruppenauswahl, Messgruppenentdeckung über `device/callbacks`, leere Antworten, abgelaufene Aufbewahrung und gezielte Nachabrufe. Die Zugangstest-Action verwendet nur die Geräteliste und zeigt keine Kennungen. Diese bisherigen Abruf- und Clientprüfungen umfassen 40 lokale Tests; Prüfungen der neuen Archivspeicherung kommen hinzu. Die Workflows werden zusätzlich lokal als YAML eingelesen und ihre Shell-Schritte mit `bash -n` geprüft; dies ersetzt keinen echten GitHub-Actions-Lauf.

Der Betreiber meldet für Michelbach Messwerte seit etwa Anfang Juni. Sein Laufprotokoll zeigt erfolgreiche `5min`-Abrufe ab September und Formatabbrüche bei den gröberen Auflösungen. Im Code war jeder nicht als Objekt gelieferte `data`-Wert ein Abbruch der gesamten Auflösung. Der Parser akzeptiert jetzt ausdrücklich leere Arrays, damit leere Zeiträume vor Stationsbeginn den weiteren historischen Abruf nicht stoppen. Synthetische Beispiele mit angenommenem Beginn am 01.06.2026 prüfen die Fortsetzung für `30min`, `4hour` und `1day` bis zum letzten angefragten Zeitpunkt. Das synthetische Datum bestätigt keinen tatsächlichen Stationsbeginn. Der konkrete Inhalt der fehlerhaften Live-Antworten ist noch nicht geprüft. Die Originalantworten werden unverändert archiviert; fehlendes `data`, `null` und nicht leere Arrays bleiben unbestätigte Formatfehler.

Bei einer erneuten lesenden GitHub-Prüfung war der Zugangstest vom 03.12.2026 (Run-ID `47221596222`) erfolgreich abgeschlossen und der Historienabruf (Run-ID `47222376287`) noch aktiv. Bei dieser Prüfung war noch kein Datenrelease oder Fehlerartefakt verfügbar. Es wurden keine lokalen Live-Abrufe an Ecowitt ausgeführt und keine Schlüssel gelesen. Diese spätere Statusprüfung aktualisiert den zuvor nicht bestätigten Online-Stand; sie bestätigt noch keine vollständige Historie oder fachlich geprüfte Messwerte.

Die lokale Umstellung trennt jetzt stündlichen Abruf und Veröffentlichung: Ein separates Git-Datenrepository sichert Rohantworten, Herkunft, Tabellen und alle neuen Abrufberichte. Nur eine ausdrücklich gestartete Action erzeugt Datenreleases aus einem festgehaltenen Archivcommit. Der bisherige letzte Datenrelease-Stand wird beim ersten Lauf mit Prüfsummen übernommen. Neue Läufe benötigen danach keine Releases für die Wiederaufnahme. Fehlgeschlagene Speicherzugriffe führen nicht zu einem leeren Ersatzarchiv. Git-Konflikte werden ohne erzwungenen Push abgewiesen; bereits gesicherte Originale dürfen nicht verändert oder Archivdateien gelöscht werden. Fehlerartefakte bleiben eine zusätzliche, befristete Sicherung.

Die neuen Integrationstests verwenden ausschließlich synthetische Antworten und temporäre lokale Bare-Repositories. Sie prüfen Wiederaufnahme ohne Releases, getrennte Sicherungscommits, Erhalt alter Rohantworten und deaktivierter Stationen, Import einschließlich Bericht, beschädigte und unvollständige Altbestände, Zugriffsfehler, Schreibkonflikte, Ausschluss fremder Zugangskonfigurationen, unveränderte Dateibytes sowie die ausdrückliche Freigabe von Teilständen. Insgesamt bestehen jetzt 55 lokale Tests. Das ist kein produktiver GitHub- oder Ecowitt-Nachweis. Das Datenrepository, seine Actions-Variable und das zusätzliche Schreibsecret müssen für den Betrieb eingerichtet werden; vorhandene Online-Einstellungen wurden dabei nicht verändert. Ein vollständiger Lauf belegt bearbeitete Anfragen und keine garantierte Vollständigkeit des Messnetzes.


### Feldformulare und Archivziel · 04.12.2026

Die Vorlage beschreibt eine Hub-Installation mit 18 Sensorgruppen, eigenen Sensorpositionen und zeitabhängigen Kanalbelegungen. Die dokumentierte GW3000-Kapazitätsreferenz ist kein Nachweis für eine tatsächlich installierte Ausstattung oder andere Empfängermodelle. Kombisensoren können mehrere Gruppen mit derselben physischen Kennung bedienen. Das Webformular und die QField-Vorlage werden aus derselben Felddefinition erzeugt; Fotos werden als relative Dateien geführt. Die Zuordnungen verändern den Messdatenabruf noch nicht automatisch.

64 lokale Python-Tests bestehen. Ergänzend wurden mit QGIS 3.34/GDAL 20 Tabellen, 36 Beziehungen, 18 Gruppentabs, leere Vorlagen, Formularausdrücke an gültigen Eingaben, vollständige synthetische Gruppenbelegung, JSON-Import/-Export, Doppelimport und verschobene relative Quellen geprüft. JavaScript- und Chrome-Prüfungen verwenden ausschließlich synthetische Installationen; 31 Browserbedingungen einschließlich Erfassung, Änderung, Import, Fehlererhalt, Tabs und horizontaler Breite bestehen bei 430 Pixel Fensterbreite. Eine leere Desktopansicht wurde bei 1440 Pixel visuell geprüft. Der installierbare WHL-Bau enthält die Formularressourcen. QField auf einem echten Mobilgerät, Windows-Bedienung und Live-Kanalzuordnungen sind damit nicht geprüft.

Im tatsächlich gelesenen fehlgeschlagenen GitHub-Lauf 47236095957 kam das Archivziel leer an. Die Verfügbarkeit der gespeicherten Actions-Variable konnte mit den verfügbaren Zugriffsrechten nicht direkt geprüft werden. Der maskiert vorhandene Token war noch nicht gegen das Datenrepository geprüft. Commit 8d15982 wurde auf main gepusht: config/archive.json enthält das vom Betreiber genannte Ziel gisma/ecowitt-data; explizite CLI-Argumente und nicht leere Actions-Variablen haben Vorrang. Ein erfolgreicher Archivzugriff nach dieser Korrektur ist hier noch nicht nachgewiesen.
