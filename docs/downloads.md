# Messdaten herunterladen

Du brauchst als Datennutzer keine Ecowitt-Schlüssel. Die Betreuung veröffentlicht Datenstände ausdrücklich bei Bedarf; stündliche Abrufe erzeugen keine neuen Releases. Der Client lädt weiterhin aus dem Code-Repo des Hubs und benötigt keinen Zugang zu dessen separatem Arbeitsbestand.

1. Öffne die **Releases** des Datenhub-Repos. Der konkrete Link wird nach dem Anlegen des GitHub-Repos im Kurs verlinkt.
2. Wähle den mit der Betreuung vereinbarten Datenstand. Sein Name beginnt mit `data-` und enthält den Zeitpunkt der Bereitstellung.
3. Lade die ZIP-Datei deiner Station und des benötigten Jahres herunter. Die Datei hat beispielsweise das Muster `siefen-wiese-2026.zip`.
4. Entpacke sie in deinen Messdatenordner außerhalb des Kursrepos. Im Archiv steht der Stationsname bereits im Pfad `stations/<Stations-ID>/`.
5. Unter `tables` liegen Tagestabellen; unter `raw` die Originalantworten. `manifest.json` nennt die Station und Prüfsummen aller enthaltenen Dateien.
6. Notiere den verwendeten Release-Namen in deiner Auswertung. Ein späterer Datenstand wird zusätzlich abgelegt, wenn du ihn benötigst.

Für einen vollständigen Bestand über mehrere Jahre lädst du die entsprechenden Jahrespakete. Änderungen des Stationsorts, Messhöhen und Sensorkanäle entnimmst du der Felddokumentation. Die gemessenen Temperaturen müssen nicht von einer Website abgetippt werden.

Bei einem privaten Hub-Repo mit den veröffentlichten Datenreleases benötigst du GitHub-Leserechte. Diese sind von den Ecowitt-Schlüsseln unabhängig.

## Aus einem anderen Projekt gezielt laden

Einmal den Hub-Client aus dem Code-Release herunterladen und installieren. Die Datei heißt `ecowitt_datenhub-0.1.0-py3-none-any.whl`. Sie enthält Python-Code, keine Zugangsdaten und keine Messreihen.

Unter Linux in einer eigenen Python-Umgebung des jeweiligen Projekts installieren (Python ab 3.11 mit `venv` und `pip` erforderlich):

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --no-deps PFAD-ZUR-WHL-DATEI
```

Danach kann jedes Projekt gezielt eine Station laden:

```bash
python3 -m ecowitt_hub laden --repository gisma/ecowitt-datenhub --station DEINE-STATIONS-ID --jahr 2026 --data-root "$HOME/Projektdaten/ecowitt"
```

Stations-ID und Datenordner sind hier Platzhalter. In einem neuen Terminal zuerst erneut `source .venv/bin/activate` im Projektordner ausführen. Für andere Stationen ändert sich `--station`; es wird kein zweiter Worker installiert. `--jahr` kann mehrfach angegeben oder für alle verfügbaren Jahre der ausgewählten Station weggelassen werden. Dieser Client speichert ausdrücklich heruntergeladene Daten lokal; der Betreiberbetrieb des Hubs selbst läuft vollständig auf GitHub.

Beim ersten Aufruf wird der aktuelle veröffentlichte Datenstand ermittelt. Seine konkrete Release-ID wird gespeichert. Weitere Aufrufe derselben Auswahl verwenden diesen Stand. Erst `--aktualisieren` wählt ausdrücklich einen neuen Stand; die frühere Fassung bleibt in einem eigenen Snapshot-Ordner erhalten. Mit `--release data-…` kann direkt ein bestimmter Datenstand vorgegeben werden.

Für öffentliche Hub-Repos ist kein GitHub-Schlüssel nötig. Ein privates Hub-Repo benötigt einen GitHub-Zugang mit Leserecht; der Client kann dafür die ausdrücklich gesetzte Umgebungsvariable `HUB_GITHUB_TOKEN` verwenden. Das ist kein Ecowitt-Schlüssel. Für den Anfängerzugang sind öffentliche freigegebene Datenpakete oder ein von der Betreuung heruntergeladenes Paket der einfachere Weg.

Das Kursrepo `winterwald-palm` enthält nur den Aufruf und eine Stationsauswahl in `config/ecowitt-hub.json`. Der gesamte Download- und Prüfcode verbleibt im installierten Hub-Paket.
