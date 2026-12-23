# BC Hydro outage situational awareness dashboard

The live map refreshes every minute using the public outage map feed. The historical collector runs separately via GitHub Actions on a best-effort five-minute schedule and writes aggregate snapshots to the `outage-history` branch only. Render stays on `main` and reads the history archive when the dashboard is opened; no persistent Render disk is required. The archive retention window is 90 days (UTC day files). Older files disappear from the active archive, but historical Git commits may still contain public aggregates.

The trend controls support 1 hour through 90 days, province/region/municipality, outage counts and planned/unplanned customer counts, with CSV exports of the selected series. Regional names are taken from the source when present; otherwise Unknown region. Missing samples are not interpolated. The source does not provide a confirmed cumulative restored-customer total, so that metric remains unavailable. Historical sliders affect only the trend, not the live map. Demo records are never archived.

Collection starts when the workflow first succeeds; there is no backfill. A delayed or failed scheduled run leaves a gap. Check the repository Actions tab for collection health, and the dashboard's last archived timestamp for freshness. GitHub can delay/drop scheduled runs and disable inactive scheduled workflows. Do not rely on this unofficial dashboard as an authoritative operational source; confirm official totals and schema before operational use.

Run locally: `python server.py`. Render start command remains unchanged. Tests: `python -m unittest discover -s tests`.
