"""Build a deterministic, source-only internal validation candidate."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"
FILES = (
    "README.md", "audit.py", "advanced_audit.py", "input_files.py",
    "migration_plan.py", "report_paths.py", "sql_lexer.py", "sql_risk_engine.py",
    "docs/ENGENHARIA_REVERSA.md", "docs/GUIA_DE_VALIDACAO.md",
    "docs/CANDIDATO.md", "docs/specs/001-limite-total.md",
    "docs/specs/002-saida-utf8.md", "docs/specs/003-caminhos-sarif.md",
    "examples/migration.sql",
)


def build(destination: Path) -> str:
    entries = {}
    for name in FILES:
        source = ROOT / name
        if source.resolve() != source or not source.is_file():
            raise ValueError("candidate source missing or not regular")
        entries[name] = source.read_bytes()
    entries["MANIFEST.json"] = (json.dumps({
        "version": VERSION, "status": "internal-source-candidate",
        "sha256": {name: sha256(data).hexdigest()
                   for name, data in sorted(entries.items())},
    }, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with ZipFile(destination, "x") as package:
        for name, data in sorted(entries.items()):
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, data)
    return sha256(destination.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(build(parser.parse_args().output))
