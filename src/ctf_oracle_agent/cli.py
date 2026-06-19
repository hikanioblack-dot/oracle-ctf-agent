from __future__ import annotations

import argparse
from pathlib import Path

from .agent import OracleCtfAgent
from .config import load_settings
from .ollama_client import OllamaClient
from .oracle_tool import OracleTool
from .presets import load_presets


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a local Oracle CTF agent.")
    parser.add_argument("task", nargs="?", help="Task text. Omit when using --task-file.")
    parser.add_argument("--task-file", type=Path, help="Path to a text file with the CTF task.")
    parser.add_argument(
        "--preset",
        choices=["variant_1", "variant_2", "variant_3"],
        help="Use one of the built-in teaching variants.",
    )
    parser.add_argument(
        "--mode",
        choices=["guided", "llm"],
        default="guided",
        help="Use the reliable guided solver or the experimental LLM-only loop.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = load_settings()

    if args.preset:
        base_dir = Path(__file__).resolve().parents[2]
        preset_map = {preset.preset_id: preset for preset in load_presets(base_dir)}
        task = preset_map[args.preset].task_text
    elif args.task_file:
        task = args.task_file.read_text(encoding="utf-8")
    elif args.task:
        task = args.task
    else:
        raise SystemExit("Provide --preset, task text, or --task-file.")

    llm = OllamaClient(settings.ollama_base_url, settings.ollama_model)
    oracle = OracleTool(settings.oracle_user, settings.oracle_password, settings.oracle_dsn)
    agent = OracleCtfAgent(
        llm=llm,
        oracle=oracle,
        max_steps=settings.max_steps,
        require_confirmation=settings.require_confirmation,
    )

    try:
        if args.mode == "guided":
            answer = agent.solve_guided(task)
        else:
            answer = agent.solve_with_llm(task)
        print(f"\nFinal answer:\n{answer}")
    finally:
        oracle.close()


if __name__ == "__main__":
    main()
