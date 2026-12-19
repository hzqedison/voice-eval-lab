"""Offline review persistence and evidence, using the real A1 storage fixture."""
import io
import json
import unittest
import zipfile

import numpy as np
import soundfile as sf

import test_listening as fixture
from vc_eval.workbench.store import uid


class HumanReviewTests(unittest.TestCase):
    setUp = fixture.ListeningTests.setUp

    def request(self, op, **args):
        return self.service.reviews.request(dict(self.a, op=op, author="小黎", mode="debug") | args)

    def save(self, **kwargs):
        self.rid = self.request("new")["id"]
        self.mark = dict(id=uid(), track="output", start=1200, end=1800)
        self.body = dict(id=self.rid, revision=0, data=dict(marks=[self.mark], **kwargs),
                         settings=dict(alignment="global", speed=1.5, gains=[4, 7], offset=0))
        return self.request("save", **self.body)

    def test_versions_and_identity(self):
        self.assertEqual(self.save(note="异常")["revision"], 1)
        with self.assertRaisesRegex(ValueError, "冲突"):
            self.request("save", **self.body)
        for extra in (self.b, {"author": "另一人"}, {"mode": "independent"}, {"output_sha": "a"*64}):
            with self.assertRaises(ValueError):
                self.request("read", id=self.rid, **extra)
        self.assertNotIn("verdict", self.request("read")["data"])
        self.assertEqual(self.request("read")["coverage"]["filled"], 0)
        self.assertEqual(self.request("read", mode="independent")["data"], {})
        self.assertNotEqual(self.request("new")["id"], self.rid)
        self.assertEqual(self.request("read", id=self.rid)["data"]["note"], "异常")

    def test_history_exposure_and_validation(self):
        self.save(dims={"自然度": 5, "动态": "不适用", "音高": "无法判断"})
        self.request("expose", source="diagnostics")
        self.assertTrue(self.request("read", mode="independent")["exposures"])
        for data in ({"stars": True}, {"dims": {"自然度": 6}}, {"marks": [dict(self.mark, end=6000)]}):
            with self.assertRaises(ValueError):
                self.request("save", **(self.body | dict(revision=1, data=data)))
        self.request("save", **(self.body | dict(revision=1, data={})))
        result = self.request("restore", id=self.rid, revision=2, target=1, settings=self.body["settings"])
        self.assertEqual(result["revision"], 3)
        self.assertEqual(result["coverage"], dict(filled=1, missing=5, unknown=1, na=1))
        self.assertEqual(result["history"][0]["previous"], 2)
        self.assertEqual(self.request("read", mode="independent")["history"], [])
        self.assertEqual(self.request("read")["progress"][self.a["job"]], [self.a["dry_sha"], self.a["output_sha"]])

    def export(self, **kwargs):
        from vc_eval.workbench.listening.evidence import evidence
        body = dict(self.a, id=self.rid, revision=1, mark=self.mark["id"], author="小黎",
                    mode="debug", context=2000, audio=True, dry=False)
        return zipfile.ZipFile(io.BytesIO(evidence(self.service, body | kwargs)))

    def test_evidence(self):
        self.save(note="不要包含整首备注")
        with self.export() as z:
            self.assertEqual(set(z.namelist()), {"manifest.json", "output.wav", "output-context.wav"})
            info = json.loads(z.read("manifest.json"))
            self.assertNotIn("不要包含整首备注", str(info))
            original, sr = sf.read(io.BytesIO(self.service.pair(self.a)[1]), dtype="float32")
            clip, rate = sf.read(io.BytesIO(z.read("output.wav")), dtype="float32")
            self.assertEqual(rate, sr)
            np.testing.assert_array_equal(original[57600:86400], clip)
        with self.export(audio=False) as z:
            self.assertEqual(z.namelist(), ["manifest.json"])
        for kw in (dict(revision=2), dict(id=uid()), dict(mark=uid()), dict(dry="yes")):
            with self.assertRaises(ValueError):
                self.export(**kw)
        (self.dry.home/self.a["job"]/"dry.wav").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.export()

    def test_gap_and_projection(self):
        from vc_eval.workbench.listening.evidence import project
        seg = [[[0,100],[500,600]], [[700,800],[900,1000]]]
        self.assertIsNone(project(seg, "dry", [500,900]))
        self.assertEqual(project(seg, "dry", [200,400]), [100,300])
        self.assertEqual(project(seg, "output", [820,820]), [920,920])
        with fixture.unittest.mock.patch("vc_eval.workbench.listening.evidence.analyze",
                                         return_value={"mapping":{"segments":[]}}):
            self.save()
            with self.assertRaisesRegex(ValueError, "可靠"):
                self.export(dry=True)

    def test_stale_first_edit_and_frozen_point(self):
        self.save()
        with self.assertRaisesRegex(ValueError, "冲突"):
            self.request("save", **(self.body | dict(id=None)))
        e = dict(kind="level", start=620, end=None, track="output")
        m = dict(self.mark, id=uid(), end=None, detection=dict(event=e, version="test"))
        req = self.body | dict(revision=1, data={"marks": [m]})
        self.request("save", **req)
        e["start"] += 1
        with self.assertRaisesRegex(ValueError, "快照"):
            self.request("save", **(req | dict(revision=2)))
        self.assertEqual(self.request("read")["data"]["marks"][0]["detection"]["event"]["start"], 620)

    def test_change_and_restore_keep_evidence_mapping(self):
        self.save()
        self.mark["track"]="dry"
        req=self.body | dict(revision=1)
        v=self.request("save", **req)
        projection=v["data"]["marks"][0]["basis"]
        self.assertEqual(projection["projected"], [1200,1800])
        v["data"]["note"]="补充整条"
        raw=dict(self.body["settings"],alignment="raw")
        req.update(revision=2,settings=raw,data=v["data"])
        self.request("save",**req)
        restored=self.request("restore", id=self.rid,revision=3,target=2,settings=raw)
        self.assertEqual(restored["data"]["marks"][0]["basis"],projection)
        with self.export(revision=4) as z:
            self.assertIn("output.wav",z.namelist())
        (self.dry.home/self.a["job"]/"output.mp3").write_bytes(b"changed")
        for op in ["save","restore"]:
            with self.assertRaisesRegex(ValueError,"音频已变更"):
                self.request(op, **(req|dict(revision=4,target=2)))

    def test_independent_entry_with_prior_round(self):
        self.request("save",id=None,revision=0,mode="independent",data=dict(note="甲的意见"),
                     settings=dict(alignment="global",speed=1,gains=[0,0],offset=None))
        entry=self.request("enter",mode="independent")
        self.assertTrue(entry["choose"])
        self.assertNotIn("甲的意见",str(entry))

    def test_file_change_during_analysis(self):
        from vc_eval.workbench.listening.evidence import analyze
        def replace(*args):
            result = analyze(*args)
            (self.dry.home/self.a["job"]/"output.mp3").write_bytes(b"changed")
            return result
        with fixture.unittest.mock.patch("vc_eval.workbench.listening.evidence.analyze", side_effect=replace):
            with self.assertRaisesRegex(ValueError, "音频已变更"):
                self.save()
        self.assertEqual(self.request("read")["revision"], 0)

    def test_hold_initial_and_rescued_projection(self):
        rid = self.request("new")["id"]
        global_settings = dict(alignment="global", speed=1, gains=[0,0], offset=0)
        raw = dict(global_settings, alignment="raw")
        mark = dict(id=uid(), track="dry", start=1200, end=1800, captured=global_settings)
        v1 = self.request("save", id=rid, revision=0, data=dict(marks=[mark]), settings=raw)
        self.assertEqual(v1["data"]["marks"][0]["basis"]["projected"], [1200,1800])
        self.request("save", id=rid, revision=1, data={}, settings=raw)
        new = self.request("new")["id"]
        item = v1["data"]["marks"][0]
        item.pop("captured", None)
        with fixture.unittest.mock.patch("vc_eval.workbench.listening.evidence.analyze",
                                          side_effect=AssertionError("should preserve original projection")):
            copied = self.request("save", id=new, revision=0, data=v1["data"], settings=raw,
                                  origin=dict(id=rid,revision=1))
        self.assertEqual(item["basis"], copied["data"]["marks"][0]["basis"])
