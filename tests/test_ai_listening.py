import json
import tempfile
import unittest
from pathlib import Path
from vc_eval.ai_judge.listening import bundles, compare, write_pages


class ListeningTests(unittest.TestCase):
    def test_blind(self):
        task = dict(
            kind="pair",
            trial="secret-id",
            group="secret-g",
            labels=["secret-x", "secret-y"],
            control="",
            audio=[b"a", b"b"],
        )
        row = {
            **task,
            "key": "secret-key",
            "result": dict(status="heard", choice="B", reason="secret-r"),
        }
        del row["audio"]
        blind, reveal = bundles([task], [row])
        self.assertNotIn("secret", json.dumps(blind))
        trial = blind["items"][0]["id"]
        votes = dict(batch=blind["batch"], votes={trial: "B"})
        self.assertEqual(compare(reveal, votes)["agree"], 1)
        with self.assertRaises(ValueError):
            compare(dict(reveal, inventory="corrupt"), votes)
        for bad in (dict(row["result"], status="refused"), dict(status="heard")):
            damaged = json.loads(json.dumps(reveal))
            damaged["items"][0]["record"]["result"] = bad
            with self.assertRaises(ValueError):
                compare(damaged, votes)
        for bad in (dict(row, control="aa"), dict(row, labels=["x", "x"])):
            with self.assertRaises(ValueError):
                compare(dict(reveal, items=[dict(id=trial, record=bad)]), votes)
        with self.assertRaises(ValueError):
            compare(dict(reveal, batch=None), dict(votes, batch=None))
        with self.assertRaises(ValueError):
            compare(dict(reveal, items=reveal["items"] * 2), votes)
        with self.assertRaises(ValueError):
            compare(bundles([task], [row])[1], votes)
        votes["votes"][trial] = "unknown"
        self.assertEqual(compare(reveal, votes)["n"], 0)
        for invalid in (dict(votes, batch="wrong"), dict(votes, votes={})):
            with self.assertRaises(ValueError):
                compare(reveal, invalid)
        with tempfile.TemporaryDirectory() as d:
            write_pages([task], [row], Path(d))
            page = (Path(d) / "blind.html").read_text("utf8")
            self.assertNotIn("secret", page)
            self.assertIn("audio", page)
            with self.assertRaises(FileExistsError):
                write_pages([task], [row], Path(d))
        with tempfile.TemporaryDirectory() as d:
            write_pages([dict(task, kind="single", audio=[b"a"])], [dict(row, kind="single")], Path(d))
            self.assertFalse((Path(d) / "blind.html").exists())
            self.assertTrue((Path(d) / "reveal.html").exists())
