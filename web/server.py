"""Web demo server (standard library only).

Run:  python web/server.py [--port 8000]      then open http://127.0.0.1:8000
"""
import argparse
import json
import math
import os
import re
import sys
import threading
import time
import traceback
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from nest import blf, solve_sparrow, sparrow_bridge      # noqa: E402
from nest.checker import check                           # noqa: E402
from nest.geometry import instance_from_dict             # noqa: E402
from nest.site_format import to_site                     # noqa: E402

STATIC = os.path.join(ROOT, "web", "static")
<<<<<<< HEAD
TRAIN_CANDIDATES = (
    os.path.join(ROOT, "dataset", "train"),
    os.path.join(ROOT, "ITHackathon-main", "train"),
    os.path.join(ROOT, "ITHackathon", "train"),
)
SAMPLE_RE = re.compile(r"^set_\d{6}\.json$")
MAX_BODY = 32 * 1024 * 1024
FAST_SECONDS = 30
STRONG_SECONDS = 120
TIME_LIMIT_MAX = STRONG_SECONDS
=======
TRAIN = os.path.join(ROOT, "dataset", "train")
SAMPLE_RE = re.compile(r"^set_\d{6}\.json$")
MAX_BODY = 32 * 1024 * 1024
TIME_LIMIT_MAX = 115          # stay inside the contest's 2 minutes per set
>>>>>>> origin/main

JOBS = {}
JOBS_LOCK = threading.Lock()
SOLVE_LOCK = threading.Lock()  # one solve at a time: both engines use most CPU cores


<<<<<<< HEAD
def train_dir():
    """Return the first training dataset directory containing sample JSON files."""
    for path in TRAIN_CANDIDATES:
        if os.path.isdir(path) and any(SAMPLE_RE.match(f) for f in os.listdir(path)):
            return path
    for entry in sorted(os.listdir(ROOT)):
        path = os.path.join(ROOT, entry, "train")
        if os.path.isdir(path) and any(SAMPLE_RE.match(f) for f in os.listdir(path)):
            return path
    return TRAIN_CANDIDATES[0]


=======
>>>>>>> origin/main
def sparrow_available():
    return os.path.exists(sparrow_bridge.SPARROW_EXE)


def summarize(inst):
    ub = inst.L * inst.W / inst.set_area
    return {
        "L": inst.L, "W": inst.W,
        "types": [{"id": p.id, "quantity": p.quantity, "area": p.area,
                   "vertices": p.vertices, "radius": p.radius} for p in inst.pieces],
        "set_area": inst.set_area,
        "pieces_per_set": inst.pieces_per_set,
        "area_bound": ub,
        "max_sets": int(math.floor(ub + 1e-9)),
    }


def result_stats(inst, sol, seconds, engine):
    res = check(inst, sol)
    return {
        "engine": engine,
        "valid": res["valid"],
        "n": res["n"],
        "utilization": res["utilization"],
        "waste_area": res["waste_area"],
        "fabric_area": inst.L * inst.W,
        "area_bound": inst.L * inst.W / inst.set_area,
        "pieces": len(sol.get("placements", [])),
        "errors": res["errors"][:20],
        "seconds": seconds,
    }


def drop_until_valid(inst, sol):
    res = check(inst, sol)
    while not res["valid"] and sol["placements"]:
        last = max(p["set_id"] for p in sol["placements"])
        sol = {"placements": [p for p in sol["placements"] if p["set_id"] != last]}
        res = check(inst, sol)
    return sol


def run_job(job_id, inst, engine, seconds):
    job = JOBS[job_id]
<<<<<<< HEAD
    cond = job["cond"]

    def emit(ev_name, payload):
        with cond:
            job["events"].append((ev_name, payload))
            cond.notify_all()

    with SOLVE_LOCK:
        job["status"] = "running"
        job["started"] = time.time()
        emit("status", {"status": "running", "budget": seconds, "elapsed": 0.0})

        def log(msg):
            job["log"].append(msg)
            emit("log", {"line": msg, "elapsed": time.time() - job["started"]})

        def on_place(pl, trials=None):
            emit("place", {"placement": pl, "trials": trials or [], "elapsed": time.time() - job["started"]})

        def on_solution(sol, n):
            used = n * inst.set_area
            fabric = inst.L * inst.W
            emit("solution", {
                "solution": sol,
                "n": n,
                "utilization": used / fabric,
                "waste_area": fabric - used,
                "fabric_area": fabric,
                "pieces": len(sol.get("placements", [])),
                "elapsed": time.time() - job["started"],
            })

        try:
            if engine == "strong":
                if not sparrow_available():
                    log("Sparrow chưa build: dùng chiến lược mạnh dự phòng, 8 góc xoay")
                    angles = [k * math.pi / 4 for k in range(8)]
                    sol, _ = blf.solve(inst, time_limit=seconds, angles=angles,
                                       start_ratio=0.72, on_place=on_place, on_solution=on_solution)
                else:
                    sol, _ = solve_sparrow.solve(inst, seconds, log=log,
                                                 on_place=on_place, on_solution=on_solution)
            else:
                log("FAST MODE: solver nền nhanh, 4 góc xoay, dừng tại nghiệm hợp lệ tốt nhất")
                angles = [k * math.pi / 2 for k in range(4)]
                sol, _ = blf.solve(inst, time_limit=seconds, angles=angles,
                                   start_ratio=0.72, on_place=on_place, on_solution=on_solution)
