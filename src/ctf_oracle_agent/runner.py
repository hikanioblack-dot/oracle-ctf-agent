from __future__ import annotations

import json
import platform
import secrets
import subprocess
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .agent import OracleCtfAgent
from .config import Settings, load_settings
from .ollama_client import OllamaClient
from .oracle_tool import OracleTool
from .presets import load_presets
from .storage import RunRecord, RunStorage
from .telemetry import TrajectoryRecorder, utc_now_iso


class RunManager:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.storage = RunStorage(base_dir)
        self._lock = threading.Lock()
        self._threads: dict[str, threading.Thread] = {}

    def available_presets(self) -> list[dict[str, Any]]:
        return [asdict(preset) for preset in load_presets(self.base_dir)]

    def system_info(self) -> dict[str, Any]:
        settings = load_settings()
        model_names = []
        try:
            response = subprocess.run(
                ["ollama", "list"],
                capture_output=True,
                text=True,
                check=False,
            )
            model_names = [line.split()[0] for line in response.stdout.splitlines()[1:] if line.strip()]
        except Exception:
            model_names = [settings.ollama_model]

        return {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "oracle_dsn": settings.oracle_dsn,
            "oracle_user": settings.oracle_user,
            "ollama_url": settings.ollama_base_url,
            "default_model": settings.ollama_model,
            "available_models": model_names,
            "project_root": str(self.base_dir),
            "student": "Перистый Дмитрий Андреевич",
            "group": "БАС2301",
        }

    def bootstrap_lab(self) -> dict[str, Any]:
        sql_path = self.base_dir / "sql" / "bootstrap_ctf_lab.sql"
        copy_result = subprocess.run(
            ["docker", "cp", str(sql_path), "oracle-free:/tmp/bootstrap_ctf_lab.sql"],
            capture_output=True,
            text=True,
            check=False,
        )
        exec_result = subprocess.run(
            [
                "docker",
                "exec",
                "oracle-free",
                "bash",
                "-lc",
                "sqlplus -s sys/oracle123@FREEPDB1 as sysdba @/tmp/bootstrap_ctf_lab.sql",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        return {
            "copy_ok": copy_result.returncode == 0,
            "copy_stdout": copy_result.stdout,
            "copy_stderr": copy_result.stderr,
            "exec_ok": exec_result.returncode == 0,
            "exec_stdout": exec_result.stdout,
            "exec_stderr": exec_result.stderr,
        }

    def start_run(
        self,
        *,
        name: str,
        task_text: str,
        task_source: str,
        mode: str,
        model: str,
        max_steps: int,
        print_enabled: bool = False,
    ) -> RunRecord:
        run_id = secrets.token_hex(8)
        now = utc_now_iso()
        record = RunRecord(
            run_id=run_id,
            name=name,
            mode=mode,
            model=model,
            max_steps=max_steps,
            task_source=task_source,
            task_text=task_text,
            created_at=now,
            updated_at=now,
            status="queued",
            system_info=self.system_info(),
        )
        self.storage.save_run(record)
        thread = threading.Thread(
            target=self._run_job,
            kwargs={"run_id": run_id, "print_enabled": print_enabled},
            daemon=True,
        )
        self._threads[run_id] = thread
        thread.start()
        return record

    def get_run(self, run_id: str) -> RunRecord:
        return self.storage.load_run(run_id)

    def list_runs(self, *, category: str = "all", limit: int | None = None) -> list[RunRecord]:
        return self.storage.list_runs(category=category, limit=limit)

    def list_trajectories(self, *, category: str = "all", limit: int | None = None) -> list[dict[str, Any]]:
        return self.storage.list_trajectories(category=category, limit=limit)

    def trajectory_summary(self, *, category: str = "all") -> dict[str, Any]:
        trajectories = self.storage.list_trajectories(category=category)
        completed = sum(1 for item in trajectories if item["status"] == "completed")
        failed = len(trajectories) - completed
        return {
            "total": len(trajectories),
            "completed": completed,
            "failed": failed,
        }

    def _run_job(self, *, run_id: str, print_enabled: bool = False) -> None:
        record = self.storage.load_run(run_id)
        settings = load_settings()
        settings = Settings(
            ollama_base_url=settings.ollama_base_url,
            ollama_model=record.model,
            oracle_dsn=settings.oracle_dsn,
            oracle_user=settings.oracle_user,
            oracle_password=settings.oracle_password,
            max_steps=record.max_steps,
            require_confirmation=False,
        )
        recorder = TrajectoryRecorder(run_id=record.run_id, task_name=record.name, mode=record.mode)
        record.status = "running"
        record.updated_at = utc_now_iso()
        self.storage.save_run(record)

        def log_event(event: dict[str, Any]) -> None:
            with self._lock:
                current = self.storage.load_run(run_id)
                current.events.append({"timestamp": utc_now_iso(), **event})
                current.updated_at = utc_now_iso()
                self.storage.save_run(current)

        def on_llm_start(messages: list[dict[str, Any]], model_name: str) -> str:
            span_id = recorder.start_span(
                name="ollama.chat",
                span_kind="LLM",
                parent_span_id=recorder.record.spans[0].span_id if recorder.record.spans else None,
                attributes={
                    "llm.model_name": model_name,
                    "input.value": json.dumps(messages, ensure_ascii=False),
                    "input.mime_type": "application/json",
                },
            )
            log_event({"kind": "info", "message": f"Отправка запроса в модель {model_name}."})
            return span_id

        def on_llm_end(span_id: str, content: str) -> None:
            recorder.end_span(
                span_id,
                status="OK",
                attributes={
                    "output.value": content,
                    "output.mime_type": "application/json",
                },
            )

        llm = OllamaClient(
            settings.ollama_base_url,
            settings.ollama_model,
            trace_callbacks={
                "on_llm_start": on_llm_start,
                "on_llm_end": on_llm_end,
            },
        )
        oracle = OracleTool(settings.oracle_user, settings.oracle_password, settings.oracle_dsn)
        agent = OracleCtfAgent(
            llm=llm,
            oracle=oracle,
            max_steps=settings.max_steps,
            require_confirmation=False,
            logger=log_event,
            recorder=recorder,
            print_enabled=print_enabled,
        )

        try:
            if record.mode == "guided":
                result = agent.solve_guided(record.task_text)
            else:
                result = agent.solve_with_llm(record.task_text)
            record = self.storage.load_run(run_id)
            record.result = result
            record.status = "completed"
            record.updated_at = utc_now_iso()
            trajectory_path = self.storage.trajectories_dir / f"{run_id}.json"
            recorder.finish(result)
            recorder.save(trajectory_path)
            record.trajectory_file = str(trajectory_path)
            self.storage.save_run(record)
        except Exception as exc:
            record = self.storage.load_run(run_id)
            record.error = str(exc)
            record.status = "failed"
            record.updated_at = utc_now_iso()
            trajectory_path = self.storage.trajectories_dir / f"{run_id}.json"
            recorder.finish(None)
            recorder.save(trajectory_path)
            record.trajectory_file = str(trajectory_path)
            record.events.append({"timestamp": utc_now_iso(), "kind": "error", "message": str(exc)})
            self.storage.save_run(record)
        finally:
            oracle.close()
