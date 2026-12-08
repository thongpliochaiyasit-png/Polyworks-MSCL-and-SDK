"""Scenario tests from requirement section 7 - all run against the SIMULATED Inspector."""
import os
import threading
import time
from pathlib import Path

import pytest

from pwt_scan.core import history as H
from pwt_scan.core.config import AppConfig, ProjectConfig, SimulationConfig
from pwt_scan.core.engine import Engine
from pwt_scan.core.history import History
from pwt_scan.core.inspector import SimulatedInspector
from pwt_scan.core.matching import match_file, startup_order_key

STEP = 0.08


def wait_for(cond, timeout=15.0, every=0.02):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(every)
    raise AssertionError("timeout waiting for condition")


@pytest.fixture
def env(tmp_path):
    dirs = {k: tmp_path / k for k in ("watch", "success", "issues", "pdf")}
    for d in dirs.values():
        d.mkdir()
    cfg = AppConfig(
        watch_dir=str(dirs["watch"]), success_dir=str(dirs["success"]),
        issues_dir=str(dirs["issues"]), pdf_dir=str(dirs["pdf"]),
        stable_seconds=0.15, poll_interval_s=0.05,
        projects=[
            ProjectConfig("PumpCover", project_ref="C:/PW/PumpCover.pwk", piece_template="PT_Scan", extensions=[".STL"]),
            ProjectConfig("Bracket", project_name="BRK-200 Bracket", project_ref="C:/PW/BRK200.pwk",
                          piece_template="PT_Bracket", extensions=["stl", ".ply"]),
        ],
        simulation=SimulationConfig(step_seconds=STEP, ng_rate=0.0, seed=1),
    )
    hist = History(tmp_path / "state" / "history.db")
    adapter = SimulatedInspector(cfg.simulation)
    events = []
    eng = Engine(cfg, hist, adapter, on_change=lambda k, j: events.append((k, j.id if j else None)))
    yield {"cfg": cfg, "h": hist, "a": adapter, "e": eng, "d": dirs, "tmp": tmp_path}
    eng.shutdown()
    hist.close()


def drop(folder: Path, name: str, data=b"solid x\nendsolid x\n", mtime=None) -> Path:
    p = folder / name
    p.write_bytes(data)
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


def job_by_name(h, name):
    return next(j for j in h.jobs(limit=10000) if j.original_name == name)


# ---------------------------------------------------------------- matching
def test_matching_short_names_and_copy_numbers(env):
    projects = env["cfg"].projects
    assert match_file("PumpCover.stl", projects).project.model_name == "PumpCover"
    r1 = match_file("PumpCover (1).STL", projects)
    assert r1.ok and r1.dup_index == 1
    assert match_file("pumpcover (2).stl", projects).ok
    r = match_file("Bracket.STL", projects)
    assert r.ok and r.project.project_name == "BRK-200 Bracket"
    assert not match_file("Unknown.stl", projects).ok
    bad = match_file("PumpCover.ply", projects)
    assert not bad.ok and "นามสกุล .ply" in bad.reason
    # "_1" suffix is NOT stripped - only "(n)"
    assert not match_file("PumpCover_1.stl", projects).ok


def test_full_name_wins_before_stripping(env):
    projects = env["cfg"].projects + [ProjectConfig("Bracket (2)", piece_template="X", extensions=[".stl"])]
    assert match_file("Bracket (2).stl", projects).project.model_name == "Bracket (2)"


def test_ambiguous_model_goes_to_issue(env):
    projects = env["cfg"].projects + [ProjectConfig("pumpcover", piece_template="Y", extensions=[".stl"])]
    r = match_file("PumpCover.stl", projects)
    assert not r.ok and "กำกวม" in r.reason


def test_startup_order(env):
    w = env["d"]["watch"]
    t = time.time() - 100
    a = drop(w, "PumpCover (2).stl", mtime=t)
    b = drop(w, "PumpCover (1).stl", mtime=t)
    c = drop(w, "Bracket.stl", mtime=t - 10)
    d = drop(w, "PumpCover.stl", mtime=t)
    order = sorted([str(a), str(b), str(c), str(d)], key=startup_order_key)
    assert [Path(p).name for p in order] == ["Bracket.stl", "PumpCover.stl", "PumpCover (1).stl", "PumpCover (2).stl"]


