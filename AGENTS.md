# Arbeitsregeln

- Dokumentation auf Deutsch. Keine erfundenen Stationen, Messwerte oder Live-Prüfungen.
- Synthetische Prüfdaten ausdrücklich kennzeichnen.
- Messdaten außerhalb des Code-Repos; Stationen in getrennten Verzeichnissen archivieren.
- Unveränderte API-Antworten aufbewahren. Tabellen sind abgeleitete Produkte mit Herkunft.
- API-Schlüssel ausschließlich in der lokalen Zugangskonfiguration außerhalb des Repos oder als GitHub Actions Secrets. Keine Schlüssel in URLs, Konsolenausgaben, Logs, Manifesten oder Releases veröffentlichen.
- Nur offizielle lesende Ecowitt-Endpunkte verwenden. Gerätezuordnung und Kanalbedeutung nicht raten.
- Provisorische und geänderte Standorte benötigen zeitbezogene Zuordnungen; ein Cloud-Kanal allein ist kein Messort.
- Änderungen an Abruf- und Archivlogik an aussagekräftigen lokalen Beispielen testen.
