from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TaskPreset:
    preset_id: str
    title: str
    description: str
    task_text: str


def load_presets(base_dir: Path) -> list[TaskPreset]:
    examples_dir = base_dir / "examples"
    presets = [
        ("variant_1", "Вариант 1", "150 МБ tablespace, reuse policy и 4 сессии", examples_dir / "task_variant_1.txt"),
        ("variant_2", "Вариант 2", "520 МБ tablespace, logical reads и password lifetime", examples_dir / "task_variant_2.txt"),
        ("variant_3", "Вариант 3", "560 МБ tablespace, CPU/session и lock time", examples_dir / "task_variant_3.txt"),
    ]
    return [
        TaskPreset(
            preset_id=preset_id,
            title=title,
            description=description,
            task_text=path.read_text(encoding="utf-8"),
        )
        for preset_id, title, description, path in presets
    ]
