# Den Datenhub auf GitHub betreiben

Der Hub arbeitet vollständig auf GitHub: Ecowitt → temporärer Linux-Runner → dauerhafte Stationsarchive in GitHub Releases. Dein Rechner braucht keine Messdatenablage. Die Sichtbarkeit des Repos bestimmt, wer die Release-Dateien herunterladen kann; bei einem öffentlichen Repo sind die Datenpakete öffentlich.

## 1. Schlüssel jetzt einrichten

Öffne [die Actions Secrets von gisma/ecowitt-datenhub](https://github.com/gisma/ecowitt-datenhub/settings/secrets/actions). Über **New repository secret** legst du diese beiden Einträge an:

| Name | Inhalt |
|---|---|
| `ECOWITT_APPLICATION_KEY` | Dein Ecowitt Application Key |
| `ECOWITT_API_KEY` | Dein Ecowitt API Key |

Die Werte direkt bei GitHub einfügen. Keine Schlüssel in Quellcode, Chat, Workflow-Eingabefelder oder Befehlszeilen schreiben. Bereits in GitHub gespeicherte Secrets lassen sich ersetzen; sie müssen nicht lokal gespeichert werden.

Falls die Schlüssel noch fehlen: Bei [Ecowitt.net](https://www.ecowitt.net/) mit dem Eigentümerkonto anmelden und unter **User Profile** die beiden Schlüssel erstellen. [Ecowitt-Anleitung](https://ecowitt-subgqs9hhsx.gorgias.help/en-US/how-do-i-find-my-app-and-api-keys-564812) · [GitHub: Repository Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

Sobald `.github/workflows/zugang.yml` auf dem Standardbranch liegt, öffne **Actions → Ecowitt-Zugang prüfen → Run workflow**. Diese Action fragt ausschließlich die Geräteliste ab und zeigt die Anzahl der Geräte. Sie veröffentlicht weder Gerätekennungen noch Messdaten. Eine Gerätezuordnung ist für diese Prüfung noch nicht nötig. Ein erfolgreicher Lauf ist erst nach tatsächlicher Ausführung nachgewiesen.

## 2. Die vier Stationen zuordnen

Die von dir benannten Stationen stehen in `config/stations.json`:

| Stations-ID | Name |
|---|---|
| `e-forest-one` | E-Forest One |
| `ws3900a-michelbach` | WS3900A-Michelbach |
| `langendorf-25b` | Langendorf 25B |
| `w1000-wifi23c6` | W1000-WIFI23C6 |

Lege im selben GitHub-Menü das dritte Repository Secret `ECOWITT_DEVICES_JSON` an. Kopiere diese Struktur und ersetze **alle vier Platzhalter** durch die Gerätekennungen aus deinem Ecowitt-Konto:

```json
{
  "e-forest-one": {"mac": "MAC_VON_E_FOREST_ONE"},
  "ws3900a-michelbach": {"mac": "MAC_VON_WS3900A_MICHELBACH"},
  "langendorf-25b": {"mac": "MAC_VON_LANGENDORF_25B"},
  "w1000-wifi23c6": {"mac": "MAC_VON_W1000_WIFI23C6"}
}
```

Die Einträge rechts sind ausdrücklich Platzhalter, keine ermittelten Gerätekennungen. Bei Mobilfunkgeräten kann statt `mac` eine `imei` stehen, pro Station genau eine Kennung. Keine Kennungen im Code hinterlegen.

Die Stationen verwenden zunächst `fields: "all"`, also alle historischen Messgruppen des zugeordneten Geräts. Der Hub fragt die tatsächlich verfügbaren Gruppen über den offiziellen lesenden Endpunkt `device/callbacks` ab und archiviert auch dessen Originalantwort. Wenn ein Gateway mehrere räumliche Stationen versorgt, verwende ausdrücklich ausgewählte, tatsächlich belegte Messgruppen statt `all`. Der Hub ordnet Kanäle nicht automatisch einem Messort zu. Kameramedien sind nicht Bestandteil dieses Messreihenarchivs. Ein Gerätewechsel oder Standortwechsel braucht eine zeitbezogene Zuordnung; die bestehende ID nicht unvermerkt für einen anderen Messort weiterverwenden.

Der Code einschließlich Stationsliste und `.github/workflows/` muss auf GitHub liegen. Bereits vorhandene lokale Änderungen werden durch diese Anleitung nicht automatisch hochgeladen. Die Workflows verwenden den standardmäßigen GitHub-Token; ein eigener GitHub-Schlüssel für den Worker ist nicht nötig.

## 3. Erstabruf starten

1. Öffne [Actions](https://github.com/gisma/ecowitt-datenhub/actions).
2. Wähle **Wetterdaten abrufen → Run workflow** auf dem Standardbranch.
3. Lass Stations-ID, Zeitraum und Auflösung leer. Damit werden alle aktiven Stationen mit sämtlichen verfügbaren historischen Auflösungen bearbeitet.
4. Öffne danach **Releases**. Ein neuer Stand heißt `data-…`; ein noch nicht fertig bearbeiteter Bestand trägt im Titel **Teilstand**.
5. Prüfe `abrufbericht.json`: empfangene Werte, Fehler, noch ausstehende Abrufe und erkannte nicht mehr erreichbare Zeiträume.

Eine lokale Installation und ein lokaler Datenabruf sind dafür nicht erforderlich. Die erste reale Verbindung, Kanalbedeutung, Einheiten und Zeitbezug müssen nach dem ersten tatsächlichen Lauf geprüft werden. Der Quellcode allein bestätigt keine funktionierende Liveverbindung.

## 4. Inkrementellen Betrieb aktivieren

Unter **Settings → Secrets and variables → Actions → Variables → New repository variable** legst du `ECOWITT_HUB_ENABLED` mit Wert `true` an.

Der Zeitplan startet **stündlich zur Minute 17**. Jeder Lauf lädt den vorigen Datenstand und ergänzt dessen fehlende Zeiträume bis zur aktuellen UTC-Zeit. Die historischen Auflösungen werden einzeln angefordert: 90 Tage mit `5min`, 365 Tage mit `30min`, 730 Tage mit `4hour` und 1460 Tage mit `1day`. Alle vier Reihen bleiben mit ihrer jeweiligen Auflösung erhalten. [Ecowitt: Historische Daten](https://doctest.ecowitt.net/device-data-api/getting-device-history-data).

Der letzte Tag am bisherigen Anschluss wird zusätzlich abgefragt, um verspätet gelieferte Werte zu übernehmen. Auch nach mehrtägigen Ausfällen werden noch verfügbare Lücken automatisch ergänzt. Ein Intervall zählt erst dann als bearbeitet, wenn Originalantwort, Herkunft und sämtliche abgeleiteten Tabellen erfolgreich geschrieben wurden. Eine erfolgreiche leere Antwort belegt nur, dass die Anfrage verarbeitet wurde, nicht das Vorhandensein von Messungen.

Alte Archive ohne Erfolgsbestätigung werden einmal erneut abgerufen; vorhandene Originale bleiben erhalten. Bei einer geänderten Messgruppenauswahl wird die verfügbare Historie für diese Auswahl erneut angefordert. Bereits archivierte feinere Daten verfallen nicht mit der Cloud-Aufbewahrungsfrist.

GitHub kann Zeitplanläufe verzögern oder auslassen. Der Bericht nennt erkannte Ausfälle, deren Anschluss bereits außerhalb einer Aufbewahrungsfrist liegt. Solche gelöschten feineren Messwerte kann auch eine gröbere Cloud-Reihe nicht wiederherstellen. [GitHub: Zeitpläne](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

## Was ein Lauf bewahrt

Die Arbeitsdateien liegen ausschließlich im temporären Verzeichnis des GitHub-Runners. Dauerhaft veröffentlicht werden:

- ein ZIP je Station und Kalenderjahr mit allen vorhandenen Rohantworten, Herkunftsdateien und Tabellen;
- `hub-index.json` mit Paketprüfsummen und dem Bearbeitungsstatus;
- `abrufbericht.json` für den jeweiligen Lauf;
- `HINWEISE.txt` zur Bedeutung der Daten.

Der Fortschritt steckt in den Herkunftsdateien innerhalb der Stationspakete und wird mit dem Release wiederhergestellt. Es gibt keinen ausschließlich lokalen Fortschrittsstand. Die regulären Berichte früherer Läufe bleiben bei ihren jeweiligen Releases.

Der Workflow bearbeitet höchstens **500 Historienanfragen pro Lauf**. Reicht das für den Erstbestand nicht, veröffentlicht er einen Teilstand; der nächste Lauf setzt ihn fort. Ein neuer manueller Start setzt ebenfalls fort. Erfolgreich archivierte Intervalle bleiben auch bei einem späteren API-Fehler im veröffentlichten Teilstand erhalten; der Workflow meldet den Abruffehler anschließend als fehlgeschlagen. Ein neuer Stand wird erst nach vollständigem Upload veröffentlicht, vorher bleibt er Entwurf.

Falls selbst Paketbildung oder Veröffentlichung scheitern, sichert die Action die Runner-Daten zusätzlich sieben Tage als Fehlerartefakt. Diese Notfallsicherung wird nicht automatisch zurückgespielt; der nächste Lauf beginnt beim letzten veröffentlichten Release und fragt fehlende Intervalle erneut ab. Bei einem harten Abbruch ohne erreichbare Sicherung gilt ebenfalls der letzte veröffentlichte Stand. Alte Releases und deaktivierte Stationsarchive werden nicht automatisch gelöscht. Durch vollständige Snapshots wächst der Speicherbedarf.

## Worker für eine einzelne Station aufrufen

Bei **Run workflow** kann `station` eine tatsächliche ID aus der Stationsliste enthalten. Ohne Zeitraum ergänzt der Hub deren Historie inkrementell. `cycle` begrenzt den Abruf auf eine Auflösung; leer bedeutet alle vier.

Für einen gezielten Nachabruf `von` und `bis` gemeinsam mit UTC-Versatz angeben, beispielsweise im Format `2026-12-01T00:00:00Z`. `bis` ist exklusiv. Bei explizitem Zeitraum und leerer Auflösung gilt `5min`; bei älteren Zeiträumen eine passende Auflösung wählen. Unpassende Zeiträume werden abgelehnt und nicht stillschweigend vergröbert.

Der freiwillige lokale Betreiberaufruf unter Linux lautet `python3 -m ecowitt_hub abrufen --station DEINE-STATIONS-ID`. Er benötigt Betreiberzugang und schreibt lokal; für den GitHub-Betrieb ist er nicht erforderlich.

## Hub-Client für andere Projekte

Der getrennte Downloadclient lädt ausgewählte Stations-/Jahrespakete aus den GitHub-Releases. Er greift nicht auf Ecowitt zu und benötigt keine Ecowitt-Schlüssel. [Client verwenden](downloads.md).

Ein Git-Tag `v0.1.0` löst den Workflow **Hub-Client bereitstellen** aus. Dieser baut eine WHL-Datei und veröffentlicht sie als Code-Release. Code-Releases werden beim Laden des letzten Wetterdatenstands übersprungen.