def test_validate_config(env, tmp_path):
    assert env["cfg"].validate() == []
    bad = AppConfig(watch_dir=str(tmp_path / "nope"))
    probs = bad.validate()
    assert any("ไม่พบ" in p for p in probs) and any("Project" in p for p in probs)


def test_config_roundtrip(env, tmp_path):
    p = tmp_path / "cfg.json"
    env["cfg"].save(p)
    back = AppConfig.load(p)
    assert back.projects[0].extensions == [".stl"]
    assert back.projects[1].project_name == "BRK-200 Bracket"


# ---------------------------------------------------------------- queue / processing
def test_two_projects_arrive_while_first_is_measuring(env):
    e, h, a, d = env["e"], env["h"], env["a"], env["d"]
    assert e.start_monitoring() == []
    drop(d["watch"], "PumpCover.stl")
    wait_for(lambda: e.current is not None)
    drop(d["watch"], "Bracket.stl")
    time.sleep(0.1)
    drop(d["watch"], "PumpCover (1).stl")
    wait_for(lambda: len(h.jobs((H.DONE,))) == 3, timeout=30)
    done = sorted(h.jobs((H.DONE,)), key=lambda j: j.started_at)
    assert [j.original_name for j in done] == ["PumpCover.stl", "Bracket.stl", "PumpCover (1).stl"]
    # strictly one job at a time: each job's calls are contiguous
    seq = [c[1] for c in a.calls]
    blocks = [k for i, k in enumerate(seq) if i == 0 or seq[i - 1] != k]
    assert len(blocks) == 3
    assert sorted(p.name for p in d["success"].iterdir()) == ["Bracket.stl", "PumpCover (1).stl", "PumpCover.stl"]
    assert len(list(d["pdf"].glob("*.pdf"))) == 3
    for j in done:
        assert j.pdf_path and Path(j.pdf_path).exists() and j.piece_name in Path(j.pdf_path).name
        assert j.simulated is True


def test_extension_mismatch_goes_to_issues_before_opening_project(env):
    e, h, a, d = env["e"], env["h"], env["a"], env["d"]
    e.start_monitoring()
    drop(d["watch"], "PumpCover.ply")
    wait_for(lambda: (d["issues"] / "PumpCover.ply").exists())
    j = job_by_name(h, "PumpCover.ply")
    assert j.state == H.ISSUE and j.checkpoint == H.CP_NONE and "นามสกุล" in j.error
    assert (d["issues"] / "PumpCover.ply.reason.txt").exists()
    assert a.calls == []


def test_file_still_being_written_waits_and_keeps_order(env):
    e, h, d = env["e"], env["h"], env["d"]
    e.cfg.stable_seconds = 0.6
    e.ready.stable_seconds = 0.6
    p = d["watch"] / "PumpCover.stl"
    stop = threading.Event()

    def writer():
        with open(p, "ab") as f:
            while not stop.is_set():
                f.write(b"facet\n")
                f.flush()
                time.sleep(0.05)
    t = threading.Thread(target=writer)
    t.start()
    time.sleep(0.1)
    e.start_monitoring()
    time.sleep(0.1)
    drop(d["watch"], "Bracket.stl")         # arrives later, must wait behind the head
    wait_for(lambda: job_by_name(h, "PumpCover.stl").state == H.WAITING_FILE)
    time.sleep(1.0)
    assert e.current is None                 # nothing started while head is being written
    assert job_by_name(h, "Bracket.stl").state == H.QUEUED
    stop.set()
    t.join()
    wait_for(lambda: len(h.jobs((H.DONE,))) == 2, timeout=30)
    done = sorted(h.jobs((H.DONE,)), key=lambda j: j.started_at)
    assert [j.original_name for j in done] == ["PumpCover.stl", "Bracket.stl"]


def test_stop_monitoring_lets_current_finish_and_starts_nothing(env):
    e, h, d = env["e"], env["h"], env["d"]
    e.start_monitoring()
    drop(d["watch"], "PumpCover.stl")
    drop(d["watch"], "Bracket.stl")
    wait_for(lambda: e.current is not None)
    first = e.current.original_name
    e.stop_monitoring()
    drop(d["watch"], "PumpCover (1).stl")   # must not even be picked up
    wait_for(lambda: e.current is None)
    time.sleep(0.5)
    assert job_by_name(h, first).state == H.DONE
    assert len(h.jobs((H.DONE,))) == 1
    assert len(e.queue()) == 1                # the other file stays queued
    assert not any(j.original_name == "PumpCover (1).stl" for j in h.jobs(limit=100))


