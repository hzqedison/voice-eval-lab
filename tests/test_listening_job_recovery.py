"""Synthetic, offline regressions for subscription and cache recovery."""
import threading
import time
import unittest
from unittest.mock import Mock, patch

import test_listening_acoustic
from vc_eval.workbench.listening import acoustic_jobs as jobs
from vc_eval.workbench.store import encode


class Recovery(unittest.TestCase):
    def setUp(self):
        base = test_listening_acoustic.AcousticTests()
        self.addCleanup(base.doCleanups)
        base.setUp()
        self.q = base.service.acoustic
        self.a, self.b = base.a, base.b
        self.cache = self.q.cache
        self.db = base.db
        for track in jobs.TRACKS:
            self.cache.put(self.cache.key(self.a, track), dict(
                track=track, duration=3000, step=20, pitch=[None]*150, level=[-4]*150))
        self.result = dict(track="events", events=[], coverage={}, duration=3000)
        self.settings = jobs.resolve({})

    def edit(self, sql, *args):
        with self.db.lock, self.db.conn as db:
            db.execute(sql, args)

    def change(self, row, **fields):
        saved = self.q.owner.check_job(row)
        saved.update(fields)
        self.edit("UPDATE dry_jobs SET result=? WHERE id=?", encode(saved), row["job"])

    def key(self, row):
        return self.q.context(row, self.settings)[0]

    def lookup(self, row):
        return self.q.request(dict(row, op="lookup", events=True))

    def wait(self, row, token):
        for _ in range(500):
            status = self.q.poll(row, token)
            if status["state"] not in self.q.active:
                return status
            time.sleep(.01)
        self.fail(status)

    def test_invalid_text_index_and_repair(self):
        self.change(self.b, analysis="second")
        for row in (self.a, self.b):
            self.cache.put(self.key(row), self.result)
        self.edit("UPDATE acoustic_cache SET payload=CAST(X'FF' AS TEXT) WHERE key=?", self.key(self.b))
        index = self.q.request(dict(op="index", run=self.a["run"], items=[self.a, self.b]))
        self.assertEqual(list(index["items"]), [self.a["job"]])
        bad = self.lookup(self.b)
        self.assertEqual(bad["invalidated"], ["events"])
        self.assertEqual(bad["missing"], ["events"])
        with patch.object(jobs.events, "analyse", return_value=self.result):
            token = self.q.request(dict(self.b, op="retry", events=True))["token"]
            self.assertEqual(self.wait(self.b, token)["state"], "done")
        self.assertEqual(self.lookup(self.b)["invalidated"], [])

    def test_invalid_size_isolated_on_index_and_direct_batch_repair(self):
        self.change(self.b, analysis="second")
        self.cache.put(self.key(self.a), self.result)
        key = self.key(self.b)
        for rows in ([self.a, self.b], [self.b, self.a]):
            for op in ("index", "start"):
                with self.subTest(first=rows[0]["job"], op=op):
                    self.cache.put(key, self.result)
                    self.edit("UPDATE acoustic_cache SET size=CAST(X'FF' AS TEXT) WHERE key=?", key)
                    request = dict(op=op, run=self.a["run"], items=rows)
                    with patch.object(jobs.events, "analyse", return_value=self.result) as calc:
                        if op == "index":
                            self.assertEqual(list(self.q.request(request)["items"]), [self.a["job"]])
                            bad = self.lookup(self.b)
                            self.assertEqual(bad["invalidated"], ["events"])
                            self.assertEqual(bad["missing"], ["events"])
                            token = self.q.request(dict(self.b, op="retry", events=True))["token"]
                            statuses = [self.wait(self.b, token)]
                        else:
                            results = self.q.request(dict(request, priority="batch", events=True))["items"]
                            self.assertEqual(len(results), 2)
                            statuses = [self.wait(row, item["token"]) for row, item in zip(rows, results)]
                        for status in statuses:
                            self.assertEqual(status["state"], "done", status)
                            self.assertEqual(status["finished"], ["dry", "output", "events"])
                        calc.assert_called_once()
                    repaired = self.lookup(self.b)
                    self.assertEqual(repaired["invalidated"], [])
                    self.assertEqual(repaired["missing"], [])
                    self.assertEqual(len(self.q.request(dict(request, op="index"))["items"]), 2)

    def test_invalid_size_does_not_block_unrelated_eviction(self):
        self.edit("DELETE FROM acoustic_cache")
        self.cache.budget = len(encode(self.result).encode())
        self.cache.put("bad", self.result)
        self.edit("UPDATE acoustic_cache SET size=CAST(X'FF' AS TEXT) WHERE key='bad'")
        self.cache.put("good", self.result)
        self.assertEqual(self.cache.read("good"), self.result)
        self.assertFalse(self.db.query("SELECT 1 FROM acoustic_cache WHERE key='bad'"))

    def test_overflow_and_root_damage(self):
        self.cache.put("bad", self.result)
        self.edit("UPDATE acoustic_cache SET size=9223372036854775807 WHERE key='bad'")
        self.cache.put("good", self.result)
        self.assertEqual(self.cache.read("good"), self.result)
        self.assertIsNone(self.cache.read("bad"))
        self.cache.put(self.key(self.a), self.result)
        saved = self.q.owner.check_job(self.b)
        for raw in ("null", "[1]", "{", encode(dict(saved, length="3")), b"\xff"):
            self.edit("UPDATE dry_jobs SET result=CAST(? AS TEXT) WHERE id=?", raw, self.b["job"])
            for rows in ([self.a, self.b], [self.b, self.a]):
                request = dict(run=self.a["run"], items=rows)
                index = self.q.request(dict(request, op="index"))
                self.assertEqual(list(index["items"]), [self.a["job"]])
                batch = self.q.request(dict(request, op="start", priority="batch", events=True))
                self.assertIn("token", batch["items"][rows.index(self.a)])
                self.assertIn("报告", batch["items"][rows.index(self.b)]["error"])

    def test_null_report_fields_isolated_on_index_and_batch_recompute(self):
        for field in ("metrics", "versions"):
            self.change(self.b, metrics={}, versions={}, analysis="second")
            self.cache.put(self.key(self.b), self.result)
            self.change(self.b, **{field: None})
            for rows in ([self.a, self.b], [self.b, self.a]):
                request = dict(run=self.a["run"], items=rows)
                with self.subTest(field=field, first=rows[0]["job"], op="index"):
                    self.cache.put(self.key(self.a), self.result)
                    index = self.q.request(dict(request, op="index"))
                    self.assertEqual(list(index["items"]), [self.a["job"]])
                with self.subTest(field=field, first=rows[0]["job"], op="start"):
                    self.edit("DELETE FROM acoustic_cache WHERE key=?", self.key(self.a))
                    with patch.object(jobs.events, "analyse", return_value=self.result) as calc:
                        batch = self.q.request(dict(request, op="start", priority="batch", events=True))
                        good = batch["items"][rows.index(self.a)]
                        self.assertEqual(self.wait(self.a, good["token"])["state"], "done")
                        self.assertIn(field, batch["items"][rows.index(self.b)]["error"])
                        calc.assert_called_once()
                    self.assertEqual(self.lookup(self.a)["missing"], [])
            for op, events in (("lookup", False), ("lookup", True), ("retry", True)):
                with self.subTest(field=field, op=op, events=events):
                    with self.assertRaisesRegex(ValueError, field):
                        self.q.request(dict(self.b, op=op, events=events))

    def test_misfiled_intact_row(self):
        self.cache.put("other", self.result)
        self.edit("UPDATE acoustic_cache SET key=? WHERE key='other'", self.key(self.a))
        self.assertEqual(self.lookup(self.a)["missing"], ["events"])

    def test_report_changed_before_publish(self):
        def refresh(*args):
            self.change(self.a, analysis="new")
            return self.result

        old = self.key(self.a)
        with patch.object(jobs.events, "analyse", side_effect=refresh):
            status = self.wait(self.a, self.q.start(self.a, "current", True))
        self.assertEqual(status["state"], "failed")
        self.assertIn("报告已更新", status["errors"]["events"])
        self.assertIsNone(self.cache.read(old))

    def test_hit_and_later_poll_recheck_each_report(self):
        self.cache.put(self.key(self.a), self.result)
        token = self.q.start(self.a, "current", True)
        self.assertEqual(self.wait(self.a, token)["state"], "done")
        self.change(self.a, analysis="new")
        self.assertEqual(self.q.poll(self.a, token)["state"], "failed")
        self.assertEqual(self.lookup(self.b)["missing"], [])

    def test_partial_snapshot_key(self):
        metrics = dict(acoustic=dict(schema=2), clicks=[dict(start=0, end=.1)])
        self.change(self.a, metrics=metrics)
        self.cache.put(self.key(self.a), self.result)
        self.change(self.a, metrics=dict(metrics, clicks=[]))
        self.assertEqual(self.lookup(self.a)["missing"], ["events"])

    def test_failure_and_cancel_reuse_only_successful_memo(self):
        for action in ("failure", "cancel"):
            with self.subTest(action=action):
                self.change(self.a, analysis=action)
                compute = Mock(return_value=[1])
                entered, resume = threading.Event(), threading.Event()

                def analyse(pair, curves, saved, singing, params, memo):
                    values = memo("foundation", [], compute)
                    if not entered.is_set():
                        values.append(2)
                        entered.set()
                        resume.wait(3)
                        if action == "failure":
                            raise ValueError("textures")
                    else:
                        self.assertEqual(values, [1])
                    return self.result

                with patch.object(jobs.events, "analyse", analyse):
                    first = self.q.start(self.a, "current", True)
                    self.assertTrue(entered.wait(3))
                    if action == "cancel":
                        self.q.poll(self.a, first, True)
                    resume.set()
                    self.assertIn(self.wait(self.a, first)["state"], ("failed", "cancelled"))
                    self.assertEqual(self.lookup(self.a)["missing"], ["events"])
                    retry = self.q.start(self.a, "current", True)
                    self.assertEqual(self.wait(self.a, retry)["state"], "done")
                    compute.assert_called_once()

    def test_limits_preserve_previous_payload(self):
        for part, limit in (("events", 524288), ("dry", 524288), ("profile-output", 4194304)):
            frame = dict(track=part, data="中")
            frame["data"] += "x" * (limit - len(encode(frame).encode()))
            smaller = dict(frame, data=frame["data"][:-1])
            self.cache.put(part, smaller)
            self.assertEqual(self.cache.read(part), smaller)
            self.cache.put(part, frame)
            with self.assertRaisesRegex(ValueError, f"{limit+1}.*{limit}"):
                self.cache.put(part, dict(frame, data=frame["data"]+"x"))
            self.assertEqual(self.cache.read(part), frame)

    def test_event_overflow_keeps_tracks(self):
        with patch.object(jobs.events, "analyse", return_value=dict(self.result, data="x"*524288)):
            status = self.wait(self.a, self.q.start(self.a, "current", True))
        self.assertIn("事件超出缓存限制", status["errors"]["events"])
        self.assertEqual(self.lookup(self.a)["missing"], ["events"])

    def test_last_cancel_during_final_verification(self):
        original = self.q.owner.pair
        checking, release = threading.Event(), threading.Event()
        calculated = threading.Event()

        def verify(row):
            pair = original(row)
            if calculated.is_set():
                checking.set()
                release.wait(3)
            return pair

        def analyse(*args):
            calculated.set()
            return self.result

        with patch.object(self.q.owner, "pair", verify), patch.object(jobs.events, "analyse", analyse):
            token = self.q.start(self.a, "current", True)
            self.assertTrue(checking.wait(3))
            self.assertEqual(self.q.poll(self.a, token, True)["state"], "cancelled")
            release.set()
            fence = self.q.start(self.b, "current")
            self.assertEqual(self.wait(self.b, fence)["state"], "done")
        self.assertEqual(self.lookup(self.a)["missing"], ["events"])

    def test_peer_owns_original_version(self):
        entered, resume = threading.Event(), threading.Event()

        def analyse(*args):
            entered.set()
            resume.wait(3)
            return self.result

        with patch.object(jobs.events, "analyse", side_effect=analyse) as calc:
            first = self.q.start(self.a, "current", True)
            self.assertTrue(entered.wait(3))
            second = self.q.start(self.b, "batch", True)
            self.change(self.a, analysis="replacement")
            resume.set()
            self.assertEqual(self.wait(self.b, second)["state"], "done")
            self.assertEqual(self.wait(self.a, first)["state"], "failed")
            calc.assert_called_once()
        self.assertEqual(self.lookup(self.a)["missing"], ["events"])
        self.assertEqual(self.lookup(self.b)["missing"], [])

    def test_refresh_during_cache_hit(self):
        key = self.key(self.a)
        self.cache.put(key, self.result)
        read = self.cache.read

        def refresh(k, *args):
            data = read(k, *args)
            if k == key:
                self.change(self.a, analysis="new")
            return data

        with patch.object(self.cache, "read", refresh):
            status = self.wait(self.a, self.q.start(self.a, "current", True))
        self.assertEqual(status["state"], "failed")
        self.assertNotIn("events", status["finished"])

    def test_oversized_intermediate_does_not_drop_next_success(self):
        def analyse(pair, curves, saved, singing, params, memo):
            memo("foundation", [], lambda: "x" * 524288)
            memo("clicks", [], lambda: [1])
            return self.result

        with patch.object(jobs.events, "analyse", analyse):
            status = self.wait(self.a, self.q.start(self.a, "current", True))
        self.assertIn("事件超出缓存限制", status["errors"]["events"])
        self.assertIn("foundation", status["errors"]["events"])
        stamp = self.q.context(self.a, self.settings)[3]
        key = self.cache.key(self.a, "clicks", [stamp, []])
        self.assertEqual(self.cache.read(key)["data"], [1])
