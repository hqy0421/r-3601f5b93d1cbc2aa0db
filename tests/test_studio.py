import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from stagevocab.library import Library, reverse_wrist_swing, rotated, synthetic
from stagevocab.motion import (body_points, clip_orientation, frame_orientation,
                               parse_clip, phases)
from stagevocab.suggest import Suggestions
from stagevocab.web import make_server


class MotionTests(unittest.TestCase):
    def test_canonical_identity_tracks_frames_and_timestamps(self):
        clip = synthetic("wing")
        reordered = {"frames": [
            {"joints": dict(reversed(list(frame["joints"].items()))), "at": frame["at"]}
            for frame in clip.record()["frames"]
        ]}
        self.assertEqual(parse_clip(reordered).identity, clip.identity)
        reordered["frames"][-1]["at"] += 1
        self.assertNotEqual(parse_clip(reordered).identity, clip.identity)

    def test_parse_rejects_missing_joints_and_duplicate_timestamps(self):
        source = synthetic("wing").record()
        del source["frames"][8]["joints"]["right_wrist"]
        with self.assertRaisesRegex(ValueError, "七个关节"):
            parse_clip(source)
        source = synthetic("wing").record()
        source["frames"][8]["at"] = source["frames"][7]["at"]
        with self.assertRaisesRegex(ValueError, "严格递增"):
            parse_clip(source)

    def test_phase_intervals_cover_source_once_and_measure_real_change(self):
        clip = synthetic("wing")
        parts = phases(clip)
        occupied = [index for part in parts for index in range(part.start, part.stop)]
        self.assertEqual(occupied, list(range(len(clip.frames))))
        self.assertGreater(parts[1].values["right_travel"], parts[0].values["right_travel"])
        self.assertGreater(parts[1].values["right_height"], phases(synthetic("seed"))[1].values["right_height"])

    def test_rank_uses_motion_and_returns_real_evidence(self):
        with TemporaryDirectory() as directory:
            library = Library(Path(directory) / "lesson.sqlite3")
            suggestions = Suggestions(library)
            for label in ("wing", "seed", "gather", "shelter", "marker"):
                clip = synthetic(label, 1.4, 9)
                result = suggestions.for_clip(clip)
                self.assertEqual(result[0]["word"]["id"], label)
                self.assertLess(result[0]["distance"], .001)
            motion = phases(synthetic("wing"))
            result = suggestions.contrast("wing", "seed")
            self.assertEqual(result["rival"]["id"], "seed")
            for detail in result["evidence"]:
                part = next(part for part in motion if part.name == detail["phase"])
                self.assertEqual(detail["source"], [part.start, part.stop])
                self.assertAlmostEqual(detail["actual"], part.values[detail["metric"]], places=3)

    def test_plane_rotation_keeps_word_judgment_but_orientation_is_reported(self):
        with TemporaryDirectory() as directory:
            library = Library(Path(directory) / "lesson.sqlite3")
            suggestions = Suggestions(library)
            for label in ("wing", "seed", "gather", "shelter", "marker"):
                level = synthetic(label)
                for degrees in (15, 37, 53, 90, -60, 180):
                    turned = rotated(level, degrees)
                    self.assertAlmostEqual(clip_orientation(turned), degrees, delta=.01)
                    ranked = suggestions.for_clip(turned)
                    self.assertEqual(ranked[0]["word"]["id"], label,
                                     f"{label} rotated {degrees} mis-ranked")
                    self.assertLess(ranked[0]["distance"], .001)
                    note = ranked[0]["orientation"]
                    self.assertEqual(note["image_tilt_deg"], round(clip_orientation(turned), 4))
                    self.assertIn("画面", note["image_axes"])
                    self.assertIn("身体", note["body_axes"])
                    for detail in ranked[0]["evidence"]:
                        self.assertAlmostEqual(
                            detail["source_orientation"]["image_tilt_deg"], degrees, delta=.01)
                        self.assertEqual(
                            detail["reference_orientation"]["image_tilt_deg"], 0.0)

    def test_rotation_normalization_matches_level_body_coordinates(self):
        level = synthetic("wing")
        turned = rotated(level, 41)
        orientation = clip_orientation(turned)
        self.assertAlmostEqual(orientation, 41, delta=.01)
        for index, (a, b) in enumerate(zip(level.frames, turned.frames)):
            for (pa, pb) in zip(body_points(a), body_points(b, orientation)):
                self.assertAlmostEqual(pa[0], pb[0], places=5)
                self.assertAlmostEqual(pa[1], pb[1], places=5)
        # The raw image coordinates must still show the camera's real angle.
        self.assertAlmostEqual(frame_orientation(turned.frames[0]), 41, delta=.01)
        self.assertEqual(frame_orientation(level.frames[0]), 0.0)

    def test_real_swing_direction_stays_distinguishable_under_rotation(self):
        wing = synthetic("wing")
        reversed_swing = reverse_wrist_swing(wing)
        stroke = phases(wing)[1].values
        reversed_stroke = phases(reversed_swing)[1].values
        # Opposite wrist aim flips the signed travel but keeps the path length,
        # so direction is carried by sign, not by magnitude.
        self.assertAlmostEqual(stroke["right_travel"], -reversed_stroke["right_travel"], places=5)
        self.assertAlmostEqual(stroke["right_path"], reversed_stroke["right_path"], places=5)
        self.assertNotEqual(stroke["right_travel"] > 0, reversed_stroke["right_travel"] > 0)
        for degrees in (0, 37, -53, 120):
            turned = rotated(reversed_swing, degrees)
            values = phases(turned)[1].values
            # Rotation must neither erase the reversed sign nor change its size.
            self.assertAlmostEqual(values["right_travel"],
                                   reversed_stroke["right_travel"], places=4)
            self.assertNotEqual(values["right_travel"] > 0, stroke["right_travel"] > 0,
                                f"direction lost after rotating {degrees} degrees")
            # And the level original keeps its own sign through the same rotation.
            turned_wing = phases(rotated(wing, degrees))[1].values
            self.assertGreater(turned_wing["right_travel"], 0)
            self.assertLess(values["right_travel"], 0)


class HTTPStudioTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "lesson.sqlite3"
        self.server = make_server(self.path, "127.0.0.1", 0)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def stop(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def api(self, path, payload=None):
        args = {} if payload is None else {
            "data": json.dumps(payload).encode(), "headers": {"Content-Type": "application/json"}
        }
        with urlopen(Request(self.url + "/api" + path, **args), timeout=3) as response:
            return json.load(response)

    def test_rotated_clip_keeps_ranking_and_exposes_orientation_evidence(self):
        turned = rotated(synthetic("wing"), 47)
        clip_id = self.api("/clips", turned.record())["id"]
        inspected = self.api("/clips/" + clip_id)
        self.assertAlmostEqual(inspected["orientation"]["image_tilt_deg"], 47, delta=.01)
        self.assertIn("画面", inspected["orientation"]["image_axes"])
        self.assertIn("身体", inspected["orientation"]["body_axes"])
        self.assertEqual(inspected["ranking"][0]["word"]["id"], "wing")
        self.assertLess(inspected["ranking"][0]["distance"], .001)
        detail = inspected["ranking"][0]["evidence"][0]
        self.assertAlmostEqual(
            detail["source_orientation"]["image_tilt_deg"], 47, delta=.01)
        self.assertEqual(detail["reference_orientation"]["image_tilt_deg"], 0.0)
        # Clicking the evidence opens the original frame with both directions.
        frame = self.api("/classroom/clips/" + clip_id + "/frame",
                         {"index": detail["source"][0]})
        self.assertAlmostEqual(frame["orientation_deg"], 47, delta=.01)
        self.assertIn("image_axes", frame)
        self.assertIn("body_axes", frame)
        wrist = next(joint for joint in frame["joints"] if joint["id"] == "right_wrist")
        level = self.api("/exemplars/wing")["frames"][frame["index"]]["joints"]["right_wrist"]
        self.assertNotAlmostEqual(wrist["x"], level[0], places=2)  # raw image direction differs
        level_clip = self.api("/clips", synthetic("wing").record())["id"]
        level_frame = self.api("/classroom/clips/" + level_clip + "/frame",
                               {"index": frame["index"]})
        level_wrist = next(joint for joint in level_frame["joints"]
                           if joint["id"] == "right_wrist")
        self.assertAlmostEqual(wrist["body_x"], level_wrist["body_x"], places=4)
        self.assertAlmostEqual(wrist["body_y"], level_wrist["body_y"], places=4)

    def test_public_flow_from_demo_to_miss_and_attempt(self):
        with urlopen(self.url + "/", timeout=3) as page:
            self.assertIn(b"/studio.js", page.read())
        demo = self.api("/demos/overlap")
        clip_id = demo["id"]
        reviewed = self.api("/clips/" + clip_id)
        self.assertEqual(reviewed["ranking"][0]["word"]["id"], "wing")
        review = self.api("/reviews", {"clip_id": clip_id, "word_id": "seed", "rationale": "教学语境"})
        self.assertEqual(review["outcome"], "错例")
        self.assertEqual(review["proposed"]["id"], "wing")
        self.assertEqual(self.api("/reviews?misses=1")[0]["id"], review["id"])
        request = {"review_id": review["id"]}
        exercise = self.api("/exercises", request)
        self.assertEqual(exercise, self.api("/exercises", request))
        self.assertEqual(exercise["clip_id"], clip_id)
        self.assertNotIn("answer", exercise)
        self.assertNotIn("contrast", exercise)
        frames = self.api("/media/" + clip_id)["frames"]
        self.assertEqual(exercise["segments"][-1]["stop"], len(frames))
        self.assertEqual(frames, reviewed["clip"]["frames"])
        exercise_path = f"/exercises/{exercise['id']}"
        wrong = self.api(exercise_path + "/answer", {"choice": "wing"})
        right = self.api(exercise_path + "/answer", {"choice": "seed"})
        self.assertFalse(wrong["correct"])
        self.assertTrue(right["correct"])
        self.assertEqual(wrong["contrast"]["rival"]["id"], "wing")
        self.assertGreater(right["attempt_id"], wrong["attempt_id"])
        with Library(self.path).write() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 2)

    def test_import_replay_and_bad_submission(self):
        payload = synthetic("seed", 1.25).record()
        imported = self.api("/clips", payload)
        self.assertEqual(imported, self.api("/clips", payload))
        self.assertEqual(self.api("/media/" + imported["id"]), json.loads(json.dumps(payload)))
        for path, invalid in (
            ("/reviews", {"clip_id": imported["id"], "word_id": "unknown"}),
            ("/clips", {"frames": []}),
            ("/exercises", {"review_id": True}),
        ):
            with self.subTest(path=path), self.assertRaises(HTTPError) as failure:
                self.api(path, invalid)
            self.assertEqual(failure.exception.code, 400)
        self.assertEqual(self.api("/reviews"), [])
        self.assertEqual(self.api("/exercises"), [])


if __name__ == "__main__":
    unittest.main()
