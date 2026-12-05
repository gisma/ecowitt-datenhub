# Unter Windows starten

Diese optionale Anleitung betrifft einen lokalen Betreiberabruf unter Windows. Der reguläre Hub läuft als [GitHub Action unter Linux](github.md) und benötigt keine lokale Messdatenablage. Für den Download im Dashboard brauchst du weder Python noch Ecowitt-Schlüssel. [Öffentliche SQLite- und CSV-Downloads](downloads.md).

Das interaktive Menü unterstützt Deutsch und Englisch (`--lang de|en` oder Menüpunkt 6 zum Umschalten). Alle CLI-Unterbefehle existieren auf Englisch (z. B. `menu`, `collect`, `check-access`, `download`) mit den bisherigen deutschen Aliasen (`menue`, `abrufen`, `zugang-pruefen`, `laden`). Für lokale SQLite-Vollbestände und Feldaufnahmen siehe die [SQLite-Anleitung](sqlite.md).

## 1. Python bereitstellen

1. Öffne [die offizielle Python-Seite für Windows](https://www.python.org/downloads/windows/).
2. Installiere den dort angebotenen **Python Install Manager**. Er verwaltet die Python-Versionen auf deinem Rechner. Python ist das Programm, das den Datenabruf ausführt.
3. Öffne über das Windows-Startmenü **Terminal** oder **PowerShell**. Gib dort einmal ein:

   ```powershell
   py install 3.13
   ```

4. Prüfe anschließend:

   ```powershell
   py -3 --version
   ```

   Es muss eine Python-Version ab 3.11 erscheinen. Für den Hub sind keine Paketinstallationen mit `pip`, kein R und kein QGIS erforderlich. Wenn bereits ein passendes Python mit funktionierendem `py` vorhanden ist, entfällt die Neuinstallation.

Der Installationsweg folgt der [offiziellen Windows-Dokumentation](https://docs.python.org/3/using/windows.html). Der Install Manager und der ältere Python Launcher verwenden teilweise dieselben Befehlsnamen; falls `py install` nicht erkannt wird, liegt noch der ältere Launcher vor. Ein bereits funktionierendes Python ab 3.11 kann direkt verwendet werden.

## 2. Den Projektordner öffnen

Wenn du eine ZIP-Datei des Code-Repos heruntergeladen hast, klicke im Explorer mit rechts darauf und wähle **Alle extrahieren**. Öffne den entpackten Ordner. Dort müssen unter anderem `Start.cmd`, `README.md` und der Ordner `ecowitt_hub` liegen.

Doppelklicke auf `Start.cmd`. Es öffnet sich ein Fenster mit dem Hub-Menü. Lass es während einer Eingabe oder eines Abrufs geöffnet. Der Hub findet seine eigenen Programmdateien über den Projektordner; du musst keine Pfade im Quellcode ändern.

## 3. Ecowitt-Zugang einrichten

1. Öffne [ecowitt.net](https://www.ecowitt.net/) im Browser und melde dich mit dem Eigentümerkonto der Stationen an.
2. Klicke oben rechts auf das Kontosymbol und öffne **User Profile**. Erstelle dort **Application Key** und **API Key**. Das ist keine neue Stationsregistrierung.
3. Wähle im Hub-Menü **1 Zugang einrichten**.
4. Füge den Application Key ein und drücke Enter. Wiederhole dies für den API Key. Bei der Eingabe bleiben die Zeichen unsichtbar.
5. Der Hub fragt die Geräteliste ab. Nur wenn das erfolgreich ist, speichert er den Zugang.
6. Bestätige den vorgeschlagenen Datenordner oder gib einen anderen vollständigen Pfad an, beispielsweise `D:\Wetterdaten\ecowitt-daten`.

Die Zugangseinstellungen liegen im Windows-Benutzerprofil unter `%LOCALAPPDATA%\ecowitt-datenhub\zugang.json`. Das ist eine lokale Datei mit den Schlüsseln, keine verschlüsselte Cloudablage. Sie gehört weder ins Code-Repo noch in ein Datenpaket.

[Ecowitt-Anleitung zur Schlüsselerstellung](https://ecowitt-subgqs9hhsx.gorgias.help/en-US/how-do-i-find-my-app-and-api-keys-564812).

## 4. Die erste Station hinzufügen

1. Wähle **2 Station hinzufügen**.
2. Der Hub zeigt die Geräte deines Kontos. Vergleiche Name und Gerätekennung mit Ecowitt und wähle die passende Nummer.
3. Gib einen kurzen Verzeichnisnamen aus Kleinbuchstaben, Zahlen und Bindestrichen ein. Ein synthetisches Beispiel ist `synthetische-pruefstation`. Dieser Name bleibt für die Station erhalten.
4. Gib den lesbaren Namen ein. Ein synthetisches Beispiel ist `Synthetische Prüfstation`.
5. Übernimm bei einer Station pro Gateway zunächst die Messgruppenauswahl `all`. Wenn ein Gateway Sensoren an verschiedenen räumlichen Standorten empfängt, muss ihre Aufteilung zuerst anhand der tatsächlichen Kanäle festgelegt werden; `all` ordnet nicht automatisch jeden Sensor einem Standort zu.

Wiederhole den Schritt für jede Station. Die lesbaren Namen stehen danach in `config/stations.json`. Die Gerätekennungen bleiben in der lokalen Zugangskonfiguration. Die Stationskonfiguration kann auf GitHub versioniert werden, die Zugangskonfiguration nicht.

## 5. Daten abrufen

Wähle **4 Verfügbare Historie inkrementell ergänzen**. Beim Erstabruf werden alle verfügbaren historischen Auflösungen angefordert, danach fehlende Zeiträume ergänzt. Pro Anfrage zeigt der Hub die Anzahl empfangener Werte. Ein Wert entspricht einer Messgröße zu einem Zeitpunkt, nicht einer vollständigen Stationsmessung.

Öffne anschließend den gewählten Datenordner im Explorer. Unter `stations` hat jede Station ihren eigenen Ordner. Unter `tables` liegen die CSV-Tabellen; unter `raw` die Originalantworten. Die Dateien werden automatisch geschrieben. Du trägst dort keine Wetterwerte von Hand ein.

## Wenn etwas nicht funktioniert

| Meldung | Nächster Schritt |
|---|---|
| Python wird benötigt | Schritt 1 ausführen; danach `Start.cmd` erneut öffnen |
| API Key oder Application Key fehlt | Menüpunkt 1 ausführen |
| Ecowitt ist nicht erreichbar | Browserzugriff und Internet prüfen; später erneut abrufen |
| Ecowitt-API-Fehler mit Nummer | Schlüssel und Eigentümerkonto prüfen; die Fehlernummer kann ohne Schlüssel weitergegeben werden |
| Keine aktive Station | Mindestens eine Station mit Menüpunkt 2 hinzufügen |
| Gerätezuordnung fehlt | Station lokal hinzufügen bzw. auf GitHub das Gerätezuordnungs-Secret ergänzen |
| 0 Werte empfangen | Antwort wurde archiviert, enthält für das Zeitfenster aber keine nutzbaren historischen Zeitreihen; Zeitraum, Messgruppe und Cloudansicht prüfen |

Die automatischen Python- und JavaScript-Tests für `f97a95f` bestanden auch auf Windows-Runnern mit Python 3.11 und 3.13. Die interaktive Bedienung über `Start.cmd` und die QGIS-Installation auf einem konkreten Windows-Rechner sind separate Prüfungen. [GitHub-Testlauf](https://github.com/gisma/ecowitt-datenhub/actions/runs/47454968666).
