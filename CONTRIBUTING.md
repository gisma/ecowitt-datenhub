# Zu Ecowitt Data Hub beitragen

## Fehler melden

Beschreibe das Problem, das erwartete Verhalten und die Schritte zur Reproduktion in den GitHub-Issues des Projekts. Zugangsdaten, Inhalte aus `zugang.json`, private Repository-Tokens und ungekürzte private Koordinaten gehören nicht in Issues oder Pull Requests. [GitHub-Issues](https://github.com/gisma/ecowitt-datenhub/issues).

## Änderungen einreichen

1. Erstelle einen Fork und einen Arbeitsbranch auf Basis von `main`.
2. Führe die Tests mit synthetischen Prüfdaten aus.

   ```bash
   python3 -m unittest discover -s tests -v
   node tests/pruefe_dashboard.mjs
   node tests/pruefe_formular_web.mjs
   ```

3. Die Kernfunktionen nutzen die Python-Standardbibliothek und SQLite. Begründe neue optionale Abhängigkeiten in `pyproject.toml`.
4. Schreibe Quellcode, Docstrings und primäre CLI-Befehle auf Englisch. Pflege bei Oberflächenänderungen die deutschen und englischen Übersetzungen. Die Projektdokumentation ist auf Deutsch. Kennzeichne synthetische Prüfdaten ausdrücklich. [Arbeitsregeln](AGENTS.md).
