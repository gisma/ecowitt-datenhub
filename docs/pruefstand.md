# Prüfstand · 03.12.2026

Der Hub ist als eigenständiges Code-Repo vorbereitet. Die Stationsliste ist leer. Es wurden weder echte Stationen erfunden noch Kontozugang oder Live-Messungen behauptet.

Die lokale Testsuite prüft mit synthetischen API-Antworten: mehrseitige Gerätelisten, Abrufabstände, sichere Fehlermeldungen, ausschließlich lesende Endpunkte, unveränderte Originalantworten, Trennung mehrerer Stationen, fehlende Werte und echte Nullwerte, UTC-/Intervallgrenzen, geänderte Werte und unterschiedliche Auflösungen, Paketbildung und Wiederherstellung sowie beschädigte und unzulässige ZIP-Pfade. Ein durchgängiger Abruf-/Archivtest verwendet einen ersetzten lokalen API-Client und verbindet keine echten Konten.

Ausführen:

```text
python -m unittest discover -s tests -v
python -m ecowitt_hub status
```

GitHub Actions enthält eine Testmatrix für Windows und Linux mit Python 3.11 und 3.13. Diese entfernten Läufe sind erst nach Veröffentlichung und Ausführung nachgewiesen. Das Windows-Startmenü ist vorbereitet; eine Bedienprüfung auf einem realen Windows-Rechner steht aus.

Für den Livebetrieb fehlen noch: tatsächliche Stationsnamen und Gerätezuordnung, beide Ecowitt-Schlüssel, ein erfolgreicher kleiner Datenabruf, Kontrolle von Kanälen/Einheiten/Zeitbezug sowie GitHub-Repo und Actions Secrets. Der tägliche Zeitplan ist standardmäßig deaktiviert. Die verwendeten offiziellen Schnittstellen wurden dokumentiert; ihre aktuelle Live-Verfügbarkeit ist damit nicht bestätigt.

Die Quellen sind im README und den jeweiligen Anleitungen verlinkt. Softwarelizenz: MIT. Eine Lizenz für veröffentlichte eigene Messdaten wird vom Dateninhaber festgelegt; die Softwarelizenz erklärt fremde oder eigene Wetterdaten nicht automatisch zu frei verwendbaren Daten.
