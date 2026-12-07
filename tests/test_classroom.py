import csv
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from stagevocab.library import synthetic
from stagevocab.motion import parse_clip, phases
from stagevocab.web import make_server


class ClassroomTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = make_server(Path(folder.name) / "stage.sqlite", "127.0.0.1", 0)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.clip = self.request("/demos/overlap")["id"]
        self.base = "/classroom/clips/" + self.clip
        self.defaults = self.request("/classroom/defaults")

    def stop(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, field, body=None, status=200):
        headers = {} if body is None else {"Content-Type": "application/json"}
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request("GET" if body is None else "POST", "/api" + field,
                               None if body is None else json.dumps(body).encode(), headers)
            result = connection.getresponse()
            data = result.read().decode("utf-8-sig")
            self.assertEqual(result.status, status, data)
            return json.loads(data) if result.getheader("Content-Type").startswith("application/json") else data
        finally:
            connection.close()

    def test_labels_notes_and_review_keep_exact_source_frame(self):
        raw_before = self.request("/clips/" + self.clip)
        labels = {"title": "教师台试片", "room": "东边教室", "camera": "地面机位", "tags": ["practice"], "remarks": "补光"}
        saved = self.request(self.base + "/labels", labels)["labels"]
        self.assertEqual({key: saved[key] for key in labels}, labels)
        result = self.request("/classroom/clips?tag=practice")["rows"]
        self.assertEqual([row["id"] for row in result], [self.clip])
        note = self.request(self.base + "/remark", {"frame": 2, "category": "课堂", "author": "韩老师", "text": "观察右侧"})
        self.assertEqual(note["at"], raw_before["clip"]["frames"][2]["at"])
        self.request(self.base + "/remark-review", {"id": note["id"], "by": "陈老师"})
        latest = self.request(self.base + "/remark")["notes"][0]
        self.assertEqual(latest["reviewed"]["by"], "陈老师")
        self.assertIn("观察右侧", self.request(self.base + "/capture.html"))
        self.assertEqual(self.request("/clips/" + self.clip), raw_before)

    def test_timing_and_csv_bind_real_original_frames(self):
        motion = synthetic("wing").record()
        for index, frame in enumerate(motion["frames"]):
            if index >= 5:
                frame["at"] += 500
        identity = self.request("/clips", motion)["id"]
        root = "/classroom/clips/" + identity
        report = self.request(root + "/timeline")
        self.assertTrue(any(finding["kind"] == "不等间隔" and finding["frame"] == 5 for finding in report["flags"]))
        table = self.request(root + "/coordinates", {"start": 4, "stop": 6, "joint": "right_wrist"})
        readings = list(csv.DictReader(StringIO(table)))
        self.assertEqual([item["frame"] for item in readings], ["5", "6"])
        self.assertEqual(int(readings[1]["time_ms"]), motion["frames"][5]["at"])
        self.assertEqual(float(readings[1]["image_x"]), motion["frames"][5]["joints"]["right_wrist"][0])
        self.request(root + "/coordinates", {"start": 4, "stop": 4, "joint": ""}, 400)

    def test_framing_and_teacher_rubric_use_native_coordinates_and_phase(self):
        initial = self.request(self.base + "/framing")
        self.assertEqual(self.request(self.base + "/framing", initial)["outside"], 0)
        adjusted = dict(initial, width=2, margin=1)
        self.assertGreater(self.request(self.base + "/framing", adjusted)["outside"], 0)
        self.assertIn("需复核源片位置", self.request(self.base + "/framing-print", adjusted))
        raw = self.defaults["rubric"]
        verdict = self.request(self.base + "/observe", raw)
        source = parse_clip(self.request("/media/" + self.clip))
        phase = next(item for item in phases(source) if item.name == verdict["checks"][0]["phase"])
        self.assertEqual(verdict["checks"][0]["range"], [phase.start, phase.stop])
        self.assertAlmostEqual(verdict["checks"][0]["value"], phase.values[verdict["checks"][0]["metric"]])
        self.assertIn("<svg", self.request(self.base + "/observe-print", raw))
        self.request("/classroom/rubrics", {"id": "spring", "version": 0, "data": raw})
        self.assertEqual(self.request("/classroom/rubrics/spring")["data"], raw)

    def test_saved_lesson_uses_native_times_and_old_editor_cannot_replace_it(self):
        outline = dict(self.defaults["outline"], date="2026-12-04", room=" 排练室 ", name="教师观察")
        outline["items"].append({"id": "observe", "title": "看主动作", "kind": "观察动作", "clip": self.clip,
                                 "phase": "主动作", "repeats": 2, "minutes": 5, "note": ""})
        first = self.request("/classroom/lessons", {"id": "trial", "version": 0, "data": outline})
        self.assertEqual(first["data"]["room"], "排练室")
        chosen = first["outline"]["rows"][1]
        self.assertEqual(chosen["play_ms"], 2 * (chosen["recording"]["end"] - chosen["recording"]["at"]))
        self.assertEqual(chosen["to_ms"] - chosen["from_ms"], 300_000 + chosen["play_ms"])
        self.request("/classroom/lessons", {"id": "trial", "version": 0, "data": outline}, 409)
        self.request("/classroom/lessons", {"id": "overlap", "version": 0, "data": outline}, 409)
        adjacent = dict(outline, start=645, end=670)
        self.request("/classroom/lessons", {"id": "after", "version": 0, "data": adjacent})
        schedule = self.request("/classroom/week?date=2026-12-04")
        self.assertEqual((schedule["classes"], schedule["minutes"]), (2, 70))
        self.assertIn("教师观察", self.request("/classroom/week.csv?date=2026-12-04"))
        self.assertIn("DTSTART:20261204T100000", self.request("/classroom/lessons/trial/calendar.ics"))
        self.assertIn("<svg", self.request("/classroom/lessons/trial/cue-cards.html"))
