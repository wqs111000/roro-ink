"""Record the state of one locally invoked test command for Roro Ink."""

from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time
from uuid import uuid4


TASK_FILE = Path(__file__).resolve().parent / "private" / "task.json"
HEARTBEAT_SECONDS = 10
STALE_SECONDS = 45
USAGE = "用法：python task_feed.py -- python -m unittest -q"


def _claim_writer(lock):
    lock.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _write_snapshot(path, task_id, status, *, exit_code=None, reason=None):
    snapshot = {
        "id": task_id,
        "status": status,
        "updated_at": time.time(),
        "exit_code": exit_code,
        "reason": reason,
    }
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".task-", suffix=".tmp", delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(snapshot, temporary)
            temporary.flush()
            os.fsync(temporary.fileno())
        for attempt in range(5):
            try:
                temporary_path.replace(path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                # Windows readers can briefly hold the destination open.
                time.sleep(0.05)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _record_command(command, path):
    task_id = uuid4().hex[:8]
    _write_snapshot(path, task_id, "running")
    try:
        process = subprocess.Popen(command, shell=False)
    except (OSError, ValueError):
        _write_snapshot(path, task_id, "failed", reason="launch")
        print("无法启动本地测试。请在电脑检查测试命令。", file=sys.stderr)
        return 127
    try:
        while True:
            try:
                exit_code = process.wait(timeout=HEARTBEAT_SECONDS)
                break
            except subprocess.TimeoutExpired:
                _write_snapshot(path, task_id, "running")
    except KeyboardInterrupt:
        _stop_process(process)
        _write_snapshot(path, task_id, "failed", reason="interrupted")
        return 130
    except OSError:
        _stop_process(process)
        raise

    status = "success" if exit_code == 0 else "failed"
    _write_snapshot(path, task_id, status, exit_code=exit_code)
    return 128 - exit_code if exit_code < 0 else exit_code


def _run_task(command, path):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.with_name("task.lock").open("a+b") as lock:
            try:
                _claim_writer(lock)
            except OSError:
                print("无法取得本地测试写入锁，请确认上一项测试已结束。", file=sys.stderr)
                return 2
            return _record_command(command, path)
    except OSError:
        print("无法写入本地测试状态，请检查项目的 private 目录。", file=sys.stderr)
        return 2


def read_task():
    """Return only public display fields from the local task snapshot."""
    unknown = {
        "status": "unknown",
        "updated": "",
        "summary": "暂时没有可读取的本地测试状态。请在电脑运行一次本地测试。",
        "id": "",
    }
    try:
        snapshot = json.loads(TASK_FILE.read_text(encoding="utf-8"))
        status = snapshot["status"]
        task_id = snapshot["id"]
        updated_at = snapshot["updated_at"]
        if status not in ("running", "success", "failed") or not re.fullmatch(r"[0-9a-f]{8}", task_id):
            return unknown
        if type(updated_at) not in (int, float):
            return unknown
        updated = datetime.fromtimestamp(updated_at).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return unknown

    exit_code = snapshot.get("exit_code")
    reason = snapshot.get("reason")
    if status == "running":
        age = time.time() - updated_at
        if not 0 <= age <= STALE_SECONDS:
            status = "stale"
            summary = "本地测试心跳已过期。请在电脑确认进程状态。"
        else:
            summary = "本地测试正在运行。刷新此页可查看最新结果。"
    elif status == "success" and type(exit_code) is int and exit_code == 0:
        summary = "本地测试已通过（退出码 0）。"
    elif status == "failed" and type(exit_code) is int and exit_code != 0:
        summary = f"本地测试失败（退出码 {exit_code}）。请在电脑查看测试输出。"
    elif status == "failed" and reason == "launch":
        summary = "无法启动本地测试。请在电脑检查测试命令。"
    elif status == "failed" and reason == "interrupted":
        summary = "本地测试已中断。请在电脑重新运行。"
    else:
        return unknown
    return {"status": status, "updated": updated, "summary": summary, "id": task_id}


def main():
    args = sys.argv[1:]
    if args in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    if len(args) < 2 or args[0] != "--":
        print(USAGE, file=sys.stderr)
        return 2
    return _run_task(args[1:], TASK_FILE)


if __name__ == "__main__":
    sys.exit(main())
