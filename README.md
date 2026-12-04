# Ecowitt Data Hub

Archive the history of Ecowitt weather stations with **GitHub Actions**. The hub collects incrementally, preserves original API responses and records where the derived data comes from. It runs without a dedicated server and keeps weather data in a separate repository.

An explicit publication policy controls the **public SQLite database, dashboard and downloads**. This deployment publishes documented outdoor measurements from E-Forest One, WS3900A-Michelbach, Langendorf 25B and W1000-WIFI23C6. The public export excludes indoor readings, battery status and diagnostics. Exact sensor locations require a separate release decision. Device identifiers and photographs stay in the private archive.

[Create your own data hub](https://github.com/gisma/ecowitt-datahub-template) · [English setup guide](docs/setup-en.md) · [Public weather dashboard](https://gisma.github.io/ecowitt-datenhub/dashboard/) · [Field recording form](https://gisma.github.io/ecowitt-datenhub/)

## Setup and operation

1. Set up your own Ecowitt credentials and private archive. [English setup guide](docs/setup-en.md).
2. Add the Actions secret `ECOWITT_DATABASE_PASSPHRASE` and keep the passphrase in a password manager.
3. Run **Collect weather data**. Set `ECOWITT_HUB_ENABLED=true` to schedule collection at minute 17 of each hour.
4. To publish readings, review `config/freigabe.json`, select **GitHub Actions** as the publishing source in **Settings → Pages**, and run **Publish public weather data**. With `"automatic": true` in `config/publication.json`, successful collections on the default branch trigger publication. Publishing a partial collection requires explicit approval in a manual run.

New installations created from the template encrypt the private archive from the first collection. This existing deployment switches to encrypted SQLCipher snapshots at **00:00 Europe/Berlin on 15 December 2026**. The switch applies to archives saved from that point onward, including newly collected historical measurements. Previously stored legacy snapshots are retained. The save operation fails if encryption fails or the passphrase is missing.

[GitHub operation (German)](docs/github.md) · [SQLite, publication policy and recovery (German)](docs/sqlite.md) · [Download instructions (German)](docs/downloads.md)

## Data flow

```text
Ecowitt Cloud → incremental collection → complete private archive
                                                   │
                                         public release policy
                                                   │
                                         public SQLite extract
                                                   │
                                          dashboard and downloads
```

The private archive contains original responses, derived tables, reports, provenance and any documented sensor deployments. Encrypted snapshots are stored under `sealed/`. Checksummed chunks reassemble into one SQLCipher database. The temporary plaintext working copy stays on the GitHub runner. When a recovery artifact can be produced and verified after a failure, it is encrypted.

The dashboard offers station and measurement selection, charts, day, week and month views, a measurement table, and CSV and SQLite downloads. It displays the latest archived data. Units come from the original responses. Missing units remain unknown.

The exporter builds a fresh SQLite database from permitted readings. The dashboard queries that database in the browser. Indexed time ranges and HTTP range requests limit transfers to the database pages needed for the current view. An identical archive and code version is skipped after successful publication. The download client also supports older public ZIP releases.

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

## Field recording

The [web form](web/index.html) and [QField project files](templates/qfield/) document gateways, sensor locations and deployment periods. The device reference helps identify models. Confirm the actual device and channel in the field. The interface labels are currently in German. [QField guide (German)](docs/qfield.md).

Keep JSON records and photographs outside the code repository. Use `python -m ecowitt_hub.database feldaufnahme` to import reviewed records into the private archive. Confirmed device, channel and cloud-field assignments connect measurements to sensor locations. Use QFieldSync or QFieldCloud separately if your workflow requires it. [Field record import (German)](docs/sqlite.md#feldaufnahmen-übernehmen).

## Development

```bash
python -m pip install '.[verschluesselung]'
python -m unittest discover -s tests -v
node tests/pruefe_dashboard.mjs
node tests/pruefe_formular_web.mjs
```

The SQLCipher dependency is used by encrypted archive operations and their tests. The public download client uses the Python standard library. Tests use synthetic inputs. [Test history and limits (German)](docs/pruefstand.md).

The `winterwald-palm` course project uses the installed download client with its own station selection. The client pins the selected release until explicitly updated. Public downloads require no Ecowitt credentials.

[MIT License](LICENSE) · [SQLCipher](https://www.zetetic.net/sqlcipher/sqlcipher-api/) · [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)
