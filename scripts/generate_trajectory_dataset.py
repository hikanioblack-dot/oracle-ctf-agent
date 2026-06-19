from __future__ import annotations

import argparse
import time
from pathlib import Path

from ctf_oracle_agent.presets import load_presets
from ctf_oracle_agent.runner import RunManager


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a large local dataset of Oracle CTF trajectories.")
    parser.add_argument("--count", type=int, default=1000, help="How many trajectories to collect.")
    parser.add_argument("--mode", choices=["guided", "llm"], default="guided")
    parser.add_argument("--model", default="llama3")
    parser.add_argument("--log-every", type=int, default=10, help="Print progress every N completed runs.")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parents[1]
    manager = RunManager(base_dir)
    manager.bootstrap_lab()
    presets = load_presets(base_dir)

    created = 0
    while created < args.count:
        preset = presets[created % len(presets)]
        run = manager.start_run(
            name=f"dataset-{created + 1:04d}-{preset.preset_id}",
            task_text=preset.task_text,
            task_source=preset.preset_id,
            mode=args.mode,
            model=args.model,
            max_steps=20 if args.mode == "guided" else 8,
        )
        while True:
            current = manager.get_run(run.run_id)
            if current.status in {"completed", "failed"}:
                break
            time.sleep(0.5)
        created += 1
        if created % args.log_every == 0 or created == args.count:
            print(f"[{created}/{args.count}] last={run.run_id} status={current.status}")


if __name__ == "__main__":
    main()
