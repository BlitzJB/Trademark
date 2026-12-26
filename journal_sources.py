"""Which applications each journal file contained, and which files are ingested.

An application is stored once, under the first file it was seen in, and can be
merged into a combined record. This keeps the link from every file to its
applications, so a file can be analysed on its own marks only.
"""
import sqlite3
from contextlib import closing
from itertools import islice

DB_PATH = "journal_sources.db"


class NoApplicationsFound(Exception):
    """A journal file was read but contained no applications."""


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS source_applications (
            source_file TEXT NOT NULL,
            application_number TEXT NOT NULL,
            PRIMARY KEY (source_file, application_number)
        ) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS ingested_files (
            sha256 TEXT PRIMARY KEY,
            path TEXT NOT NULL,
            status TEXT NOT NULL,
            applications INTEGER NOT NULL,
            detail TEXT,
            finished_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    return conn


def record_source_applications(source_file, application_numbers):
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM source_applications WHERE source_file = ?", (str(source_file),))
        conn.executemany("INSERT INTO source_applications VALUES (?, ?)",
                         [(str(source_file), number) for number in application_numbers])


def source_applications(source_file):
    with closing(connect()) as conn:
        rows = conn.execute("SELECT application_number FROM source_applications "
                            "WHERE source_file = ?", (str(source_file),))
        return {number for (number,) in rows}


def rows_from_source(cursor, source_file, limit):
    """Keep the rows whose first column names an application in source_file.

    Combined records hold several application numbers separated by commas.
    """
    wanted = source_applications(source_file)
    matching = (row for row in cursor
                if any(number.strip() in wanted for number in row[0].split(",")))
    return list(islice(matching, limit))
