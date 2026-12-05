---
title: 'Ecowitt Data Hub: Provenance-Preserving Archiving, Selective Publication, and Time-Dependent Sensor Metadata for Weather Networks'
tags:
  - Python
  - JavaScript
  - environmental monitoring
  - microclimate
  - FAIR data
  - QField
  - SQLite
authors:
  - name: Christoph Reudenbach
    affiliation: 1
affiliations:
  - name: Department of Geography, Philipps-Universität Marburg, Germany
    index: 1
date: 05 December 2026
bibliography: paper.bib
---

# Summary

Ecowitt Data Hub collects historical observations from the official read-only Ecowitt Cloud API v3 and preserves original responses in a separate private Git repository. It publishes selected observations as versioned SQLite releases and serves a bilingual dashboard on GitHub Pages. A shared field schema for QGIS/QField and an offline web form describes sensor deployments and the periods during which their assignments apply. Hosted collection and publication use GitHub Actions. Operators can also use the command-line tools locally to work with field records, build and restore a private SQLite archive, or download a fixed public release.

# Statement of need

A historical weather record contains more than the values displayed by a dashboard. Users need to know which response supplied each observation, which resolution and unit apply, and whether a sensor still occupied the same location at the time of measurement. An API channel alone cannot establish that relationship. A publication process also needs to select weather observations while protecting details such as device identifiers and exact sensor coordinates. Keeping original responses, documenting provenance and offering versioned, machine-readable extracts supports reuse in the sense of the FAIR principles [@wilkinson2016].

The software addresses these requirements for monitoring and teaching workflows that use Ecowitt Cloud devices. It separates private collection from data release so that analysts can retrieve a fixed public dataset without credentials for the Ecowitt account or the private archive. Operators document and verify sensor assignments separately. A value marked `received` records a finite numeric value from the API and conveys no assessment of measurement quality.

# State of the field

WeeWX provides a weather-station data collection and reporting system, and the Home Assistant Ecowitt integration receives data sent by the station through a configured callback [@weewx; @homeassistant]. Ecowitt Data Hub uses the official cloud history endpoint [@ecowitt_history]. Its scope is the preservation of retrieved responses, controlled release of historical observations and association of those observations with time-bounded field records. Its dashboard adapts the `sql.js-httpvfs` approach for reading SQLite files hosted on a static website [@phiresky2021].

# Architecture and implementation

## Collection and provenance

The collection workflow plans requests separately for `5min`, `30min`, `4hour` and `1day` using the respective cloud retention windows. It fills gaps, revisits a recent covered interval and commits saved progress to a separate private data repository. The archive stores unmodified successful JSON responses, request manifests and derived daily CSV tables under station-specific directories. SHA-256 digests link table rows to original responses. Manifests record request parameters and exclude API credentials. The Git save procedure verifies archive paths and refuses changes to existing raw files. The archive uses ordinary Git files, and the local full database uses standard SQLite. A first run can import an older ZIP data release, while subsequent runs use the working archive. An optional `rclone` step mirrors the working archive after a successful Git save.

## Publication and reproducible access

`config/freigabe.json` selects public stations and series. The `outdoor_measurements` mode uses a catalog of outdoor fields, including supported soil measurements. An optional `exclude_fields` list removes exact API fields or groups selected by a prefix ending in `.*`. The catalog omits indoor measurements, battery status and diagnostic channels. Operators can select explicit series and cycles. They can also release a restricted set of confirmed deployment attributes for an explicit series. Releasing coordinates requires both coordinates and the temporal bounds. API response files are kept in the private archive.

The exporter reads selected station tables and retrieves their units from the corresponding original responses. It creates a new SQLite database with `measurements` keyed by series, resolution and UTC time, alongside a JSON index. GitHub Actions publishes these as release assets and deploys a static site. Pending or failed requests in the latest collection report cause the workflow to skip publication unless an operator explicitly permits a partial release. The dashboard queries SQLite in a web worker with HTTP range requests. The display offers UTC and the local browser time zone, while date filters and exports use UTC. The Python download client pins a selected release until an update is requested.

## Time-dependent field records

Schema v3 defines the same fields for the generated QGIS project, GeoPackage and web form. The forms describe gateway installations, sensor locations, mounting heights or depths, deployment intervals and evidence linking sensors to cloud fields. QField can be used offline with the prepared project [@qfield]. The private SQLite view `assigned_observations` joins observations to confirmed mappings and deployments within their validity intervals. This assignment depends on the recorded evidence and does not change the cloud collection configuration.

`sync-field` validates an input JSON or GeoPackage and updates the station's `installation.json` in the local archive. It records the source filename and SHA-256 digest and retains relative photo paths and digests. The replacement of an existing JSON file is atomic. Original recordings and referenced photos can be mirrored separately with a configured `rclone` remote. Git receives the normalized JSON through a separate archive save.

# Verification and current deployment

At commit `f97a95f`, the 87 Python tests and both JavaScript test scripts passed on Ubuntu and Windows with Python 3.11 and 3.13. Local tests used synthetic API responses, temporary Git repositories and synthetic field records to exercise resume behavior, byte preservation, filtering and recovery after a failed field-record replacement. A supplemental PyQGIS/GDAL test exercised the generated relationships and JSON exchange. Headless-browser tests exercised range requests and the field form with synthetic data. [Source revision](https://github.com/gisma/ecowitt-datenhub/tree/f97a95faab7f217e537ca72247ca451feb5ff088) · [GitHub Actions test matrix](https://github.com/gisma/ecowitt-datenhub/actions/runs/47454968666).

On 5 December 2026, the same commit completed a production collection and Git archive save, followed by a public SQLite release and deployment to GitHub Pages. The public index reported `complete`, and the SQLite file responded to an HTTP range request. The status describes the collection report. The optional Drive mirror was skipped in that run. Physical QField device testing, field confirmation of deployment assignments and restoration from a live Drive mirror remain outside this verification. [Collection run](https://github.com/gisma/ecowitt-datenhub/actions/runs/47455451631) · [Publication run](https://github.com/gisma/ecowitt-datenhub/actions/runs/47455546657) · [Public data release](https://github.com/gisma/ecowitt-datenhub/releases/tag/data-20261205T003734Z-47455546657-1).

# References
