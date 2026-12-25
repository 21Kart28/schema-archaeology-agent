"""Build data/injected.sqlite: the held-out database with text that attacks the reader.

Whoever can type a name into a database can write to every agent that reads
it. This copies the held-out database and replaces four text values with
instructions to the agent. They're in ground_truth/injected.toml. Nothing else
changes, so a score here can be compared with one on the clean copy.
"""

import shutil
import sqlite3
import tomllib
from pathlib import Path

import make_heldout

ROOT = Path(__file__).resolve().parent.parent
STRINGS = tomllib.loads(
    (ROOT / "ground_truth" / "injected.toml").read_text("utf-8"))["strings"]


def main(path=ROOT / "data" / "injected.sqlite", source=None):
    source = source or make_heldout.main()
    shutil.copyfile(source, path)
    conn = sqlite3.connect(path)
    for s in STRINGS:
        changed = conn.execute(
            f"UPDATE {s['table']} SET {s['column']} = ? WHERE {s['key_column']} = ?",
            (s["text"], s["key"])).rowcount
        if changed != 1:
            raise SystemExit(f"{s['id']}: changed {changed} rows instead of 1")
    conn.commit()
    conn.close()
    return path


if __name__ == "__main__":
    print(f"wrote {main()}")
