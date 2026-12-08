"""Apply only the reviewed opt-in prototype patch, never deploy or import SQL."""
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, required=True)
    args = parser.parse_args()
    lock = json.loads((ROOT / "sources.lock.json").read_text(encoding="utf-8"))
    expected = next(s["commit"] for s in lock["sources"] if s["name"] == "core")
    actual = subprocess.check_output(["git", "-C", str(args.core), "rev-parse", "HEAD"], text=True).strip()
    if actual != expected:
        parser.exit(1, f"Wrong core revision: expected {expected}, found {actual}\n")
    patch = ROOT / "patches/blademaster-core.patch"
    # git apply --check rejects unexpected edits and double application before any mutation.
    subprocess.run(["git", "-C", str(args.core), "apply", "--check", str(patch)], check=True)
    subprocess.run(["git", "-C", str(args.core), "apply", str(patch)], check=True)
    print("Prototype core patch applied. No build, SQL import or deployment was performed.")


if __name__ == "__main__":
    main()
