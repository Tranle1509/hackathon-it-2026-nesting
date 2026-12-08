"""Solvers that drive sparrow.

solve()        v8, block packing (see nest/blocks.py) aimed at one more set.
solve_strip()  v5, whole-fabric racing scheduler with two kinds of warm start:

1. A short greedy pass (blf) sets a floor: the answer is never worse.
2. Phase A: several sparrow processes pack n0+1, n0+2, ... sets in parallel. Each stops as soon as its
   strip fits the fabric (patched sparrow, --target-width). A slot that frees up first tries the next
   count "incrementally": the best n-set layout plus one extra set beside the fabric.
3. Phase B: every slot races on the smallest set count that does not fit yet. Most slots continue from
   its shortest strip so far ("tiếp"), a few start incrementally from the best n-set layout ("nối");
   tuning showed neither wins on every instance, so both run. When one succeeds the others are stopped
   and the race moves on to the next count.
Each result keeps the most complete sets inside a sliding window of length L (see sparrow_bridge.from_ext).

Usage: python -m nest.solve_sparrow input.json -o output.json [--time 110] [--svg out.svg]
"""
import argparse
import itertools
import json
import math
import os
import sys
import time
from collections import Counter

from . import sparrow_bridge as sb
from .checker import check
from .geometry import load_instance
from .render import render_svg

BASELINE_SECONDS = 6       # quick greedy floor
PHASE_A_SHARE = 0.45       # share of the sparrow time spent scanning set counts
WORKERS_EACH = 4           # sparrow separator threads per process
INC_SLOTS = 2              # phase-B slots that start from the best n-set layout + one extra set
HOPE_RATIO = 0.84          # phase A skips counts above this share of the area bound (best seen: 0.81)
SAFETY_SECONDS = 4         # checking + writing the answer after the last sparrow run
OVERSHOOT_SECONDS = 5      # sparrow finishes its current separation before stopping: ask for less time
HARD_STOP_SECONDS = 2      # kill whatever still runs this close to the total budget
MIN_JOB_SECONDS = 8        # do not start a sparrow run shorter than this
TARGET_SLACK = 0.05        # mm: stop sparrow once the strip is this much inside the fabric (f32 rounding)
POLL = 0.2


def threads_available():
    return max(4, (os.cpu_count() or 8) - 2)


