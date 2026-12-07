"""Local HTTP application and the browser's JSON endpoints."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .library import DEMOS, Library
from .motion import clip_orientation, parse_clip, phases
from .practice import PracticeRoom
from .review import ReviewDesk
from .suggest import Suggestions, orientation_note
from stagevocab.teaching.desk import Document, TeachingDesk
from stagevocab.teaching.lessons import StaleOutline

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/studio.js": ("studio.js", "text/javascript"),
    "/studio.css": ("studio.css", "text/css"),
    "/classroom.css": ("classroom.css", "text/css"),
    **{"/"+name+".js":(name+".js","text/javascript") for name in
       ("classroom","class-controls","captures","class-timeline","class-rubric","class-outline","class-portraits","class-framing","class-week")},

}


class Studio:
    def __init__(self, path):
        self.library = Library(path)
        self.suggestions = Suggestions(self.library)
        self.reviews = ReviewDesk(self.library, self.suggestions)
        self.practice = PracticeRoom(self.library, self.reviews, self.suggestions)
        self.teaching = TeachingDesk(self.library)

    def inspect(self, clip):
        return {"clip": clip.record(), "id": clip.identity,
                "orientation": orientation_note(clip_orientation(clip)),
                "phases": [part.record() for part in phases(clip)],
                "ranking": self.suggestions.for_clip(clip)}

    def route(self, method, path, query, data):
        if path.startswith("/api/classroom/"):
            return self.teaching.routes(method,path,query,data)
        bits = path.strip("/").split("/")
        if method == "GET":
            if path == "/api/catalog":
                return {"words": [word.record() for word in self.library.vocabulary().values()],
                        "demos": [{"id": key, "title": row[0], "note": row[1]}
                                  for key, row in DEMOS.items()]}
            if path == "/api/reviews":
                return self.reviews.list(query.get("clip", [None])[0],
                                         misses_only=query.get("misses") == ["1"])
            if path == "/api/exercises":
                return self.practice.list()
            if len(bits) == 3 and bits[0] == "api":
                _, group, key = bits
                if group == "clips":
                    return self.inspect(self.library.get(key))
                if group == "media":
                    return self.library.get(key).record()
                if group == "exemplars":
                    return self.library.exemplar(key).record()
                if group == "demos":
                    return self.library.sample(key)
                if group == "exercises":
                    return self.practice.get(int(key))
        if method == "POST":
            if path == "/api/clips":
                clip = parse_clip(data)
                return {"id": self.library.put(clip)}
            if path == "/api/reviews":
                clip_id = data.get("clip_id")
                if not isinstance(clip_id, str):
                    raise ValueError("需要源片标识")
                return self.reviews.confirm(clip_id, data.get("word_id"), data.get("rationale", ""))
            if path == "/api/exercises":
                return self.practice.create(positive_int(data.get("review_id")))
            if len(bits) == 4 and bits[:2] == ["api", "exercises"] and bits[3] == "answer":
                choice = data.get("choice")
                if not isinstance(choice, str):
                    raise ValueError("需要一个词义选项")
                return self.practice.answer(int(bits[2]), choice)
        raise KeyError("找不到页面或接口")


def positive_int(value):
    if type(value) is not int or value < 1:
        raise ValueError("需要有效的确认编号")
    return value


def handler(studio):
    class StudioHandler(BaseHTTPRequestHandler):
        def send_data(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status, data):
            self.send_data(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                           "application/json")

        def do_GET(self):
            self.handle_route("GET")

        def do_POST(self):
            self.handle_route("POST")

        def handle_route(self, method):
            url = urlsplit(self.path)
            if method == "GET" and url.path in ASSETS:
                name, content_type = ASSETS[url.path]
                return self.send_data(200, (STATIC / name).read_bytes(), content_type)

            try:
                payload = {}
                if method == "POST":
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 1_000_000:
                        raise ValueError("请求体大小无效")
                    payload = json.loads(self.rfile.read(length))
                    if not isinstance(payload, dict):
                        raise ValueError("请求体须为 JSON 对象")
                data = studio.route(method, url.path, parse_qs(url.query), payload)
            except KeyError as exc:
                return self.send_json(404, {"error": exc.args[0]})
            except StaleOutline as exc:
                return self.send_json(409, {"error": str(exc)})
            except (ValueError, UnicodeError) as exc:
                return self.send_json(400, {"error": str(exc)})
            if isinstance(data,Document):
                return self.send_data(200,data.data.encode('utf-8'),data.mime)
            self.send_json(200, data)

    return StudioHandler


def make_server(path, host, port):
    return ThreadingHTTPServer((host, port), handler(Studio(path)))


def main():
    parser = argparse.ArgumentParser(description="StageVocab 教学工作台")
    parser.add_argument("--db", default="stagevocab.sqlite3")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with make_server(args.db, args.host, args.port) as server:
        print(f"StageVocab http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
