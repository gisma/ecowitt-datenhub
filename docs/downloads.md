# Messdaten herunterladen

Für öffentliche Daten brauchst du keine Ecowitt-Schlüssel und keine Datenbank-Passphrase.

1. Im Dashboard die Station wählen. Die Kacheln zeigen deren freigegebene Messgrößen.
2. Eine Messgröße, Auflösung und gegebenenfalls den Zeitraum wählen. Die Zeiten stehen in UTC.
3. **Auswahl als CSV** lädt genau diese Auswahl. **SQLite herunterladen** lädt den gesamten öffentlichen Auszug mit allen freigegebenen Stationen.
4. Datei außerhalb des Kurs-/Code-Repos ablegen. Die Datenversion für die Auswertung festhalten.

Die öffentliche Datenbank heißt `public-<Datenstand>.sqlite3` und liegt zusätzlich mit `public-index.json` in einem versionierten `data-…`-Release des Code-Repos. Ein übliches SQLite-Werkzeug kann sie ohne Passphrase öffnen. Der Index nennt Datenstand und letzten Abruf. Nicht freigegebene Inhalte sind in dieser Datei nicht enthalten. Die vollständige verschlüsselte Betreiber-Datenbank ist ein anderes Produkt.

Das Dashboard zeigt einen gespeicherten Stand. Ausfälle oder noch ausstehende Anfragen führen standardmäßig zu keiner neuen Veröffentlichung. Eine manuell freigegebene unvollständige Fassung ist als Teilstand erkennbar.

## Aus einem anderen Projekt gezielt laden

Der Client dieser Implementierung versteht öffentliche SQLite-Releases und bestehende ZIP-Vorlaufreleases. Eine neue WHL muss aus diesem Quellstand gebaut oder als Code-Release bereitgestellt werden; ein schon früher installierter Client erhält die Änderung nicht automatisch.

In der Python-Umgebung des Projekts installieren, beispielsweise unter Windows:

```powershell
py -m pip install PFAD-ZUR-NEUEN-WHL-DATEI
py -m ecowitt_hub laden --repository gisma/ecowitt-datenhub --station langendorf-25b --jahr 2026 --data-root C:\Projektdaten\ecowitt
```

Der WHL-Pfad und Datenordner sind Platzhalter. Unter Linux entsprechend `python` aus einer aktivierten eigenen Python-Umgebung verwenden. Für den öffentlichen Download ist die Zusatzabhängigkeit `verschluesselung` nicht nötig.

Der Client lädt den öffentlichen SQLite-Auszug und verwendet bereits geladene Stände erneut. Daraus erzeugt er Tagestabellen ausschließlich für die gewählten Stationen und Jahre. Die heruntergeladene öffentliche SQLite-Datei bleibt als Herkunft erhalten; sie kann auch weitere öffentlich freigegebene Stationen enthalten. Die Analyseauswahl ist davon getrennt.

`--jahr` kann mehrfach angegeben oder für alle verfügbaren Jahre weggelassen werden. Nach dem ersten Aufruf wird die konkrete Release-ID festgehalten. Dieselbe Auswahl verwendet diesen Stand weiter; erst `--aktualisieren` wählt einen neuen. Mit `--release data-…` lässt sich ein vereinbarter Stand direkt vorgeben. Frühere Snapshots bleiben bestehen.

Die neuen Tabellen enthalten `timestamp_utc`, das freigegebene API-Feld `field`, `value`, `unit_id`, `unit`, `cycle`, `qc` und `public_version`. `messgroessen.json` nennt die freigegebenen Messreihentitel. Die Herkunft `public_version` ist die Zeitkennung des veröffentlichten SQLite-Auszugs; sie ist ausdrücklich kein Verweis auf eine private API-Rohantwort.

Die vorhandenen ZIP-Vorlaufreleases bleiben lesbar. Ihre Tabellen tragen weiterhin `source_sha256` mit Bezug auf die dort mitgelieferten Originalantworten. Die Formate werden nicht durch erfundene Herkunftskennungen vereinheitlicht.

Das Kursprojekt `winterwald-palm` ruft den Client auf und hält die Stationsauswahl in `config/ecowitt-hub.json` beziehungsweise im Aufrufskript fest. Für eine andere Station die Auswahl ändern, keinen weiteren Worker installieren. Sensorstandorte, Messhöhen und zeitliche Zuordnungen müssen für wissenschaftliche Analysen zusätzlich fachlich bestätigt sein.
