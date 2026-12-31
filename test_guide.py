import datetime as dt
import gzip
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from build_guide import UTC, filter_guide

NOW = dt.datetime(2026, 12, 31, 12, tzinfo=UTC)


def programme(start, stop, title="Show"):
    def date(hours):
        return (NOW + dt.timedelta(hours=hours)).strftime("%Y%m%d%H%M%S %z")
    return f'<programme channel="one" start="{date(start)}" stop="{date(stop)}"><title>{title}</title></programme>'


class GuideTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.source = Path(self.directory.name) / "source.gz"
        self.output = Path(self.directory.name) / "output.gz"

    def run_filter(self, body, **kwargs):
        with gzip.open(self.source, "wt") as file:
            file.write('<tv><channel id="one"><display-name>One</display-name></channel><channel id="two"><display-name>Two</display-name></channel>' + body + '</tv>')
        return filter_guide(self.source, self.output, now=NOW, **kwargs)

    def test_window_and_all_channels(self):
        stats = self.run_filter(programme(-8, -6, "outside past") + programme(-7, -5, "overlap past") + programme(23, 25, "overlap future") + programme(24, 25, "outside future"))
        root = ET.fromstring(gzip.decompress(self.output.read_bytes()))
        self.assertEqual([e.attrib["id"] for e in root.findall("channel")], ["one", "two"])
        self.assertEqual([e.findtext("title") for e in root.findall("programme")], ["overlap past", "overlap future"])
        self.assertEqual(stats["programmes"], 2)
        self.assertEqual(stats["future_hours"], 24)
        self.assertEqual(stats["expanded_bytes"], len(gzip.decompress(self.output.read_bytes())))

    def test_bad_dates_and_durations_skipped(self):
        stats = self.run_filter('<programme start="nonsense"/><programme/>' + programme(5, 4) + programme(22, 24))
        self.assertEqual(stats["skipped_invalid_programmes"], 3)
        self.assertEqual(stats["programmes"], 1)

    def test_timezone(self):
        item = programme(22, 24).replace('20270101100000 +0000', '20270101050000 -0500')
        self.assertEqual(self.run_filter(item)["programmes"], 1)

    def test_stale_or_empty_input_does_not_replace_good_output(self):
        for body in ("", programme(-8, -7), programme(0, 1)):
            with self.subTest(body=body):
                self.output.write_bytes(b"last working guide")
                with self.assertRaises(ValueError):
                    self.run_filter(body)
                self.assertEqual(self.output.read_bytes(), b"last working guide")

    def test_limits_do_not_replace_good_output(self):
        for limit in ({"max_programmes": 1}, {"max_xml_bytes": 50}):
            with self.subTest(limit=limit):
                self.output.write_bytes(b"last working guide")
                with self.assertRaises(ValueError):
                    self.run_filter(programme(0, 1) + programme(23, 24), **limit)
                self.assertEqual(self.output.read_bytes(), b"last working guide")

    def test_malformed_xml_does_not_replace_output(self):
        self.output.write_bytes(b"last working guide")
        with self.assertRaises(ET.ParseError):
            self.run_filter(programme(23, 24) + "<broken>")
        self.assertEqual(self.output.read_bytes(), b"last working guide")

    def test_wrong_document_rejected(self):
        with gzip.open(self.source, "wt") as file:
            file.write("<html/>")
        with self.assertRaisesRegex(ValueError, "XMLTV"):
            filter_guide(self.source, self.output, now=NOW)


if __name__ == "__main__":
    unittest.main()
