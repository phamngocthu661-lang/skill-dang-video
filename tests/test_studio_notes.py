"""Small offline checks for upload defaults and the optional per-video fields."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import queue_jobs
import studio
import studio_details
from studio_controls import DraftUI


class UploadNotes(unittest.TestCase):
    def test_keywords_and_channel_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "tap.mp4"
            video.write_bytes(b"sample")
            text = video.parent / "DANG_YOUTUBE.txt"
            base = "TIÊU ĐỀ\nTập 4\nHASHTAG\n#vuon"
            text.write_text(base, encoding="utf8")
            meta = queue_jobs.metadata(video)
            self.assertEqual(meta["tags"], [])
            self.assertEqual(meta["description"], "#vuon")
            ui = Mock()
            ui.js.return_value = ""
            DraftUI.tags(ui, None)
            ui.guard.assert_called_once()
            ui.click.assert_not_called()
            text.write_text(base + "\nTỪ KHÓA\nbạc hà, cây thơm", encoding="utf8")
            self.assertEqual(queue_jobs.metadata(video)["tags"], ["bạc hà", "cây thơm"])

    def test_only_requested_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "tap.mp4"
            video.write_bytes(b"sample")
            options = {"paid_promotion": False, "language": "Tiếng Việt"}
            video.with_suffix(".json").write_text(
                json.dumps({"studio_details": options}), encoding="utf8"
            )
            self.assertEqual(queue_jobs.metadata(video)["studio_details"], options)
            ui = Mock()
            radio = studio_details.DECLARATIONS["paid_promotion"]
            ui.progress.return_value = {"id": "sample"}

            def read(u, field, expr):
                if "#tags-container" in field:
                    return True
                if field == studio_details.LANG:
                    return "Ngôn ngữ video\nTiếng Việt"
                self.assertEqual(field, radio)
                if expr == "e.ariaChecked":
                    return "true" if ui.click.called else "false"
                return "Không"

            with (
                patch.object(studio_details, "attr", side_effect=read),
                patch.object(studio, "reveal"),
                patch("studio_details.time.sleep"),
            ):
                studio_details.apply_details(ui, {"vid": "sample"}, options)
            ui.click.assert_called_once_with(radio)