def solve_strip(inst, time_limit=110, threads=None, margin=0.02, seed=0, log=None,
                baseline_seconds=BASELINE_SECONDS, workers_each=WORKERS_EACH):
    """v5. Returns (solution, n). time_limit is the total wall-clock budget in seconds."""
    from . import blf
    t_start = time.time()
    deadline = t_start + time_limit - SAFETY_SECONDS
    threads = threads or threads_available()
    slots = max(1, threads // workers_each)
    ub = inst.L * inst.W / inst.set_area
    cap = int(math.floor(ub + 1e-9))
    say = log or (lambda *_: None)
    clock = lambda: time.time() - t_start   # noqa: E731

    # 1) greedy floor
    angles = [k * math.pi / 2 for k in range(4)]
    base_sol, _ = blf.solve(inst, time_limit=baseline_seconds, angles=angles)
    base_res = check(inst, base_sol)
    best = {"sol": base_sol if base_res["valid"] else {"placements": []},
            "n": base_res["n"] if base_res["valid"] else 0,
            "sparrow": False}      # incremental warm starts only from a tight (sparrow) layout
    say(f"[{clock():5.1f}s] solver nền: {best['n']} bộ (trần diện tích {ub:.2f})")
    if best["n"] >= cap:
        return best["sol"], best["n"]

    sep = sb.separation(margin)
    target_width = inst.L - TARGET_SLACK
    layouts = {}            # n -> (strip width, sparrow solution) of the shortest strip seen
    running = {}            # SparrowJob -> n
    kinds = {}              # SparrowJob -> "mới" (from scratch) | "tiếp" (continues n's strip) | "nối" (incremental)
    seeds = itertools.count(seed + 1)

    def launch(n, until, warm=None, kind="mới"):
        secs = int(until - time.time()) - OVERSHOOT_SECONDS
        if secs < MIN_JOB_SECONDS or n > cap:
            return False
        ext = sb.to_ext(inst, n, sep, name=f"n{n}")
        job = sb.SparrowJob(ext, secs, workers_each, next(seeds), warm, target_width)
        running[job] = n
        kinds[job] = kind
        return True

    def incremental_warm():
        return sb.to_sparrow_solution(inst, best["sol"], extra_sets=1)

    def record(n, sol, kind):
        if sol is None:
            say(f"[{clock():5.1f}s]   n={n:3d} ({kind}): sparrow không trả kết quả")
            return
        width = sol["strip_width"]
        if n not in layouts or width < layouts[n][0]:
            layouts[n] = (width, sol)
        out, k = sb.from_ext(inst, sol, n)
        res = check(inst, out)
        say(f"[{clock():5.1f}s]   n={n:3d} ({kind}): dải dài {width:7.1f} mm ({width / inst.L:6.1%} tấm vải), "
            f"giữ được {k:3d} bộ, checker {'hợp lệ' if res['valid'] else 'LỖI'}")
        if res["valid"] and res["n"] > best["n"]:
            best["sol"], best["n"], best["sparrow"] = out, res["n"], True

    def kill_redundant():
        for job, n in list(running.items()):
            if n <= best["n"]:
                job.kill()
                del running[job]
                kinds.pop(job, None)

    def reap():
        """Collects finished jobs; returns how many finished."""
        finished = [j for j in running if j.done()]
        for job in finished:
            record(running.pop(job), job.result(), kinds.pop(job))
        if finished:
            kill_redundant()
        return len(finished)

    try:
        # 2) phase A: scan set counts above the floor; a slot that succeeds early takes the next count
        phase_a_end = time.time() + PHASE_A_SHARE * (deadline - time.time())
        hi = min(cap, max(best["n"] + 1, int(HOPE_RATIO * ub)), best["n"] + slots)
        counts = list(range(best["n"] + 1, hi + 1))
        order = (sorted(counts, reverse=True) * slots)[:slots]   # spare slots: extra seeds, highest counts first
        for n in order:
            if not launch(n, phase_a_end):
                break
        top = hi
        say(f"[{clock():5.1f}s] pha 1: sparrow thử n = {sorted(running.values())}, "
            f"{workers_each} luồng mỗi lượt, đến giây {phase_a_end - t_start:.0f}")
        while running and time.time() < deadline:
            time.sleep(POLL)
            if reap():
                while len(running) < slots:
                    busy = set(running.values())
                    free = [n for n in range(best["n"] + 1, top + 1) if n not in busy]
                    inc_busy = any(kinds[j] == "nối" and n == best["n"] + 1 for j, n in running.items())
                    if best["sparrow"] and not inc_busy and best["n"] < cap:
                        if not launch(best["n"] + 1, phase_a_end, incremental_warm(), "nối"):
                            break
                        top = max(top, best["n"] + 1)
                        continue
                    if free:
                        n = free[0]
                    elif best["n"] + 1 <= top:
                        n = best["n"] + 1          # second seed on the first count that does not fit yet
                    else:
                        top += 1
                        n = top
                    top = max(top, n)
                    if not launch(n, phase_a_end):
                        break

        # 3) phase B: race all slots on the next set count, warm-started from its shortest strip
        while best["n"] < cap and deadline - time.time() >= MIN_JOB_SECONDS:
            goal = best["n"] + 1
            n_inc = min(INC_SLOTS, slots - 1) if best["sparrow"] else 0
            if goal in layouts:
                warm = layouts[goal][1]
                for _ in range(slots - n_inc):
                    launch(goal, deadline, warm, "tiếp")
                how = f"{slots - n_inc} lượt tiếp từ dải {layouts[goal][0]:.1f} mm"
            else:
                for n in range(goal, goal + slots - n_inc):
                    launch(n, deadline)
                how = f"{slots - n_inc} lượt mới"
            if n_inc:
                inc = incremental_warm()
                for _ in range(n_inc):
                    launch(goal, deadline, inc, "nối")
                how += f", {n_inc} lượt nối từ {best['n']} bộ + 1 bộ"
            say(f"[{clock():5.1f}s] pha 2: đua n = {goal}: {how}")
            if not running:
                break
            hard_stop = t_start + time_limit - HARD_STOP_SECONDS
            while running and best["n"] < goal and time.time() < hard_stop:
                time.sleep(POLL)
                reap()
            if best["n"] < goal:
                break          # time is up without reaching the goal
            kill_redundant()
    finally:
        for job in list(running):
            job.kill()
    return best["sol"], best["n"]


BLOCK_PHASE_SHARE = 0.45   # share of the sparrow time for the first round of blocks
PHASE_B_CHUNK = 20         # s per phase-B run; the next run restarts from the best block (tuned: 16-20 >= 50)


def solve(inst, time_limit=110, threads=None, margin=0.02, seed=0, log=None,
<<<<<<< HEAD
          baseline_seconds=BASELINE_SECONDS, workers_each=WORKERS_EACH,
          on_place=None, on_solution=None):
=======
          baseline_seconds=BASELINE_SECONDS, workers_each=WORKERS_EACH):
