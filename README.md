# Jams 24-hour guide for Nuvio

Feed: **https://sudosynth.github.io/nuvio-jams-guide/jams.xml.gz**

In Nuvio, edit the existing Jams source under Live TV settings, set **Custom EPG URL** to the feed above, save changes, then refresh the guide/channels. Keep the existing playlist, transport, and User-Agent settings.

This feed retains every upstream channel definition and programmes overlapping the previous six hours through the next 24 hours. Channel availability still depends on the original guide and playlist matching; it does not create missing listings or alter video playback.

The source is the public [Jams guide from Curated M3U Repository](https://github.com/ferteque/Curated-M3U-Repository), specifically `epg2.xml.gz`. Programme data belongs to its respective sources. This repository only processes programme metadata. It contains no playlist, provider credentials, media streams, debrid keys, or device certificates.

## Refreshing and reliability

GitHub Actions fetches, validates, and publishes the guide at minute 17 of every even UTC hour. GitHub Pages serves the resulting file without a Mac or home server. The schedule is approximate: GitHub may delay scheduled runs. The Apple TV downloads the feed on its own guide-refresh cycle; updating the hosted file does not push a refresh to the TV.

The build refuses empty, stale, malformed, oversized, or excessively populated output. It preserves the last successful Pages deployment on failure. It never silently shortens the requested 24-hour horizon. Caps of 120,000 programmes and 120 MiB expanded XML leave headroom under Nuvio's parser limits.

The [status page](https://sudosynth.github.io/nuvio-jams-guide/) shows the last refresh and requested window. [Actions](https://github.com/SudoSynth/nuvio-jams-guide/actions) contains failure details and a **Run workflow** control. GitHub workflow failure notifications follow the account's notification settings. Neither schedule nor upstream availability is guaranteed.

After a successful deployment, `health.json` records one successful run per UTC day. This provides a compact activity trail and keeps the repository active, avoiding the 60-day inactivity cutoff for public scheduled workflows. Large generated guides are deployed as short-lived Pages artifacts and never committed to Git history. No desktop automation or persistent Mac service is used.

## Local validation

Python 3.10+ and curl are sufficient; there are no third-party Python dependencies.

```sh
python3 -m unittest -v
python3 build_guide.py
```

Optional local input: `python3 build_guide.py --source /path/to/epg2.xml.gz`.

The generated `public/` directory is ignored by Git and contains only the compressed guide, status JSON, and a status page. Standard public-repository GitHub Actions runners and public Pages hosting use GitHub's free allowances; no paid hosting was configured.
