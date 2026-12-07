"""Create and grade a segmented exercise anchored to a teacher decision."""

import hashlib
import json

from stagevocab.motion import phases


class PracticeRoom:
    def __init__(self, library, reviews, suggestions):
        self.library = library
        self.reviews = reviews
        self.suggestions = suggestions

    def create(self, review_id):
        review = self.reviews.get(review_id)
        source = self.library.get(review["clip_id"])
        target = review["word"]
        ranked = [row["word"] for row in review["ranking"]]
        ranked_ids = {word["id"] for word in ranked}
        options = ranked + [word.record() for word in self.library.vocabulary().values()
                            if word.id not in ranked_ids]
        rivals = [word for word in options if word["id"] != target["id"]]
        same_family = [word for word in rivals if word["family"] == target["family"]]
        remaining = [word for word in rivals if word["family"] != target["family"]]
        top_rival = review["proposed"] if review["outcome"] == "错例" else (same_family or rivals)[0]
        other = [word for word in same_family + remaining if word["id"] != top_rival["id"]]
        choices = sorted([target, top_rival, *other[:1]], key=lambda word:
                         hashlib.sha256(f"{review_id}/{word['id']}".encode()).digest())
        contrast = self.suggestions.contrast(target["id"], top_rival["id"])
        data = {
            "review_id": review_id, "clip_id": review["clip_id"], "answer": target,
            "segments": [part.record() for part in phases(source)],
            "choices": [{"id": word["id"], "label": word["label"]} for word in choices],
            "contrast": contrast,
        }
        with self.library.write() as db:
            db.execute("INSERT OR IGNORE INTO exercises (review_id, data) VALUES (?, ?)",
                       (review_id, json.dumps(data, ensure_ascii=False)))
            row = db.execute("SELECT id FROM exercises WHERE review_id = ?", (review_id,)).fetchone()
        return self.get(row["id"])

    def load(self, exercise_id):
        with self.library.write() as db:
            row = db.execute("SELECT data FROM exercises WHERE id = ?", (exercise_id,)).fetchone()
        if row is None:
            raise KeyError("找不到练习")
        return json.loads(row["data"])

    def get(self, exercise_id):
        data = self.load(exercise_id)
        return {
            "id": exercise_id, "clip_id": data["clip_id"], "choices": data["choices"],
            "segments": [{key: part[key] for key in ("name", "start", "stop")}
                         for part in data["segments"]],
        }

    def list(self):
        with self.library.write() as db:
            rows = db.execute("""
                SELECT exercises.id, clip_id FROM exercises
                JOIN reviews ON reviews.id = exercises.review_id ORDER BY exercises.id DESC
            """).fetchall()
        return [dict(row) for row in rows]

    def answer(self, exercise_id, choice):
        data = self.load(exercise_id)
        if choice not in {word["id"] for word in data["choices"]}:
            raise ValueError("此词不在练习选项中")
        correct = data["answer"]["id"] == choice
        with self.library.write() as db:
            cursor = db.execute(
                "INSERT INTO attempts (exercise_id, choice, correct) VALUES (?, ?, ?)",
                (exercise_id, choice, int(correct)),
            )
            attempt_id = cursor.lastrowid
        return {"correct": correct, "answer": data["answer"], "contrast": data["contrast"],
                "selected": choice, "attempt_id": attempt_id}
