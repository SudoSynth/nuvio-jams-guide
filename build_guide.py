"""Publish a bounded window of the public Jams XMLTV guide. Python stdlib only."""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

SOURCE = "https://github.com/ferteque/Curated-M3U-Repository/raw/refs/heads/main/epg2.xml.gz"
UTC = dt.timezone.utc
MAX_PROGRAMMES = 120_000  # Headroom below Nuvio's 150,000 parsed-programme cap.
MAX_XML_BYTES = 120 * 1024 * 1024  # Nuvio accepts at most 128 MiB.
MAX_SOURCE_BYTES = 256 * 1024 * 1024


class BoundedReader:
    def __init__(self, stream):
        self.stream, self.total = stream, 0

    def read(self, size=-1):
        data = self.stream.read(size)
        self.total += len(data)
        if self.total > MAX_SOURCE_BYTES:
            raise ValueError("Expanded upstream guide exceeds the download safety limit")
        return data


def parse_date(value):
    return dt.datetime.strptime(value, "%Y%m%d%H%M%S %z")


def filter_guide(source: Path, output: Path, *, now=None,
                 max_programmes=MAX_PROGRAMMES, max_xml_bytes=MAX_XML_BYTES):
    now = (now or dt.datetime.now(UTC)).astimezone(UTC)
    lower, upper = now - dt.timedelta(hours=6), now + dt.timedelta(hours=24)
    channels = programmes = invalid_dates = xml_bytes = future_programmes = 0
    latest_stop = None
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        candidate = Path(temporary) / "jams.xml.gz"
        with gzip.open(source, "rb") as raw, candidate.open("wb") as target:
            with gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=0) as outgoing:
                def write(data):
                    nonlocal xml_bytes
                    xml_bytes += len(data)
                    if xml_bytes > max_xml_bytes:
                        raise ValueError("Filtered guide exceeds Nuvio's safe XML size")
                    outgoing.write(data)

                write(b'<?xml version="1.0" encoding="UTF-8"?>\n<tv generator-info-name="Jams 24-hour guide for Nuvio">\n')
                parser = ET.iterparse(BoundedReader(raw), events=("start", "end"))
                _, root = next(parser)
                if root.tag != "tv":
                    raise ValueError("Upstream is not an XMLTV guide")
                for event, element in parser:
                    if event != "end":
                        continue
                    if element.tag == "channel":
                        write(ET.tostring(element, encoding="utf-8"))
                        channels += 1
                        root.clear()
                    elif element.tag == "programme":
                        try:
                            start = parse_date(element.attrib["start"])
                            stop = parse_date(element.attrib["stop"])
                            if stop <= start:
                                raise ValueError("Non-positive programme duration")
                        except (KeyError, ValueError):
                            invalid_dates += 1
                            root.clear()
                            continue
                        if start < upper and stop > lower:
                            programmes += 1
                            if programmes > max_programmes:
                                raise ValueError("Filtered guide exceeds Nuvio's safe programme count")
                            write(ET.tostring(element, encoding="utf-8"))
                            if stop > now:
                                future_programmes += 1
                                latest_stop = max(latest_stop or stop, stop)
                        root.clear()
                write(b"\n</tv>\n")
        if not channels or not programmes or not future_programmes:
            raise ValueError("Upstream guide has no useful current or future data")
        if latest_stop < upper - dt.timedelta(hours=2):
            raise ValueError("Upstream guide no longer covers most of the requested 24 hours")
        stats = {
            "generated_at": now.isoformat(), "guide_window_start": lower.isoformat(),
            "guide_window_end": upper.isoformat(), "past_hours": 6, "future_hours": 24,
            "channels": channels, "programmes": programmes,
            "future_programmes": future_programmes,
            "latest_included_programme_stop": latest_stop.isoformat(),
            "skipped_invalid_programmes": invalid_dates, "expanded_bytes": xml_bytes,
            "compressed_bytes": candidate.stat().st_size, "source": SOURCE,
            "refresh_interval_hours": 2,
        }
        candidate.replace(output)
    return stats


def build(output: Path, source: Path | None = None):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        staging = Path(temporary)
        if source is None:
            source = staging / "upstream.xml.gz"
            subprocess.run([
                "curl", "--fail", "--silent", "--show-error", "--location",
                "--retry", "3", "--retry-delay", "10", "--max-time", "120",
                "--max-filesize", "33554432", SOURCE, "--output", str(source),
            ], check=True)
        stats = filter_guide(source, output / "jams.xml.gz")
    (output / "status.json").write_text(json.dumps(stats, indent=2) + "\n")
    (output / "index.html").write_text('''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Jams guide for Nuvio</title>
<style>body{font:18px/1.6 system-ui;max-width:42rem;margin:4rem auto;padding:0 1rem}a{color:#1758b0}pre{white-space:pre-wrap;font-size:14px}</style>
<h1>Jams guide for Nuvio</h1>
<p>A rolling 24-hour programme guide, refreshed approximately every two hours. Includes six hours of past listings and all upstream channel definitions.</p>
<p><a href="jams.xml.gz">XMLTV guide</a> · <a href="status.json">Refresh status</a> · <a href="https://github.com/SudoSynth/nuvio-jams-guide/actions">Build history</a></p>
<p id="health">Loading refresh status…</p><pre id="details"></pre>
<p>Programme data: <a href="https://github.com/ferteque/Curated-M3U-Repository">Jams / Curated M3U Repository</a>. This feed contains programme metadata only.</p>
<script>fetch('status.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(s=>{const age=(Date.now()-Date.parse(s.generated_at))/3600000;document.getElementById('health').textContent=(age>6?'Refresh is overdue. ':'')+'Last successful refresh: '+new Date(s.generated_at).toLocaleString();document.getElementById('details').textContent=s.channels.toLocaleString()+' guide channels · '+s.programmes.toLocaleString()+' programmes\\nWindow ends: '+new Date(s.guide_window_end).toLocaleString()}).catch(()=>{document.getElementById('health').textContent='Unable to load refresh status.'});</script></html>
''')
    print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("public"))
    parser.add_argument("--source", type=Path, help="Optional local gzip XMLTV input for validation")
    args = parser.parse_args()
    build(args.output, args.source)
