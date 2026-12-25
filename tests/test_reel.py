import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from scripts.reel_notebook import build, collect, parse_url

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT/"examples/saves.json"
NOTES = ROOT/"examples/notes.json"


class TestNotebook(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root/"out"

    def write(self, filename, value):
        path = self.root/filename
        path.write_text(value, encoding="utf-8-sig")
        return path

    def read_pdf(self):
        reader = PdfReader(self.out/"index.pdf")
        text = "\n".join(p.extract_text() for p in reader.pages)
        links = [a.get_object()["/A"]["/URI"] for p in reader.pages for a in p.get("/Annots", [])]
        return reader, text, links

    @patch("socket.socket.connect", side_effect=AssertionError("Network call"))
    def test_export(self, _):
        build([SAMPLE], self.out, NOTES)
        report = json.loads((self.out/"ledger.json").read_text())
        self.assertEqual((report["inputs"], report["duplicates"], len(report["rejected"])), (8, 1, 1))
        self.assertEqual(report["rejected"][0]["row"], 8)
        first = report["items"]["DEMO_sketch01"]
        self.assertEqual(first["latest_save_utc"], "2024-06-04")
        self.assertEqual(len(first["appearances"]), 2)
        reader, text, links = self.read_pdf()
        self.assertEqual(len(reader.pages), 1)
        self.assertEqual(links, [v["url"] for v in report["items"].values()])
        self.assertIn("[caption]  Check the flour ratio", text)
        self.assertIn("https://www.instagram.com/reel/DEMO_sketch01/", text)
        self.assertNotIn("igsh", json.dumps(report))

    def test_links_only(self):
        build([SAMPLE], self.out, links_only=True)
        _, text, links = self.read_pdf()
        self.assertEqual(len(links), 6)
        for private in ("@example", "test_kitchen", "2024-", "unreviewed"):
            self.assertNotIn(private, text)

    def test_bad_origins(self):
        for s in ["https://instagram.com.evil.com/p/x", "https://evil@instagram.com/p/x",
                  "file:///p/x", "https://instagram.com/p/x\\z", "https://instagram.com/p/../",
                  "https://instagram.com/p/x%20", "https://instagram.com/\tp/x", "javascript:noop"]:
            with self.subTest(s=s), self.assertRaises(ValueError):
                parse_url(s)

    def test_mixed_inputs(self):
        txt = self.write("in.txt", "\nhttps://m.instagram.com/reels/T1?x=1\nbad\n")
        rows = [{"string_map_data": {"Guardado": {"href": "https://instagram.com/p/T1/"}}},
                {"string_map_data": None}, False, "https://instagram.com/tv/t1/"]
        result = collect([txt, self.write("entries.json", json.dumps(rows))])
        self.assertEqual(result["inputs"], 6)
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(len(result["rejected"]), 3)
        self.assertEqual(result["rejected"][0]["row"], 3)
        self.assertEqual(list(result["items"]), ["T1", "t1"])
        self.assertEqual(result["items"]["T1"]["appearances"][1], {"source": 2, "row": 1})

    def test_multipage_round_trip(self):
        path = self.write("batch.txt", "\n".join(f"https://instagram.com/p/{i}" for i in range(13)))
        build([path], self.root/"first")
        notes = self.root/"first/notes.json"
        build([path], self.out, notes)
        reader, text, links = self.read_pdf()
        self.assertEqual(len(reader.pages), 3)
        self.assertEqual(len(links), 13)
        self.assertEqual(links[-1], "https://www.instagram.com/p/12/")
        self.assertIn(links[-1], text)
        with self.assertRaises(FileExistsError):
            build([path], self.out)

    def test_wrong_file_fails_before_output(self):
        with self.assertRaises(ValueError):
            build([self.write("other.json", '{"other": []}')], self.out)
        self.assertFalse(self.out.exists())

    def test_notes_must_match(self):
        with self.assertRaises(ValueError):
            build([SAMPLE], self.out, self.write("in.json", '{"absent": {}}'))
        self.assertFalse(self.out.exists())

    def test_compare_exports(self):
        prior = self.root/"first"
        build([SAMPLE], prior, NOTES)
        original = (prior/"notes.json").read_bytes()
        newer = self.write("latest.txt", "\n".join([
            "https://instagram.com/reel/DEMO_sketch01/",
            "https://instagram.com/p/NewCase/",
            "https://instagram.com/p/NewCase/?tag=private",
        ]))
        proc = subprocess.run([sys.executable, str(ROOT/"scripts/reel_notebook.py"),
                               str(newer), "--previous", str(prior), "--out", str(self.out)],
                              capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        changes = json.loads((self.out/"changes.json").read_text())
        self.assertEqual(changes["new"], ["NewCase"])
        self.assertEqual(changes["retained"], ["DEMO_sketch01"])
        self.assertEqual(len(changes["absent"]), 5)
        self.assertEqual(original, (prior/"notes.json").read_bytes())
        self.assertNotIn("tag=private", (self.out/"changes.json").read_text())
        self.assertIn("two-point", self.read_pdf()[1])
        self.assertNotIn("flour", self.read_pdf()[1])
        self.assertIn("NEW", self.read_pdf()[1])
        self.assertEqual(len(self.read_pdf()[2]), 2)

    def test_compare_invalid_ledger_writes_nothing(self):
        self.write("ledger.json", '{"items":{"bad/code":{}}}')
        self.write("notes.json", '{}')
        with self.assertRaises(ValueError):
            build([SAMPLE], self.out, previous=self.root)
        self.assertFalse(self.out.exists())

    def test_compare_keeps_default_notes_check_and_privacy(self):
        with self.assertRaises(ValueError):
            build([SAMPLE], self.out, links_only=True, previous=self.root)
        with self.assertRaises(ValueError):
            build([SAMPLE], self.out, NOTES, previous=self.root)
        self.assertFalse(self.out.exists())

    def test_duplicate_notes_do_not_silently_replace_each_other(self):
        entry = '{"basis":"visuals","note":"First"}'
        notes = self.write("notes.json", '{"DEMO_sketch01":' + entry + ',"DEMO_sketch01":' + entry + '}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build([SAMPLE], self.out, notes)
        self.assertFalse(self.out.exists())

    def test_no_supported_rows(self):
        path = self.write("input.txt", "private-data?key=1234")
        proc = subprocess.run([sys.executable, str(ROOT/"scripts/reel_notebook.py"),
                               str(path), "--out", str(self.out)], capture_output=True)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.read_pdf()[2], [])
        self.assertNotIn("private-data", (self.out/"ledger.json").read_text())


if __name__ == "__main__":
    unittest.main()
