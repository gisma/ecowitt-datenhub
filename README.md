# Ecowitt Data Hub

Archive the history of Ecowitt weather stations with **GitHub Actions**. The hub collects incrementally, preserves original API responses and records where the derived data comes from. It runs without a dedicated server and keeps weather data in a separate **private Git repository**.

An explicit publication policy (`config/freigabe.json`) controls the **public SQLite database, dashboard and downloads**. This deployment publishes documented outdoor measurements from E-Forest One, WS3900A-Michelbach, Langendorf 25B and W1000-WIFI23C6. The public export excludes indoor readings, battery status, diagnostics, and any channels opted out via `exclude_fields`. Exact sensor locations require a separate release decision. Device identifiers and photographs stay in the private archive.

[Create your own data hub](https://github.com/gisma/ecowitt-datahub-template) · [English setup guide](docs/setup-en.md) · [Public weather dashboard](https://gisma.github.io/ecowitt-datenhub/dashboard/) · [Field recording form](https://gisma.github.io/ecowitt-datenhub/)

## Setup and operation

1. Set up your own Ecowitt credentials and separate private data repository. [English setup guide](docs/setup-en.md).
2. Run **Collect weather data**. Set `ECOWITT_HUB_ENABLED=true` to schedule collection at minute 17 of each hour.
3. To publish readings, review `config/freigabe.json` (including optional `exclude_fields` opt-outs), select **GitHub Actions** as the publishing source in **Settings → Pages**, and run **Publish public weather data**. With `"automatic": true` in `config/publication.json`, successful collections on the default branch trigger publication. Runs with pending or failed requests are skipped automatically during multi-run backfills unless manually approved with `teilstand`.

The private archive stores plaintext per-station files directly under `data/` (`data/stations/...`, `data/reports/...`, `data/field/...`) with `.gitattributes` byte preservation (`* -text`), readable Git diffs, and Git delta compression. Binary field photographs are explicitly excluded from Git (`data/field/<station_id>/installation.json` retains photo filenames and SHA-256 hashes) so the Git history stays lightweight over a 5-year runtime. When the optional Actions secret `RCLONE_CONFIG_GDRIVE_TOKEN` is configured, each collection run also mirrors `data/` to Google Drive (`gdrive:ecowitt-datenhub-backup/data`).

[GitHub operation (German)](docs/github.md) · [SQLite, publication policy and recovery (German)](docs/sqlite.md) · [Download instructions (German)](docs/downloads.md)

## Data flow

```text
Ecowitt Cloud → incremental collection → private Git archive (data/, photo-free)
                                                    ├──► optional rclone backup (Google Drive)
                                                    │
                                          public release policy
                                       (allowlist + exclude_fields)
                                                    │
                                          public SQLite extract
                                                    │
                                    DE/EN dashboard and CSV/SQLite downloads
```

The private archive contains unmodified original API responses (`raw/`), derived daily CSV tables (`tables/`), collection reports (`reports/`), provenance, and reviewed photo-free field metadata (`field/<station_id>/installation.json`). Existing raw originals are immutable and cannot be modified or deleted by the save workflow.

The dashboard supports **DE | EN** language switching and **UTC / local time** display while keeping UTC storage, date filters, CSV exports, and SQLite downloads. It offers station and measurement selection, charts, day, week and month views, a measurement table, and CSV and SQLite downloads. Units come from the original responses; missing units remain unknown.

The exporter builds a fresh SQLite database directly from permitted readings in `data/`. The dashboard queries that database in the browser via indexed time ranges and HTTP range requests. An identical archive and code version is skipped after successful publication. The download client also supports older public ZIP releases.

## Collection and provenance

The first run collects the history available from Ecowitt. Later runs fill gaps and recheck the most recent covered day. The four resolutions are stored separately.

| Resolution | Documented cloud retention |
|---|---:|
| `5min` | 90 days |
| `30min` | 365 days |
| `4hour` | 730 days |
| `1day` | 1,460 days |

The hub uses official read-only Ecowitt endpoints. The `device/callbacks` response is archived alongside the historical responses. Camera media is outside the measurement archive. Sensor-to-site assignments require their own evidence and validity periods.

A run processes at most 500 historical requests and saves completed work. GitHub may delay scheduled runs. The API can only return history within its retention window. Use the collection report to distinguish a successful run from a complete, validated time series. [Ecowitt API](https://doctest.ecowitt.net/) · [History endpoint](https://doctest.ecowitt.net/device-data-api/getting-device-history-data).

## Field recording (QField v3 & Web Form)

The [QField project files](templates/qfield/) (`feldaufnahme.gpkg` + `feldaufnahme.qgs`) are the primary offline field tool for remote sites (e.g., forests with Mini-DGPS and no mobile network). The [web form](web/index.html) provides an offline/desktop review and editing interface. Both share **schema v3** from `ecowitt_hub/formular_schema.json`, including device sticker scans, label photos, and assignment verification fields, and support **DE | EN** labels (`--lang de|en` for QField generation and a live `DE | EN` toggle in the web form). [QField guide (German)](docs/qfield.md).

Keep JSON records, GeoPackages, and photographs outside the code repository. Use `ecowitt-hub sync-field` (alias: `feld-sichern`, or `python -m ecowitt_hub.database sync-field`) to update photo-free `data/field/<station_id>/installation.json` (with SHA-256 photo hashes) for Git and—whenever `rclone` is configured—automatically sync the raw `.gpkg`/`.json` and binary photos (`fotos/`) to `<remote>/field/<station_id>/` (default: `gdrive:ecowitt-datenhub-backup`). Confirmed device, channel and cloud-field assignments connect measurements to sensor locations. [Field record sync & rclone setup (German)](docs/sqlite.md#feldaufnahmen-übernehmen-und-medien-via-rclone-sichern).

## Development & CLI

All Python CLI tools provide English primary subcommands and flags (e.g. `ecowitt-hub menu`, `collect`, `check-access`, `download`) while retaining German aliases (`menue`, `abrufen`, `zugang-pruefen`, `laden`) for backward compatibility. The interactive menu supports DE/EN switching (`--lang de|en` or menu option 6).

```bash
python -m unittest discover -s tests -v
node tests/pruefe_dashboard.mjs
node tests/pruefe_formular_web.mjs
```

No third-party Python dependencies are required for core archiving, local SQLite builds, public exports, or public downloads (standard library only; `qfieldcloud` is an optional extra). Tests use synthetic inputs. [Test history and limits (German)](docs/pruefstand.md).

The `winterwald-palm` course project uses the installed download client with its own station selection. The client pins the selected release until explicitly updated. Public downloads require no Ecowitt credentials.

[MIT License](LICENSE) · [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)
