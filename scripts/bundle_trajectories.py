from __future__ import annotations

import argparse
import json
from pathlib import Path


def bundle_trajectories(base_dir: Path, max_bytes: int) -> dict[str, object]:
    trajectories_dir = base_dir / "data" / "trajectories"
    bundle_dir = base_dir / "output" / "trajectory_bundles"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    files = [path for path in sorted(trajectories_dir.glob("*.json")) if not path.name.startswith(".")]
    records = [json.loads(path.read_text(encoding="utf-8")) for path in files]

    for path in bundle_dir.glob("*.json"):
        path.unlink()

    manifest: dict[str, object] = {
        "total_trajectories": len(records),
        "max_chunk_bytes": max_bytes,
        "chunks": [],
    }

    current_chunk: list[dict[str, object]] = []
    current_size = 2
    chunk_index = 1

    def flush_chunk() -> None:
        nonlocal current_chunk, current_size, chunk_index
        if not current_chunk:
            return
        output_path = bundle_dir / f"trajectories_part_{chunk_index:03d}.json"
        payload = json.dumps(current_chunk, ensure_ascii=False, indent=2)
        output_path.write_text(payload, encoding="utf-8")
        manifest["chunks"].append(
            {
                "file": output_path.name,
                "trajectory_count": len(current_chunk),
                "size_bytes": output_path.stat().st_size,
            }
        )
        current_chunk = []
        current_size = 2
        chunk_index += 1

    for record in records:
        serialized = json.dumps(record, ensure_ascii=False, indent=2)
        record_size = len(serialized.encode("utf-8"))
        extra = record_size + (2 if current_chunk else 0)
        if current_chunk and current_size + extra > max_bytes:
            flush_chunk()
        current_chunk.append(record)
        current_size += extra

    flush_chunk()

    manifest_path = bundle_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Bundle trajectory JSON files into 50 MB chunks.")
    parser.add_argument(
        "--max-mb",
        type=int,
        default=50,
        help="Maximum chunk size in megabytes.",
    )
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parents[1]
    manifest = bundle_trajectories(base_dir, args.max_mb * 1024 * 1024)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
