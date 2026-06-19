from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response

from .runner import RunManager


BASE_DIR = Path(__file__).resolve().parents[2]
manager = RunManager(BASE_DIR)
app = FastAPI(title="Oracle CTF Agent UI")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (BASE_DIR / "web" / "index.html").read_text(encoding="utf-8")


@app.get("/app.js")
def app_js() -> str:
    return Response((BASE_DIR / "web" / "app.js").read_text(encoding="utf-8"), media_type="application/javascript")


@app.get("/styles.css")
def styles_css() -> str:
    return Response((BASE_DIR / "web" / "styles.css").read_text(encoding="utf-8"), media_type="text/css")


@app.get("/api/system")
def api_system() -> dict[str, Any]:
    return manager.system_info()


@app.get("/api/presets")
def api_presets() -> list[dict[str, Any]]:
    return manager.available_presets()


@app.get("/api/runs")
def api_runs(category: str = "manual", limit: int = 200) -> list[dict[str, Any]]:
    return [run.to_dict() for run in manager.list_runs(category=category, limit=limit)]


@app.get("/api/runs/{run_id}")
def api_run(run_id: str) -> dict[str, Any]:
    try:
        return manager.get_run(run_id).to_dict()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@app.post("/api/runs")
def api_start_run(payload: dict[str, Any]) -> dict[str, Any]:
    task_text = str(payload.get("task_text", "")).strip()
    if not task_text:
        raise HTTPException(status_code=400, detail="Task text is required")
    record = manager.start_run(
        name=str(payload.get("name", "Безымянный прогон")).strip() or "Безымянный прогон",
        task_text=task_text,
        task_source=str(payload.get("task_source", "custom")),
        mode=str(payload.get("mode", "guided")),
        model=str(payload.get("model", manager.system_info()["default_model"])),
        max_steps=int(payload.get("max_steps", 20)),
    )
    return record.to_dict()


@app.post("/api/bootstrap")
def api_bootstrap() -> JSONResponse:
    result = manager.bootstrap_lab()
    return JSONResponse(result)


@app.get("/api/trajectories")
def api_trajectories(category: str = "manual", limit: int = 200) -> list[dict[str, Any]]:
    return manager.list_trajectories(category=category, limit=limit)


@app.get("/api/trajectories/summary")
def api_trajectory_summary(category: str = "all") -> dict[str, Any]:
    return manager.trajectory_summary(category=category)


@app.get("/api/trajectories/{run_id}")
def api_trajectory(run_id: str) -> JSONResponse:
    path = manager.storage.trajectories_dir / f"{run_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Trajectory not found")
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


def main() -> None:
    import uvicorn

    uvicorn.run(
        "ctf_oracle_agent.webapp:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
    )
