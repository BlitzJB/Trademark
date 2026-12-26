"""One-time export of Trade Marks Journal PDFs into a local corpus.

Run by hand, not on a schedule. It downloads one file at a time with a pause
between files, never fetches a file the corpus already has, and stops as soon
as the site refuses a request or returns something other than a PDF.

    python journal_export.py CORPUS_DIR --since 2026-08-26

Corpus layout, which corpus_ingest.py reads:

    CORPUS_DIR/index.html              the journal list as it was on export
    CORPUS_DIR/manifest.json           issue, date, size and hash of each file
    CORPUS_DIR/<journal no>/<name>.pdf
"""
import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

LIST_URL = "https://search.ipindia.gov.in/IPOJournal/Journal/Trademark"
FILE_URL = "https://search.ipindia.gov.in/IPOJournal/Journal/ViewJournal"
HEADERS = {"User-Agent": "trademark-journal-export/1.0"}
ISSUE_RE = re.compile(
    r"<td>\d+</td>\s*<td>(\d+)</td>\s*<td>(\d{2}/\d{2}/\d{4})</td>(.*?)</tr>", re.S)
FILE_RE = re.compile(r'name="FileName" value="([^"]*)"')


class ExportStopped(Exception):
    """The site did not return the file; do not keep asking."""


def parse_index(page):
    """Return [(journal_no, publication date, [remote file name, ...])]."""
    issues = []
    for journal_no, published, cells in ISSUE_RE.findall(page):
        files = [html.unescape(name) for name in FILE_RE.findall(cells)]
        issues.append((journal_no, datetime.strptime(published, "%d/%m/%Y").date(), files))
    return issues


def local_name(remote_name):
    name = re.split(r"[\\/]", remote_name)[-1]
    return re.sub(r"[^\w .()-]", "_", name).lstrip(".")


def download(remote_name, target, timeout):
    """Download one PDF to target, checking that it arrived complete."""
    body = urllib.parse.urlencode({"FileName": remote_name}).encode()
    request = urllib.request.Request(FILE_URL, data=body, headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, \
                open(target, "wb") as out:
            expected = response.headers.get("Content-Length")
            shutil.copyfileobj(response, out)
    except (urllib.error.URLError, OSError) as error:
        raise ExportStopped(f"{remote_name}: {error}") from error
    size = target.stat().st_size
    with open(target, "rb") as pdf:
        if not pdf.read(1024).lstrip().startswith(b"%PDF-"):
            raise ExportStopped(f"{remote_name}: the site did not return a PDF")
    if expected and size != int(expected):
        raise ExportStopped(f"{remote_name}: got {size} of {expected} bytes")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def export(corpus, since, pause=15, timeout=120):
    corpus.mkdir(parents=True, exist_ok=True)
    manifest_path = corpus / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    request = urllib.request.Request(LIST_URL, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        page = response.read().decode("utf-8", errors="replace")
    (corpus / "index.html").write_text(page, encoding="utf-8")

    issues = [issue for issue in parse_index(page) if issue[1] >= since]
    if not issues:
        raise ExportStopped("no issues found in that range; has the page changed?")
    wanted = [(no, published, name) for no, published, names in issues for name in names]
    print(f"{len(issues)} issues, {len(wanted)} files since {since}", flush=True)

    with tempfile.TemporaryDirectory() as scratch:
        for n, (journal_no, published, remote_name) in enumerate(wanted, 1):
            relative = f"{journal_no}/{local_name(remote_name)}"
            target = corpus / relative
            if relative in manifest and target.exists():
                continue
            if not target.exists():
                time.sleep(pause)
                partial = Path(scratch) / "download.pdf"
                download(remote_name, partial, timeout)
                target.parent.mkdir(exist_ok=True)
                # Copy then rename, so a partial file never has the final name.
                staged = target.with_name(target.name + ".part")
                shutil.copyfile(partial, staged)
                staged.replace(target)
            manifest[relative] = {
                "journal_no": journal_no,
                "published": published.isoformat(),
                "remote_name": remote_name,
                "bytes": target.stat().st_size,
                "sha256": sha256(target),
                "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            manifest_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
            print(f"[{n}/{len(wanted)}] {relative} {manifest[relative]['bytes']:,} bytes",
                  flush=True)
    return len(wanted)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--since", type=date.fromisoformat, required=True,
                        help="earliest publication date to export, YYYY-MM-DD")
    parser.add_argument("--pause", type=float, default=15,
                        help="seconds to wait before each download (default 15)")
    args = parser.parse_args()
    try:
        count = export(args.corpus, args.since, args.pause)
    except ExportStopped as stopped:
        sys.exit(f"Stopped: {stopped}\nFiles saved so far are kept; run again later to resume.")
    print(f"Export complete: {count} files in {args.corpus}")


if __name__ == "__main__":
    main()