def test_stop_current_job(env):
    e, h, d = env["e"], env["h"], env["d"]
    e.adapter.cfg.step_seconds = 0.4
    e.start_monitoring()
    drop(d["watch"], "PumpCover.stl")
    drop(d["watch"], "Bracket.stl")
    wait_for(lambda: e.current is not None and e.current.checkpoint >= H.CP_PROJECT_OPEN)
    e.stop_current()
    assert not e.monitoring
    j = e.current
    assert j.state == H.CANCELLING          # shown as "waiting for cancel" until confirmed
    wait_for(lambda: e.current is None)
    j = h.get(j.id)
    assert j.state == H.STOPPED and j.checkpoint < H.CP_SAVED
    assert "หลังขั้น" in j.error
    assert len(e.queue()) == 1               # remaining queue kept
    assert (d["watch"] / j.original_name).exists()   # scan file kept for retry
    # requeue: gets a fresh piece name if a piece had been created
    old_piece = j.piece_name
    e.requeue(j.id)
    j2 = h.get(j.id)
    assert j2.state == H.QUEUED
    if j.checkpoint >= H.CP_PIECE_CREATED:
        assert j2.piece_name != old_piece


def test_pdf_failure_after_save_then_retry_pdf_only(env):
    e, h, a, d = env["e"], env["h"], env["a"], env["d"]
    e.start_monitoring()
    drop(d["watch"], "PumpCover__simfailpdf.stl".replace("PumpCover__simfailpdf", "PumpCover"))
    # use the token through a project whose model includes it
    wait_for(lambda: len(h.jobs((H.DONE,))) == 1)
    e.cfg.projects.append(ProjectConfig("Housing__simfailpdf", piece_template="PT", extensions=[".stl"]))
    drop(d["watch"], "Housing__simfailpdf.stl")
    wait_for(lambda: any(j.state == H.ISSUE for j in h.jobs(limit=50)))
    j = job_by_name(h, "Housing__simfailpdf.stl")
    assert j.checkpoint == H.CP_SAVED and "PDF" in j.failed_step
    assert (d["issues"] / "Housing__simfailpdf.stl").exists()
    assert h.measurements(j.id)            # results kept
    creates_before = sum(1 for c in a.calls if c[0] == "create_piece")
    a.cfg.fail_pdf_tokens = []             # "fix" the PDF problem
    print(e.retry_pdf(j.id))
    wait_for(lambda: h.get(j.id).state == H.DONE)
    j = h.get(j.id)
    assert sum(1 for c in a.calls if c[0] == "create_piece") == creates_before   # no duplicate New Piece
    assert Path(j.pdf_path).exists()
    assert (d["success"] / "Housing__simfailpdf.stl").exists()
    assert not (d["issues"] / "Housing__simfailpdf.stl").exists()


def test_ng_result_is_success_and_in_spc(env):
    e, h, d = env["e"], env["h"], env["d"]
    e.cfg.projects.append(ProjectConfig("Gear__simng", piece_template="PT", extensions=[".stl"]))
    e.start_monitoring()
    drop(d["watch"], "Gear__simng.stl")
    wait_for(lambda: len(h.jobs((H.DONE,))) == 1)
    j = h.jobs((H.DONE,))[0]
    assert j.result == "NG"
    assert (d["success"] / "Gear__simng.stl").exists()
    s = h.spc_series("Gear__simng", "Diameter_A", 10)
    assert len(s) == 1 and s[0]["status"] == "NG"


def test_serial_binding_and_generated_reference(env):
    e, h, d = env["e"], env["h"], env["d"]
    e.set_serial(None, "SN-0001", "scanned")      # scanned before the file arrives
    e.start_monitoring()
    drop(d["watch"], "PumpCover.stl")
    wait_for(lambda: len(h.jobs((H.DONE,))) == 1)
    j = h.jobs((H.DONE,))[0]
    assert j.serial == "SN-0001" and "SN-0001" in Path(j.pdf_path).name
    ref = e.generate_reference()
    assert ref.startswith("PWT-") and ref.endswith("-0001")


