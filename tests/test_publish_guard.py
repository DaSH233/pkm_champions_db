import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import publish_guard as guard


class PublisherTests(unittest.TestCase):
    def test_local_number(self):
        with patch.dict(os.environ, GITHUB_ACTIONS="true"), self.assertRaises(ValueError):
            guard.local()
        release = dict(name="SDK 1.2.3-r2-dev.7", tag_name="snapshot", draft=False, prerelease=True)
        self.assertEqual(guard.next_number(release, "SDK"), 8)
        self.assertEqual(guard.next_number(None, "SDK"), 1)
        with self.assertRaises(ValueError):
            guard.next_number(dict(release, draft=True), "SDK")

    @patch.object(guard, "clean", return_value="merge")
    @patch.object(guard.gate, "api")
    def test_merge(self, api, clean):
        head = dict(ref="dev", sha="topic", repo=dict(full_name=guard.REPO))
        pr = dict(merged_at="now", merge_commit_sha="merge", base=dict(ref="main"), head=head, number=3)
        review = dict(state="APPROVED", commit_id="topic", user=dict(id=7))
        api.side_effect = [dict(sha="merge"), [pr], [review]]
        guard.check_head("merge", True)
        for reviews in ([], [dict(review, commit_id="old")], [review, dict(review, state="DISMISSED")]):
            api.side_effect = [dict(sha="merge"), [pr], reviews]
            with self.assertRaises(ValueError):
                guard.check_head("merge", True)
        api.side_effect = [dict(sha="other")]
        with self.assertRaises(ValueError):
            guard.check_head("merge", False)

    @patch.object(guard.gate, "api")
    def test_changed_assets(self, api):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "artifact"
            p.write_bytes(b"sdk")
            asset = dict(name=p.name, id=2, size=3, state="uploaded",
                         digest="sha256:" + guard.gate.asset_hashes([p])[p.name])
            row = dict(tag_name="snapshot", draft=False, prerelease=True, id=1, updated_at="now", assets=[asset])
            api.side_effect = [dict(row, assets=[dict(asset, id=3)])]
            with self.assertRaises(ValueError):
                guard.check_snapshot(row, "head")
            api.side_effect = [row, dict(sha="head")] * 2
            guard.readback("snapshot", "head", [p])
            p.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                guard.readback("snapshot", "head", [p])