=======
    with SOLVE_LOCK:
        job["status"] = "running"
        job["started"] = time.time()
        log = job["log"].append
        try:
            if engine == "strong":
                if not sparrow_available():
                    raise RuntimeError("Chưa build sparrow (engines/sparrow/target/release/sparrow.exe).")
                sol, _ = solve_sparrow.solve(inst, seconds, log=log)
            else:
                log("Solver nền: xếp tham lam theo biên phải, 4 góc xoay")
                angles = [k * math.pi / 2 for k in range(4)]
                sol, _ = blf.solve(inst, time_limit=seconds, angles=angles)
>>>>>>> origin/main
            sol = drop_until_valid(inst, sol)
            elapsed = time.time() - job["started"]
            job["result"] = {"solution": sol, "stats": result_stats(inst, sol, elapsed, engine)}
            job["status"] = "done"
            log(f"Xong: {job['result']['stats']['n']} bộ sau {elapsed:.1f} giây")
<<<<<<< HEAD
            emit("done", {"result": job["result"], "elapsed": elapsed})
        except Exception as e:  # report to the page instead of killing the thread
            job["status"] = "error"
            job["error"] = str(e)
            tb = traceback.format_exc(limit=2)
            job["log"].append(tb)
            emit("log", {"line": tb, "elapsed": (time.time() - job["started"]) if job.get("started") else 0.0})
            emit("job_error", {"error": str(e)})
=======
        except Exception as e:  # report to the page instead of killing the thread
            job["status"] = "error"
            job["error"] = str(e)
            log(traceback.format_exc(limit=2))
>>>>>>> origin/main


class Handler(BaseHTTPRequestHandler):
    server_version = "NestDemo/1.0"

    def log_message(self, fmt, *args):
        pass

    # ---------- helpers
    def send_json(self, obj, status=HTTPStatus.OK):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, msg, status=HTTPStatus.BAD_REQUEST):
        self.send_json({"error": msg}, status)

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            raise ValueError("Dữ liệu gửi lên rỗng hoặc quá lớn.")
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except json.JSONDecodeError:
            raise ValueError("JSON không hợp lệ.")

    def send_file(self, path, ctype):
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

<<<<<<< HEAD
    def stream_job(self, job):
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        cond = job["cond"]
        events = job["events"]
        cursor = 0
        while True:
            with cond:
                if cursor >= len(events) and job["status"] not in ("done", "error"):
                    cond.wait(timeout=0.4)
                batch = events[cursor:]
                cursor = len(events)
                finished = job["status"] in ("done", "error")
                started = job.get("started")
            try:
                if batch:
                    for ev_name, payload in batch:
                        line = f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                        self.wfile.write(line.encode("utf-8"))
                else:
                    tick = {"elapsed": (time.time() - started) if started else 0.0, "status": job["status"]}
                    self.wfile.write(f"event: tick\ndata: {json.dumps(tick)}\n\n".encode("utf-8"))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                break
            if finished and cursor >= len(events):
                break

=======
>>>>>>> origin/main
    # ---------- routes
    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if url.path in ("/", "/index.html"):
            return self.send_file(os.path.join(STATIC, "index.html"), "text/html; charset=utf-8")
        if url.path.startswith("/static/"):
            name = os.path.basename(url.path)
            path = os.path.join(STATIC, name)
            types = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                     ".svg": "image/svg+xml"}
            ext = os.path.splitext(name)[1]
            if ext in types and os.path.isfile(path):
                return self.send_file(path, types[ext])
            return self.send_error_json("Không có tệp này.", HTTPStatus.NOT_FOUND)
        if url.path == "/api/info":
