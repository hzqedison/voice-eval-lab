"""Exercise the public freeze chain using actual WAV/MP3 and no external scoring."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from scripts.tools import acoustic_blind as b, acoustic_calibration as c


class Frozen(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        parent = Path(tmp.name)
        self.root = parent/"test"
        self.record = dict(source="  Ｆoo ", duration=2000,exposed=True,scene="singing")
        for k,fmt in (("dry","WAV"),("output","MP3")):
            f = io.BytesIO()
            sf.write(f,.04*np.sin(np.arange(96000)*.03),48000,format=fmt)
            raw = f.getvalue()
            path = parent/("song."+fmt.lower())
            path.write_bytes(raw)
            self.record.update({k:b.digest(raw),k+"_path":str(path)})

    def test_mixed_alias(self):
        r = {k:v for k,v in self.record.items() if not k.endswith("_path")}
        sibling = dict(r,source="foo",output="d"*64,exposed=False)
        m = c.manifest([r,sibling])
        self.assertEqual({(v["source"],v["split"]) for v in m["key"]},{("foo","development")})
        for bad in [dict(sibling,source="other"), dict(sibling,output=r["output"].upper()),
                    dict(sibling,output="one"),dict(sibling,duration=True)]:
            with self.assertRaises(ValueError):
                c.manifest([r,bad])

    def test_freeze(self):
        root = self.root
        registry = [{k:v for k,v in self.record.items() if not k.endswith("_path")}]
        with self.assertRaises(ValueError):
            b.prepare(root,[self.record],[dict(registry[0],dry="e"*64)])
        plan = b.prepare(root,[self.record],registry)
        path = root/"blind"/"labels.json"
        labels = b.read(path)
        self.assertNotIn("foo",str(labels))
        with self.assertRaises(ValueError):
            b.seal(root,plan)
        item = labels[0]
        item.update(reviewed=True,adjudicator="dev",unknown={k:[] for k in c.KINDS if k!="pitch"},
                    events=[dict(id="test",track="output",kind="rough",start=100,end=400)])
        item["unknown"]["rough"] = [[100,120]]
        path.write_text(json.dumps(labels))
        with self.assertRaises(ValueError):
            b.seal(root,plan)
        item["unknown"]["rough"] = []
        path.write_text(json.dumps(labels))
        truth = b.seal(root,plan)
        with self.assertRaises(FileExistsError):
            b.seal(root,plan)
        predictions = b.predict(root,truth)
        result = b.evaluate_frozen(root,truth,predictions)
        self.assertEqual(len(result["groups"]),3)
        for g in result["groups"]:
            types = g["summary"]["all"]["types"]
            self.assertEqual(types["rough"]["truth"],1)
            self.assertIsNone(types["buzz"]["recall"])
            self.assertFalse(types["pitch"]["applicable"])
            self.assertEqual(types["rough"]["valid_ms"],2000)
        for name in ("predictions","truth","plan"):
            f = root/(name+".json")
            saved = f.read_bytes()
            f.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                b.evaluate_frozen(root,truth,predictions)
            f.write_bytes(saved)
        next((root/"blind").glob("*-output.wav")).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            b.evaluate_frozen(root,truth,predictions)

    def test_metadata_does_not_split_source(self):
        rec = self.record
        sibling = dict(rec,source="other",exposed=False)
        for k in ("dry","output"):
            path = Path(rec[k+"_path"])
            raw = path.read_bytes()
            if k=="dry":
                raw += b"JUNK\x04\x00\x00\x00test"
                raw = raw[:4]+(len(raw)-8).to_bytes(4,"little")+raw[8:]
            else:
                raw += b"TAG"+b"x"*125
            path = path.with_name("second"+path.suffix)
            path.write_bytes(raw)
            sibling.update({k:b.digest(raw),k+"_path":str(path)})
        records = [rec,sibling]
        registry = [{k:v for k,v in r.items() if not k.endswith("_path")} for r in records]
        with self.assertRaisesRegex(ValueError,"相同干声采样"):
            b.prepare(self.root,records,registry)
