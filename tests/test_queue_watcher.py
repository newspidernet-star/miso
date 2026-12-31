#!/usr/bin/env python3
"""Cross-platform unit tests for Miso's built-in intake directory watcher & instant queue wakeup."""
from __future__ import annotations

import importlib.util
import json
import os
import tempfile
import time
from pathlib import Path


def main() -> None:
    repo = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        drafts = root / "intake/drafts"
        jobs = root / "intake/jobs"
        review = root / "intake/review"
        worker_dir = root / "services/media-intake-worker"
        for d in (drafts, jobs, review, worker_dir):
            d.mkdir(parents=True, exist_ok=True)

        fake_worker = worker_dir / "worker.py"
        fake_worker.write_text(
            """import json, os, sys
from pathlib import Path
jobs = Path(os.environ["COW_REVIEW_JOBS_DIR"])
cmd = sys.argv[1]
sid = sys.argv[-1]
jp = jobs / f"{sid}.json"
if cmd == "sync-draft":
    if not jp.exists():
        jp.write_text(json.dumps({"source_id": sid, "draft_id": sid, "state": "queued"}), encoding="utf-8")
elif cmd == "process":
    data = json.loads(jp.read_text(encoding="utf-8"))
    data["state"] = "ready_for_confirmation"
    data["content_type"] = "video"
    data["processed_by"] = "builtin-watcher"
    jp.write_text(json.dumps(data), encoding="utf-8")
print(json.dumps({"ok": True, "source_id": sid}))
""",
            encoding="utf-8",
        )

        os.environ["MISO_DATA_ROOT"] = str(root)
        os.environ["COW_REVIEW_COW_ROOT"] = str(root)
        os.environ["COW_REVIEW_DRAFTS_DIR"] = str(drafts)
        os.environ["COW_REVIEW_JOBS_DIR"] = str(jobs)
        os.environ["COW_REVIEW_STATE_DIR"] = str(review)
        os.environ["COW_REVIEW_WORKER_SCRIPT"] = str(fake_worker)
        os.environ["MISO_QUEUE_WATCH_INTERVAL_MS"] = "200"

        spec = importlib.util.spec_from_file_location("miso_server_test", repo / "server.py")
        assert spec and spec.loader
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)

        srv._start_intake_queue_watcher()

        # 1. Pure directory drop (external CLI / bridge writes queued job without HTTP)
        t0 = time.monotonic()
        j1 = jobs / "wx-20261215-drop01.json"
        j1.write_text(json.dumps({"source_id": "wx-20261215-drop01", "state": "queued"}), encoding="utf-8")
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if json.loads(j1.read_text(encoding="utf-8")).get("state") == "ready_for_confirmation":
                break
            time.sleep(0.05)
        dt_drop = time.monotonic() - t0
        assert json.loads(j1.read_text(encoding="utf-8")).get("state") == "ready_for_confirmation", "directory drop not processed"
        assert dt_drop < 1.5, f"directory drop too slow: {dt_drop:.3f}s"

        # 2. Link-only Douyin draft via _postprocess_web_draft (atts == [], worker.queued == True)
        sid2 = "wx-20261215-douyin02"
        (drafts / f"{sid2}.json").write_text(
            json.dumps({"id": sid2, "kind": "link", "attachments": [], "worker": {"ok": True, "queued": True, "state": "queued"}}),
            encoding="utf-8",
        )
        j2 = jobs / f"{sid2}.json"
        j2.write_text(json.dumps({"source_id": sid2, "state": "queued"}), encoding="utf-8")
        t1 = time.monotonic()
        srv._postprocess_web_draft(sid2, has_custom_title=False)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if json.loads(j2.read_text(encoding="utf-8")).get("state") == "ready_for_confirmation":
                break
            time.sleep(0.02)
        dt_wake = time.monotonic() - t1
        assert json.loads(j2.read_text(encoding="utf-8")).get("state") == "ready_for_confirmation", "instant wake failed"
        assert dt_wake < 1.0, f"instant wake too slow: {dt_wake:.3f}s"

        # 3. Cross-process lock exclusion prevents concurrent double-processing
        lock_file = jobs.parent / ".queue-runner.lock"
        sid3 = "wx-20261215-lock03"
        j3 = jobs / f"{sid3}.json"
        # Wait briefly if watcher thread is still finishing its post-j2 sweep
        acquired_ok = False
        for _ in range(40):
            with srv._try_queue_runner_lock(lock_file) as held:
                if not held:
                    time.sleep(0.025)
                    continue
                acquired_ok = True
                j3.write_text(json.dumps({"source_id": sid3, "state": "queued"}), encoding="utf-8")
                assert srv._drain_intake_queue_once() == 0
                assert json.loads(j3.read_text(encoding="utf-8")).get("state") == "queued"
                break
        assert acquired_ok, "failed to acquire lock after watcher settled"
        srv._wake_intake_queue(sid3)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if json.loads(j3.read_text(encoding="utf-8")).get("state") == "ready_for_confirmation":
                break
            time.sleep(0.03)
        assert json.loads(j3.read_text(encoding="utf-8")).get("state") == "ready_for_confirmation"
        print(f"PASS: dir_drop={dt_drop*1000:.0f}ms, instant_wake={dt_wake*1000:.0f}ms, lock_exclusion=OK")


if __name__ == "__main__":
    main()
