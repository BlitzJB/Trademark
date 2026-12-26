"""Ingest trademark data by replaying a saved corpus of files.

    python corpus_ingest.py CORPUS_DIR

Nothing here touches the network. Files are read oldest issue first, and each
file is recorded by content hash once it is done, so the command can be stopped
and rerun safely. Databases and logos are written to the current directory,
which must be the one the API runs from.

To feed the same pipeline from a live source later, pass ingest() any iterable
of file paths. To support another kind of file, such as a WIPO export, add a
reader to READERS: a function that takes the path, stores its applications and
calls journal_sources.record_source_applications().
"""
import argparse
import re
import sys
from contextlib import closing
from pathlib import Path

from journal_export import sha256
from journal_sources import NoApplicationsFound, connect, source_applications

# Written by journal_export.py next to the journal files.
EXPORT_FILES = {"manifest.json", "index.html"}


def read_journal_pdf(path):
    # Imported here because it loads the image models.
    from journal_processor import process_trademarks
    process_trademarks(path)


READERS = {".pdf": read_journal_pdf}


def corpus_files(corpus):
    """Every data file in the corpus, oldest journal issue first."""
    def order(path):
        issue = path.parent.name
        return (int(issue) if issue.isdigit() else 0,
                [int(part) if part.isdigit() else 0 for part in re.findall(r"\d+", path.name)],
                str(path))
    files = (path for path in Path(corpus).resolve().rglob("*")
             if path.is_file() and path.name not in EXPORT_FILES
             and not path.name.startswith(".") and path.suffix != ".part")
    return sorted(files, key=order)


def ingest(paths, readers=READERS):
    """Ingest each file once. Returns {status: [path, ...]}."""
    outcome = {"done": [], "already done": [], "empty": [], "failed": [], "unsupported": []}
    for path in map(Path, paths):
        reader = readers.get(path.suffix.lower())
        if reader is None:
            outcome["unsupported"].append(path)
            continue
        digest = sha256(path)
        with closing(connect()) as conn:
            done = conn.execute("SELECT 1 FROM ingested_files WHERE sha256 = ? AND status = 'done'",
                                (digest,)).fetchone()
        if done:
            outcome["already done"].append(path)
            continue

        detail = None
        try:
            reader(str(path))
            status = "done"
        except NoApplicationsFound as error:
            status, detail = "empty", str(error)
        except Exception as error:  # one bad file must not stop the replay
            status, detail = "failed", f"{type(error).__name__}: {error}"
        count = len(source_applications(path)) if status == "done" else 0
        with closing(connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO ingested_files "
                         "(sha256, path, status, applications, detail) VALUES (?, ?, ?, ?, ?)",
                         (digest, str(path), status, count, detail))
        outcome[status].append(path)
        print(f"{status}: {path} ({detail or f'{count} applications'})", flush=True)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("corpus", type=Path)
    args = parser.parse_args()
    if not args.corpus.is_dir():
        parser.error(f"{args.corpus} is not a folder")

    outcome = ingest(corpus_files(args.corpus))
    print("\n" + ", ".join(f"{len(paths)} {status}" for status, paths in outcome.items()))
    # An empty file is worth a look: a layout change looks exactly like this.
    for status in ("empty", "failed", "unsupported"):
        for path in outcome[status]:
            print(f"  {status}: {path}")
    if outcome["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