>>>>>>> origin/main
    """v8, block packing aimed at one more set. Returns (solution, n); time_limit is the wall-clock budget.

    1. greedy floor (blf), on the main thread while phase A runs;
    2. phase A: one sparrow run per block size m (m sets in the shortest strip), in parallel; spare slots
       run a second seed of the most promising sizes. The best line-up of blocks along the fabric is a
       knapsack over block sizes in which neighbouring blocks slide together until their pieces are
       SEAM_CLEAR apart, and a block may be turned 180 degrees for a better seam (blocks.Lineups);
    3. phase B aims at n + 1 sets: the shortest mix of blocks for n + 1 sets overshoots the fabric by
       some mm, so every block size in that mix needs the same relative squeeze. All slots run ~20 s
       sparrow runs on those sizes (most used first), each warm-started from the best block so far with
       a new seed and that target width; after every run the mix and the targets are recomputed.
    """
    from . import blf
    from . import blocks as bk
    t_start = time.time()
    deadline = t_start + time_limit - SAFETY_SECONDS
    hard_stop = t_start + time_limit - HARD_STOP_SECONDS
    threads = threads or threads_available()
    slots = max(1, threads // workers_each)
    ub = inst.L * inst.W / inst.set_area
    cap = int(math.floor(ub + 1e-9))
    say = log or (lambda *_: None)
    clock = lambda: time.time() - t_start   # noqa: E731
    sep = sb.separation(margin)
    seeds = itertools.count(seed + 1)

    best = {"sol": {"placements": []}, "n": 0, "src": "solver nền"}
    block = {}        # m -> (width, sparrow solution) of the shortest strip for m sets
    shapes = {}       # m -> that block upright and turned 180 degrees, with the profiles of its edges
    running = {}      # SparrowJob -> m

    def start(m, until, warm=None, target=None):
        secs = int(until - time.time()) - OVERSHOOT_SECONDS
        if secs < MIN_JOB_SECONDS:
            return False
        ext = sb.to_ext(inst, m, sep, name=f"b{m}")
        running[sb.SparrowJob(ext, secs, workers_each, next(seeds), warm, target)] = m
        return True

    def chunk_end():
        end = time.time() + PHASE_B_CHUNK + OVERSHOOT_SECONDS
        return deadline if deadline - end < MIN_JOB_SECONDS + OVERSHOOT_SECONDS else end

    def widths():
        return {m: w for m, (w, _) in block.items()}

    def lineups():
        return bk.Lineups([st for m in sorted(shapes) for st in shapes[m]], inst.L, sep)

    def combine(stage):
        lu = lineups()
        n, seq = lu.best()
        if n <= best["n"]:
            return
        cand = lu.assemble(inst, seq)
        res = check(inst, cand)
        say(f"[{clock():5.1f}s] {stage}: ghép {lu.describe(seq)} = {n} bộ, "
            f"checker {'hợp lệ' if res['valid'] else 'LỖI'}")
        if not res["valid"]:                    # safety net: the plain wall-to-wall line-up
            ws = widths()
            n, counts = bk.best_combination(ws, inst.L, sep)
            cand = bk.assemble(inst, {m: s for m, (_, s) in block.items()}, counts, sep)
            res = check(inst, cand)
            say(f"[{clock():5.1f}s] {stage}: ghép không trượt {bk.describe(counts, ws)} = {n} bộ, "
                f"checker {'hợp lệ' if res['valid'] else 'LỖI'}")
        if res["valid"] and res["n"] > best["n"]:
            best["sol"], best["n"], best["src"] = cand, res["n"], "khối"
<<<<<<< HEAD
            if on_place is not None:
                for placement in cand["placements"]:
                    on_place(placement, [])
            if on_solution is not None:
                on_solution(best["sol"], best["n"])
=======
>>>>>>> origin/main

    def reap():
        """Collects finished runs; True if any block got shorter."""
        better = False
        for job in [j for j in running if j.done()]:
            m = running.pop(job)
            sol = job.result()
            if sol is None:
                continue
            w = sol["strip_width"]
            mark = ""
            if m not in block or w < block[m][0]:
                block[m] = (w, sol)
                shapes[m] = bk.shapes_of(inst, m, sol)
                better, mark = True, " *"
            say(f"[{clock():5.1f}s]   khối {m} bộ: dài {w:7.1f} mm = {(w + sep) / m:6.1f} mm/bộ{mark}")
        return better

    def refill():
        """Phase B: fills free slots with runs aimed at best + 1 sets."""
        goal = best["n"] + 1
        if goal > cap or not block:
            return
        ws = widths()
        lu = lineups()
        over, seq = lu.plan(goal)
        if not seq:
            return
        counts = lu.counts(seq)
        share = {m: c * ws[m] for m, c in counts.items()}      # mm of the fabric each size takes
        squeeze = max(0.0, over) / sum(share.values())
        busy = Counter(running.values())
        started = []
        while len(running) < slots:
            m = min(share, key=lambda m: (busy[m], -share[m]))
            target = ws[m] * (1 - squeeze) - TARGET_SLACK
            if not start(m, chunk_end(), block[m][1], target):
                break
            busy[m] += 1
            started.append(f"{m}→{target:.0f}")
        if started:
            say(f"[{clock():5.1f}s] pha 2: {goal} bộ cần {lu.describe(seq)}, dư {over:.1f} mm "
                f"(nén {squeeze:.2%}); chạy khối {', '.join(started)} mm")

    try:
        # phase A: one block size per slot
        runs = bk.phase_a_runs(inst, slots, cap)
        phase_a_end = time.time() + BLOCK_PHASE_SHARE * (deadline - time.time())
        for m in runs:
            start(m, phase_a_end)
        say(f"[{clock():5.1f}s] pha 1: xếp khối m = {runs} bộ song song ({inst.pieces_per_set} mảnh/bộ)")

        # the greedy floor runs on the main thread while sparrow packs the blocks
<<<<<<< HEAD
        def on_blf_solution(sol, n):
            if n > best["n"]:
                best["sol"], best["n"] = sol, n
                if on_solution is not None:
                    on_solution(best["sol"], best["n"])
            elif n == 0 and best["n"] == 0 and on_solution is not None:
                on_solution(sol, 0)

        base_sol, _ = blf.solve(inst, time_limit=baseline_seconds, angles=[k * math.pi / 2 for k in range(4)],
                                on_place=on_place, on_solution=on_blf_solution)
        base_res = check(inst, base_sol)
        if base_res["valid"] and base_res["n"] > best["n"]:
            best["sol"], best["n"] = base_sol, base_res["n"]
            if on_solution is not None:
                on_solution(best["sol"], best["n"])
=======
        base_sol, _ = blf.solve(inst, time_limit=baseline_seconds, angles=[k * math.pi / 2 for k in range(4)])
        base_res = check(inst, base_sol)
        if base_res["valid"]:
            best["sol"], best["n"] = base_sol, base_res["n"]
>>>>>>> origin/main
        say(f"[{clock():5.1f}s] solver nền: {best['n']} bộ (trần diện tích {ub:.2f})")
        if best["n"] >= cap:
            return best["sol"], best["n"]

        while running and time.time() < hard_stop:
            time.sleep(POLL)
<<<<<<< HEAD
            if reap():
                combine("pha 1")
=======
            reap()
>>>>>>> origin/main
        combine("pha 1")

        # phase B: aim at one more set, re-planning after every run
        refill()
        while running and time.time() < hard_stop:
            time.sleep(POLL)
            if reap():
                combine("pha 2")
            if len(running) < slots:
                refill()
    finally:
        for job in list(running):
            job.kill()
    frac = lineups().fractional() if shapes else 0.0
    say(f"[{clock():5.1f}s] kết quả: {best['n']} bộ (từ {best['src']}); số bộ lẻ của các khối: {frac:.3f}")
    return best["sol"], best["n"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--time", type=int, default=110, help="total seconds (contest limit: 120 per input)")
    ap.add_argument("--threads", type=int, default=None, help="CPU threads to use (default: all but 2)")
    ap.add_argument("--svg")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # log lines are Vietnamese; Windows consoles default to cp1252
    t0 = time.time()
    inst = load_instance(a.input)
    sol, n = solve(inst, a.time, a.threads, log=lambda m: print(m, flush=True))
    with open(a.output, "w", encoding="utf-8") as f:
        json.dump(sol, f)
    res = check(inst, sol)
    if a.svg:
        with open(a.svg, "w", encoding="utf-8") as f:
            f.write(render_svg(inst, sol, f"n={res['n']}  utilization={res['utilization']:.2%}"))
    print(json.dumps({"n": res["n"], "utilization": round(res["utilization"], 4), "valid": res["valid"],
                      "seconds": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
