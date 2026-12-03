# Messdaten herunterladen

Du brauchst als Datennutzer keine Ecowitt-Schlüssel.

1. Öffne die **Releases** des Datenhub-Repos. Der konkrete Link wird nach dem Anlegen des GitHub-Repos im Kurs verlinkt.
2. Wähle den mit der Betreuung vereinbarten Datenstand. Sein Name beginnt mit `data-` und enthält den Zeitpunkt der Bereitstellung.
3. Lade die ZIP-Datei deiner Station und des benötigten Jahres herunter. Die Datei hat beispielsweise das Muster `siefen-wiese-2026.zip`.
4. Entpacke sie in deinen Messdatenordner außerhalb des Kursrepos. Im Archiv steht der Stationsname bereits im Pfad `stations/<Stations-ID>/`.
5. Unter `tables` liegen Tagestabellen; unter `raw` die Originalantworten. `manifest.json` nennt die Station und Prüfsummen aller enthaltenen Dateien.
6. Notiere den verwendeten Release-Namen in deiner Auswertung. Ein späterer Datenstand wird zusätzlich abgelegt, wenn du ihn benötigst.

Für einen vollständigen Bestand über mehrere Jahre lädst du die entsprechenden Jahrespakete. Änderungen des Stationsorts, Messhöhen und Sensorkanäle entnimmst du der Felddokumentation. Die gemessenen Temperaturen müssen nicht von einer Website abgetippt werden.

Bei einem privaten Datenrepo benötigst du GitHub-Leserechte. Diese sind von den Ecowitt-Schlüsseln unabhängig.
