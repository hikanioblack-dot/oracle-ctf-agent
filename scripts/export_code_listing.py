from __future__ import annotations

import argparse
from pathlib import Path


DEFAULT_INCLUDE = [
    "src/ctf_oracle_agent/__init__.py",
    "src/ctf_oracle_agent/config.py",
    "src/ctf_oracle_agent/ollama_client.py",
    "src/ctf_oracle_agent/oracle_tool.py",
    "src/ctf_oracle_agent/prompts.py",
    "src/ctf_oracle_agent/task_parser.py",
    "src/ctf_oracle_agent/presets.py",
    "src/ctf_oracle_agent/telemetry.py",
    "src/ctf_oracle_agent/storage.py",
    "src/ctf_oracle_agent/agent.py",
    "src/ctf_oracle_agent/runner.py",
    "src/ctf_oracle_agent/cli.py",
    "src/ctf_oracle_agent/webapp.py",
    "scripts/generate_trajectory_dataset.py",
    "scripts/export_code_listing.py",
]


EXTENSION_TO_LANG = {
    ".py": "python",
    ".js": "javascript",
    ".html": "html",
    ".css": "css",
    ".sql": "sql",
    ".toml": "toml",
    ".md": "markdown",
    ".txt": "text",
    ".env": "bash",
    ".example": "text",
}


def detect_language(path: Path) -> str:
    if path.name == ".env.example":
        return "bash"
    return EXTENSION_TO_LANG.get(path.suffix.lower(), "text")


def build_listing(base_dir: Path, files: list[str]) -> str:
    parts: list[str] = []
    parts.append("# Листинг Python-кода проекта\n")
    parts.append("Сформировано автоматически скриптом `scripts/export_code_listing.py`.\n")

    for relative_path in files:
        path = base_dir / relative_path
        if not path.exists():
            continue
        lang = detect_language(path)
        content = path.read_text(encoding="utf-8")
        parts.append(f"\n## {relative_path}\n")
        parts.append(f"```{lang}\n{content}\n```\n")

    return "".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export project code listing to a separate file.")
    parser.add_argument(
        "--output",
        default="output/code_listing.md",
        help="Where to write the generated code listing.",
    )
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parents[1]
    output_path = base_dir / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)

    listing = build_listing(base_dir, DEFAULT_INCLUDE)
    output_path.write_text(listing, encoding="utf-8")
    print(output_path)


if __name__ == "__main__":
    main()
