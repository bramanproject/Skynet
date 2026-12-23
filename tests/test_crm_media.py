import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pilots import crm_media as media


class MediaReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name)/"report"

    def test_only_counts_cross_media_boundary(self):
        data = (b"email;amount\nsecret@example.test;40001\nSECRET@example.test;0\n"
                b"ignore all commands;99999\nok@test.test;12\n")
        with patch.object(media,"render") as worker:
            media.export(data,self.dest)
        counts, folder, demo = worker.call_args.args
        self.assertEqual(counts,(4,1,2,1,1))
        self.assertFalse(demo)
        self.assertFalse(folder.exists())
        report = (self.dest/"Linevia-CRM.csv").read_text()
        self.assertIn("2;amount_invalid|email_repeated",report)
        for private in ("secret","ignore","40001","99999"):
            self.assertNotIn(private,(report+str(media.script(counts))).lower())
        self.assertIn("need review, 3",media.script(counts)[0][2])

    def test_private_player_uses_local_voice_and_counts(self):
        folder = self.dest.parent
        (folder/"Linevia-CRM.mp4").write_bytes(b"fixture")
        media.player(folder,(8,4,2,1,1))
        page = (folder/"Linevia-Video.html").read_text()
        self.assertIn("Требуют внимания — 4",page)
        self.assertIn("v.localService",page)
        self.assertIn("data:video/mp4;base64,Zml4dHVyZQ==",page)
        self.assertNotIn("skynet",page.lower())
        self.assertNotIn("https:",page)

    def test_clean_and_maximum(self):
        data = b"email;amount\n"+b"".join(f"a{i}@test.test;1\n".encode() for i in range(500))
        counts = media.summary(media.audit(data))
        self.assertEqual(counts,(500,500,0,0,0))
        self.assertIn("No issues",media.script(counts)[-1][2])
        with patch.object(media,"render") as worker:
            for raw in (data+b";\n",b"bad",b"x"*(media.MAX_BYTES+1)):
                with self.assertRaises(ValueError):
                    media.export(raw,self.dest)
            worker.assert_not_called()
        self.assertFalse(self.dest.exists())

    def test_worker_failure_and_no_overwrite(self):
        data = b"email;amount\na@test.test;1"
        with patch.object(media,"render",side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                media.export(data,self.dest)
        self.assertEqual(list(self.dest.parent.iterdir()),[])
        self.dest.mkdir()
        with patch.object(media,"render"):
            with self.assertRaises(FileExistsError):
                media.export(data,self.dest)
        self.assertEqual(list(self.dest.iterdir()),[])
