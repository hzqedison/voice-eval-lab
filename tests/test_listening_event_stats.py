"""Per-recording calibration regressions from review G, using synthetic events only."""
import unittest

from scripts.tools import acoustic_calibration as cal


def event(start, kind="click", end=None, **fields):
    return dict(kind=kind, start=start, end=end, level=0, **fields)


class EventStats(unittest.TestCase):
    def test_gap_by_kind_and_silent_exposure(self):
        masks = {k: [] for k in cal.KINDS}
        masks["level"] = [[125, 180], [101, 150]]
        result = cal.evaluate(1000, [event(100, k) for k in ("level", "click")],
                              [event(180, k) for k in ("level", "click")], masks)
        types = result["all"]["types"]
        self.assertEqual(len(types), 15)
        self.assertEqual(types["click"]["point_abs_ms"], [80])
        self.assertEqual(types["rough"]["valid_ms"], 1000)
        self.assertIsNone(types["rough"]["recall"])
        row = types["level"]
        self.assertEqual((row["matched"], row["valid_ms"], row["unknown_ms"]), (0, 921, 79))
        self.assertEqual((row["fp"], row["fn"], row["fp_min"]), (1, 1, 60000 / 921))

    def test_click_anchor_and_independent_visible_matching(self):
        truth = [event(100, id="t")]
        rows = [dict(event(100, end=170, id="a"), level=2), event(101, id="b"),
                event(102, id="c")]
        result = cal.evaluate(500, truth, rows, [[102, 130]])
        for label, identity, delta in (("all", "a", 0), ("visible", "b", 1)):
            row = result[label]["types"]["click"]
            self.assertEqual(row["excluded_candidates"], [{"id": "c", "reason": "unknown"}])
            pair, = row["pairs"]
            self.assertEqual((pair["truth_id"], pair["candidate_id"], pair["delta_ms"]),
                             ("t", identity, delta))
            self.assertEqual(row["replay_ms"], 500)

    def test_interval_iou_and_exclusions(self):
        truth = [event(0, "rough", 1000), event(1000, "rough", 1200, id="masked")]
        rows = [event(0, "rough", 300), event(1100, "rough", 1300, id="cross")]
        row = cal.evaluate(1400, truth, rows, [[1150, 1200]])["all"]["types"]["rough"]
        self.assertEqual(row["boundary_ms"], [[0, -700]])
        self.assertEqual(row["pairs"][0]["iou"], .3)
        self.assertEqual(row["excluded_truth"][0]["id"], "masked")
        self.assertEqual(row["excluded_candidates"][0]["id"], "cross")

    def test_cost_and_order(self):
        rows = [event(2000, "hiss", 4000), event(5000, "rough", 9000, id="A"),
                event(5000, "buzz", 5500, id="a")]
        result = cal.evaluate(12000, [], rows, [])
        self.assertEqual(result, cal.evaluate(12000, [], rows[::-1], []))
        for label in ("all", "visible"):
            data = result[label]
            self.assertEqual((data["replay_ms"], data["union_ms"]), (15500, 11000))
            self.assertEqual(data["segments"][0]["ids"], ["hiss-2000-4000", "a"])
            self.assertEqual(data["types"]["rough"]["replay_ms"], 8000)

    def test_invalid_events_and_masks(self):
        for bad in (event(True), event(1.0), event(1, "rough"), event(0, "level", 1),
                    event(1, "other"), event(2, end=2), event(1, track="dry"),
                    event(1, id=""), event(1, id=None), event(1, id=" x")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cal.evaluate(100, [], [bad], [])
        for rows in ([event(1, id="a"), event(2, id="a")],

                     [dict(kind="level", start=5)],
                     *([dict(event(1), level=v)] for v in (True, 1.0, -1, 3))):
            with self.assertRaises(ValueError):
                cal.evaluate(100, [], rows, [[0, 100]])
        with self.assertRaises(ValueError):
            cal.evaluate(100, [event(1, end=2)], [], [])
        for masks in ({"click": []}, [[False, 1]], [[0, 101]], [[0]], None):
            with self.assertRaises(ValueError):
                cal.evaluate(100, [], [], masks)

    def test_repeated_detection(self):
        rows = [event(1,id="a"),event(1,id="b",end=10)]
        result = cal.evaluate(100,[event(1)],rows,[])
        self.assertEqual(result["all"]["types"]["click"]["fp"],1)
        self.assertEqual(cal.evaluate(100,[],[event(100)],[])["all"]["replay_ms"],0)

    def test_outside_and_unknown_are_separate(self):
        rows = [event(0, id="masked"), event(1000, id="past"), event(999, id="fp")]
        row = cal.evaluate(1000, [event(500, id="fn")], rows, [[0, 1]])["all"]["types"]["click"]
        self.assertEqual(row["excluded_candidates"], [
            {"id": "masked", "reason": "unknown"}, {"id": "past", "reason": "out_of_bounds"}])
        self.assertEqual(row["unmatched_truth"], ["fn"])
        self.assertEqual(row["unmatched_candidates"], ["fp"])
        self.assertEqual(row["valid_ms"], 999)

    def test_tied_assignment_and_budget(self):
        human = [event(100), event(150)]
        detected = [event(155), event(170)]
        first = cal.match(human, detected, 1000)
        self.assertEqual(first, cal.match(human[::-1], detected[::-1], 1000))
        self.assertEqual(first["point_abs_ms"], [55, 20])
        many = [event(i) for i in range(1001)]
        with self.assertRaisesRegex(ValueError, "budget"):
            cal.evaluate(2000, many, many, [])

    def test_replayed_overlap_and_hidden_bridge(self):
        rows = [event(i) for i in (2000, 5000, 8000, 11000)]
        data = cal.evaluate(13000, [], rows, [])["all"]
        self.assertEqual((data["replay_ms"], data["union_ms"]), (14000, 13000))
        rows = [event(5000), dict(event(7500), level=2), event(10000)]
        data = cal.evaluate(15000, [], rows, [])
        self.assertEqual((data["all"]["replay_ms"], data["visible"]["replay_ms"]), (9000, 8000))