<<<<<<< HEAD
            return self.send_json({
                "sparrow": sparrow_available(),
                "fast_seconds": FAST_SECONDS,
                "strong_seconds": STRONG_SECONDS,
                "time_limit_max": TIME_LIMIT_MAX,
            })
        if url.path == "/api/samples":
            tdir = train_dir()
            names = sorted(f for f in os.listdir(tdir) if SAMPLE_RE.match(f)) if os.path.isdir(tdir) else []
            return self.send_json({"names": names})
        if url.path == "/api/sample":
            name = (q.get("name") or [""])[0]
            tdir = train_dir()
            path = os.path.join(tdir, name)
            if not SAMPLE_RE.match(name) or not os.path.isfile(path):
                return self.send_error_json("Không tìm thấy bộ mẫu.", HTTPStatus.NOT_FOUND)
            with open(path, encoding="utf-8") as f:
=======
            return self.send_json({"sparrow": sparrow_available(), "time_limit_max": TIME_LIMIT_MAX})
        if url.path == "/api/samples":
            names = sorted(f for f in os.listdir(TRAIN) if SAMPLE_RE.match(f)) if os.path.isdir(TRAIN) else []
            return self.send_json({"names": names})
        if url.path == "/api/sample":
            name = (q.get("name") or [""])[0]
            if not SAMPLE_RE.match(name) or not os.path.isfile(os.path.join(TRAIN, name)):
                return self.send_error_json("Không tìm thấy bộ mẫu.", HTTPStatus.NOT_FOUND)
            with open(os.path.join(TRAIN, name), encoding="utf-8") as f:
>>>>>>> origin/main
                return self.send_json({"name": name, "input": json.load(f)})
        if url.path == "/api/job":
            job = JOBS.get((q.get("id") or [""])[0])
            if not job:
                return self.send_error_json("Không có tác vụ này.", HTTPStatus.NOT_FOUND)
            out = {k: job.get(k) for k in ("status", "engine", "budget", "log", "error", "result")}
            out["elapsed"] = time.time() - job["started"] if job.get("started") else 0
            return self.send_json(out)
<<<<<<< HEAD
        if url.path == "/api/stream":
            job = JOBS.get((q.get("id") or [""])[0])
            if not job:
                return self.send_error_json("Không có tác vụ này.", HTTPStatus.NOT_FOUND)
            return self.stream_job(job)
=======
>>>>>>> origin/main
        return self.send_error_json("Không có đường dẫn này.", HTTPStatus.NOT_FOUND)

    def do_POST(self):
        url = urlparse(self.path)
        try:
            body = self.read_json()
            if url.path == "/api/inspect":
                inst = instance_from_dict(body.get("input"))
                return self.send_json({"summary": summarize(inst)})
            if url.path == "/api/solve":
                inst = instance_from_dict(body.get("input"))
                engine = "strong" if body.get("engine") == "strong" else "fast"
<<<<<<< HEAD
                seconds = STRONG_SECONDS if engine == "strong" else FAST_SECONDS
                job_id = uuid.uuid4().hex[:12]
                with JOBS_LOCK:
                    JOBS[job_id] = {"status": "queued", "engine": engine, "budget": seconds, "log": [],
                                    "started": None, "events": [], "cond": threading.Condition()}
=======
                seconds = int(min(TIME_LIMIT_MAX, max(5, float(body.get("time") or 30))))
                if engine == "strong":
                    seconds = max(30, seconds)      # greedy floor + at least one useful sparrow round
                job_id = uuid.uuid4().hex[:12]
                with JOBS_LOCK:
                    JOBS[job_id] = {"status": "queued", "engine": engine, "budget": seconds, "log": [],
                                    "started": None}
>>>>>>> origin/main
                threading.Thread(target=run_job, args=(job_id, inst, engine, seconds), daemon=True).start()
                return self.send_json({"job_id": job_id})
            if url.path == "/api/check":
                inst = instance_from_dict(body.get("input"))
                sol = body.get("solution")
                if not isinstance(sol, dict):
                    raise ValueError("Đáp án phải là JSON có 'placements'.")
                return self.send_json({"stats": result_stats(inst, sol, None, "upload")})
            if url.path == "/api/site-format":
                inst = instance_from_dict(body.get("input"))
                return self.send_json(to_site(inst, body.get("solution")))
        except (ValueError, KeyError, TypeError) as e:
            return self.send_error_json(str(e) or "Dữ liệu không hợp lệ.")
        return self.send_error_json("Không có đường dẫn này.", HTTPStatus.NOT_FOUND)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Web demo: http://127.0.0.1:{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