def test_piece_names_are_unique(env):
    e, h, d = env["e"], env["h"], env["d"]
    t = time.time() - 50
    drop(d["watch"], "PumpCover.stl", mtime=t)
    drop(d["watch"], "PumpCover (1).stl", mtime=t)
    e.start_monitoring()
    wait_for(lambda: len(h.jobs((H.DONE,))) == 2)
    names = [j.piece_name for j in h.jobs((H.DONE,))]
    assert len(set(names)) == 2 and all(n.startswith("PumpCover_") for n in names)


def test_restart_recovery(env, tmp_path):
    cfg, h, d = env["cfg"], env["h"], env["d"]
    # job A crashed after Piece was saved -> only PDF
    pa = drop(d["watch"], "PumpCover.stl")
    a = h.add_job(H.Job(0, str(pa.resolve()), pa.name, model="PumpCover", project_name="PumpCover",
                        piece_template="PT_Scan", piece_name="PumpCover_20261208_100000",
                        queued_at=H.now_iso(), state=H.RUNNING, checkpoint=H.CP_SAVED))
    # job B crashed after New Piece, Inspector cannot tell -> operator review
    pb = drop(d["watch"], "Bracket.stl")
    b = h.add_job(H.Job(0, str(pb.resolve()), pb.name, model="Bracket", project_name="BRK-200 Bracket",
                        piece_template="PT_Bracket", piece_name="Bracket_20261208_100001",
                        queued_at=H.now_iso(), state=H.RUNNING, checkpoint=H.CP_MEASURED))
    # job C still queued
    pc = drop(d["watch"], "PumpCover (1).stl")
    c = h.add_job(H.Job(0, str(pc.resolve()), pc.name, model="PumpCover", project_name="PumpCover",
                        piece_template="PT_Scan", piece_name="PumpCover_20261208_100002",
                        queued_at=H.now_iso(), state=H.QUEUED))

    class UnknownAdapter(SimulatedInspector):
        def piece_saved_in_inspector(self, job):
            return None
    adapter = UnknownAdapter(cfg.simulation)
    e2 = Engine(cfg, h, adapter)
    try:
        assert e2.start_monitoring() == []
        wait_for(lambda: h.get(a.id).state == H.DONE and h.get(c.id).state == H.DONE, timeout=30)
        assert not any(call == ("create_piece", "PumpCover_20261208_100000") for call in adapter.calls)
        assert h.get(b.id).state == H.RECOVERY
        assert (d["watch"] / "Bracket.stl").exists()
        # no new job was created for files that already had a job record
        assert len(h.jobs(limit=100)) == 3
    finally:
        e2.shutdown()


def test_spc_window_shifts_only_after_save(env):
    e, h, a, d = env["e"], env["h"], env["a"], env["d"]
    e.start_monitoring()
    for i in range(10):
        drop(d["watch"], f"PumpCover ({i + 1}).stl")
        wait_for(lambda n=i + 1: len(h.jobs((H.DONE,))) == n)
    first10 = [r["piece_name"] for r in h.spc_series("PumpCover", "Diameter_A", 10)]
    assert len(first10) == 10
    a.cfg.step_seconds = 0.3
    drop(d["watch"], "PumpCover (11).stl")
    wait_for(lambda: e.current is not None and e.current.checkpoint == H.CP_MEASURED)
    # piece 11 is being measured: chart still 1-10
    assert [r["piece_name"] for r in h.spc_series("PumpCover", "Diameter_A", 10)] == first10
    wait_for(lambda: len(h.jobs((H.DONE,))) == 11)
    after = [r["piece_name"] for r in h.spc_series("PumpCover", "Diameter_A", 10)]
    assert after == first10[1:] + [job_by_name(h, "PumpCover (11).stl").piece_name]
    # piece 12 stopped before save -> chart unchanged
    e.start_monitoring()
    drop(d["watch"], "PumpCover (12).stl")
    wait_for(lambda: e.current is not None and e.current.checkpoint >= H.CP_PROJECT_OPEN)
    e.stop_current()
    wait_for(lambda: e.current is None)
    assert [r["piece_name"] for r in h.spc_series("PumpCover", "Diameter_A", 10)] == after
