from pathlib import Path
import re
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


class PublicBooks(unittest.TestCase):
    def test_publication_boundary(self):
        with patch.object(sys, "path", [str(Path(__file__).resolve().parent/"scripts")] + sys.path):
            from sample_issues import build_sample, sample_data
            data = sample_data()
            data["issues"][-1]["snapshots"][0]["publish_approved"] = False
            tmp = TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            temp = Path(tmp.name)
            build_sample(temp, data)
            self.assertFalse((Path(temp)/"Insights-010.mobi").exists())
            self.assertIn("Insights-009.mobi", (Path(temp)/"index.html").read_text(encoding="utf8"))

    def test_record_lengths_and_destinations(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name)
        with patch.object(sys, "path", [str(Path(__file__).resolve().parent/"scripts")] + sys.path):
            from sample_issues import build_sample, sample_data
            from ink_books import edition
            data = sample_data()
            build_sample(out/"ink", data)
            (out/"Roro-Ink.mobi").write_bytes(edition(data["issues"], "合订本"))
        files = list((out/"ink").glob("*.mobi"))
        self.assertEqual(len(files), 10)
        for f in [*files, out/"Roro-Ink.mobi"]:
            data = f.read_bytes()
            self.assertEqual(data[60:68], b"BOOKMOBI")
            offsets = [struct.unpack_from(">I",data,78+k*8)[0] for k in range(struct.unpack_from(">H",data,76)[0])]
            size,n = struct.unpack_from(">IH",data,offsets[0]+4)
            body = data[offsets[1]:offsets[n+1]]
            self.assertEqual(len(body),size)
            self.assertIn("联网查看最新一期",body.decode())
            for offset in re.findall(rb'filepos="([0-9]+)"',body):
                self.assertTrue(body[int(offset):].startswith((b"<h1>",b"<h2>")))
