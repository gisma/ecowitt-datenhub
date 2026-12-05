# Ecowitt Data Hub

Archive the history of your Ecowitt weather stations with GitHub Actions. The hub keeps the original read-only Ecowitt API responses and writes derived tables with their provenance. The full archive lives in a separate private repository. You can optionally publish selected measurements to GitHub Pages and offer CSV and SQLite downloads.

## 1. Create your repositories

Open the template on GitHub and select **Use this template → Create a new repository**. This creates your code repository. Create a second, **private** repository for your data and initialize it with a README on `main`. [Ecowitt Data Hub template](https://github.com/gisma/ecowitt-datahub-template).

In the code repository, open **Settings → Secrets and variables → Actions**. Add the following variable and secrets.

| Type | Name | Value |
|---|---|---|
| Variable | `ECOWITT_ARCHIVE_REPOSITORY` | Your private data repository as `OWNER/REPOSITORY` |
| Secret | `ECOWITT_ARCHIVE_TOKEN` | A fine-grained GitHub token for the private data repository with **Contents: Read and write** |
| Secret | `ECOWITT_APPLICATION_KEY` | The application key from your Ecowitt account |
| Secret | `ECOWITT_API_KEY` | The API key from the account that owns the station |
| Secret | `ECOWITT_DEVICES_JSON` | A JSON object mapping each station ID to its device |
| Secret (optional) | `RCLONE_CONFIG_GDRIVE_TOKEN` | Google Drive OAuth token JSON from `rclone config` for automated off-Git backup |

Enter credentials and device identifiers as secrets in GitHub or in the local credentials file outside the repository. [Ecowitt keys](https://ecowitt-subgqs9hhsx.gorgias.help/en-US/how-do-i-find-my-app-and-api-keys-564812) · [GitHub Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

## 2. Add your first station

Edit `config/stations.json` in the code repository. Replace the placeholder ID and display name. Use lowercase letters, digits and hyphens in the ID.

```json
{
  "schema_version": 1,
  "stations": [
    {"id": "your-station-id", "name": "Your station name", "enabled": true, "fields": "all"}
  ]
}
```

Set `ECOWITT_DEVICES_JSON` with the same station ID and the device identifier shown in your Ecowitt account. Use exactly one of `mac` or `imei` per station. The example uses a placeholder.

```json
{
  "your-station-id": {"mac": "REPLACE_WITH_YOUR_DEVICE_MAC"}
}
```

`fields: "all"` applies to the private archive. The publication settings select public measurements separately. A device channel identifies a data stream. A recording location is documented separately and can change over time.

## 3. Run and check the first collection

1. In **Actions**, enable workflows if prompted. Run **Check Ecowitt credentials**. This checks access to the account's device list.
2. Run **Collect weather data**. Leave the station, time range and resolution blank to collect the available history for all active stations. The history is limited by the Ecowitt API retention period.
3. Check that the **Save collected data** step succeeded and that the private data repository has a new commit under `data/`. Each additional run resumes incrementally from the saved files in `data/`.
4. To schedule hourly collection at minute 17, set the Actions repository variable `ECOWITT_HUB_ENABLED` to `true`. GitHub may delay scheduled runs.

Run the collection workflow again to continue a large initial backfill. Each run processes up to 500 history requests and preserves completed work.

## 4. Optionally publish a dashboard

The template starts with an empty public selection and automatic publication turned off.

1. Edit `config/freigabe.json`. Set `station_id` to the ID you configured. Pick a `public_id` and display `name` suitable for a public website. `outdoor_measurements` includes the documented outdoor measurements available for that station, including supported soil sensors. The exporter excludes indoor, battery and diagnostic fields. Use optional `exclude_fields` to opt out specific API fields (e.g. `"temp_and_humidity_ch1.temperature"`) or channel prefixes (e.g. `"soil_ch3.*"`). The example uses placeholders.

   ```json
   {
     "schema_version": 1,
     "stations": [
       {
         "station_id": "your-station-id",
         "public_id": "public-station-id",
         "name": "Public station name",
         "series": "outdoor_measurements",
         "exclude_fields": ["soil_ch3.*"]
       }
     ]
   }
   ```

2. In your code repository select **Settings → Pages → Build and deployment → Source → GitHub Actions**. [Set the publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).
3. Run **Publish public weather data** and open the Pages URL reported by the deployment. Open the dashboard link or append `/dashboard/` to that URL. Check the station list, date range, `DE | EN` language switch, UTC/local display toggle, and CSV download. The dashboard reads the public SQLite file in the browser and offers day, week and month views.
4. For automatic updates after successful collections, set `"automatic": true` in `config/publication.json`. Leave it at `false` for manual releases. Runs whose latest report still has pending or failed requests are skipped cleanly during backfills unless partial publishing is requested manually.

Both the dashboard and the field form support **DE | EN** language switching. The offline QField project files in `templates/qfield/` (`feldaufnahme.gpkg` + `feldaufnahme.qgs`) and the web form share **schema v3** (including sensor label scans and assignment verification). Store field records and photographs outside the code repository; Git stores only photo-free `data/field/<station_id>/installation.json` (with SHA-256 photo hashes).

## 5. Optional Google Drive backup (`rclone`)

1. Run `rclone config` locally to create a Drive remote named `gdrive`. Use rclone's default OAuth client for the Actions workflow, which supplies the Drive type, scope and token. Store only the value of the remote's `token` setting in the Actions secret `RCLONE_CONFIG_GDRIVE_TOKEN`. When set, the workflow mirrors `data/` to `gdrive:ecowitt-datenhub-backup/data` after a successful Git save. [rclone Drive configuration](https://rclone.org/drive/).
2. To mirror the original field recording and referenced photos separately, run the local field update with the photos available at their recorded relative paths.
   ```bash
   python -m ecowitt_hub sync-field --installation /path/to/feldaufnahme.gpkg --data-root /path/to/archive/data
   ```
   This replaces the station's `installation.json` atomically and updates the media mirror if the remote is configured. The command writes the local archive file. A subsequent Git operation is needed to commit it.

Both mirrors use `rclone sync`. Files missing from the source can be removed from the destination. Keep any historical copies separately. [rclone sync documentation](https://rclone.org/commands/rclone_sync/).

## Tests

Use Python 3.11 or later and Node.js. No external Python packages are required. The tests use synthetic fixtures and run without a live station.

```bash
python -m unittest discover -s tests -q
node tests/pruefe_dashboard.mjs
node tests/pruefe_formular_web.mjs
```

The code is available under the [MIT License](../LICENSE). [Ecowitt API documentation](https://doctest.ecowitt.net/).
