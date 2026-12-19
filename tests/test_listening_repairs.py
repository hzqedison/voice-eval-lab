"""Regression checks for the independent A2 audit, with no private audio."""
import unittest
from unittest.mock import patch

import numpy as np

from vc_eval.workbench import dry
from vc_eval.workbench.listening import events


class CoverageRepairs(unittest.TestCase):
    def test_partial_and_pending_are_orthogonal(self):
        aligned = dict(offset=0, segments=[[[0, 0], [4000, 4000]]])
        x = np.zeros(64000)
        held = dict(kind="breath", start=.21, end=.29, reason="shared_attack")
        for windows, expected, state, count in [
            ([], 0, "unavailable", 0), ([(0, 1.84), (2.96, 4)], 2880, "partial", 1)
        ]:
            item = dict(offset_sec=0, partial=dict(valid=[dict(start=a,end=b) for a,b in windows],
                                                    events=[], deferred=[held]))
            coverage = {}
            with patch("vc_eval.ai_judge.risk.assess", return_value=item):
                rows, status = events.dual(x, x, aligned, coverage=coverage)
            self.assertEqual((rows, status), ([], state))
            self.assertEqual(coverage["dual_ms"], expected)
            self.assertEqual(coverage["dual_deferred"], count)
            self.assertEqual(coverage["dual_ranges"], [[round(a*1000),round(b*1000)] for a,b in windows])

    def test_partial_snapshot_recovers_per_component(self):
        clicks = dict(coverage="complete", events=[dict(start=.2, end=.21)], count=1)
        meta = {"metrics":{"acoustic":{"schema":1,"parts":{"clicks":clicks}}}}
        parts = dry.timeline_summary(meta["metrics"])
        self.assertEqual(parts["metallic"]["coverage"], "missing")
        self.assertEqual(parts["clicks"], clicks)
        rows, status = events.baseline(np.zeros(16000), meta, singing=True)
        self.assertEqual(status["metallic"], "unavailable")
        self.assertEqual(dry.timeline_summary(dict(clicks=clicks["events"], chunk_click_count=2.))["clicks"]["coverage"], "truncated")

    def test_rejected_comparison_has_reason(self):
        x = np.zeros(64000)
        coverage = {}
        with patch("vc_eval.ai_judge.risk.assess", return_value=dict(events=None,reason="ambiguous")):
            rows, state = events.dual(x,x,dict(offset=0,segments=[[[0,0],[4000,4000]]]),coverage=coverage)
        self.assertEqual((rows,state,coverage["dual_reason"]), ([], "unavailable","ambiguous"))

    def test_class_specific_support(self):
        x = np.zeros(64000)
        aligned = dict(offset=0, segments=[[[0,0],[4000,4000]]])
        for ms in (30, 40):
            part = dict(valid=[dict(start=1., end=1.+ms/1000)], events=[])
            c = {}
            with patch("vc_eval.ai_judge.risk.assess", return_value=dict(offset_sec=0,partial=part)):
                events.dual(x,x,aligned,coverage=c)
            self.assertEqual(c["dual_support"]["breath"], [] if ms==30 else [[1000,1040]])
            self.assertEqual(c["dual_support"]["extra_voicing"], [[1000,1000+ms]])
            self.assertEqual(c["mapped_ranges"], [[0,4000]])

    def test_invalid_history_keeps_preview_only(self):
        m = dict(clicks=[dict(start=.1,end=.15)], chunk_click_count=1,
                 acoustic=dict(schema=1,parts=dict(clicks=dict(coverage="complete", count=1,
                                                               events=[dict(start=5,end=6)]))))
        self.assertEqual(dry.timeline_summary(m,3)["clicks"]["events"], m["clicks"])
        rows,_ = events.baseline(np.zeros(48000),dict(metrics=m),only_clicks=True)
        self.assertEqual(rows,[])
