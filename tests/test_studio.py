import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from stagevocab.library import Library, synthetic
from stagevocab.motion import parse_clip, phases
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
