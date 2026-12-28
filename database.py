"""SQLite and Laragon MySQL storage for the exam server."""
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / '.vendor'))
CONFIG = ROOT / 'database.json'


def settings():
    return json.loads(CONFIG.read_text(encoding='utf-8')) if CONFIG.exists() else {'backend': 'sqlite'}


class MySQLConnection:
    def __init__(self, connection):
        self.connection = connection
        self.cursors = []

    def execute(self, sql, params=()):
        cursor = self.connection.cursor()
        self.cursors.append(cursor)
        try:
            cursor.execute(sql.replace('?', '%s'), params)
        except Exception as exc:
            import pymysql
            if isinstance(exc, pymysql.IntegrityError):
                raise sqlite3.IntegrityError(str(exc)) from exc
            raise
        return cursor

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        try:
            if kind is None:
                self.connection.commit()
            else:
                self.connection.rollback()
        finally:
            for cursor in self.cursors:
                cursor.close()
            self.connection.close()


def connect():
    config = settings()
    if config.get('backend') == 'sqlite':
        connection = sqlite3.connect(ROOT / 'data' / 'exam.sqlite3', timeout=15)
        connection.row_factory = sqlite3.Row
        return connection
    if config.get('backend') != 'mysql':
        raise ValueError('database.json: backend must be sqlite or mysql')
    import pymysql
    return MySQLConnection(pymysql.connect(
        host=config.get('host', '127.0.0.1'), port=int(config.get('port', 3306)),
        user=config['user'], password=config.get('password', ''),
        database=config['database'], charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor, autocommit=False,
        connect_timeout=5, read_timeout=15, write_timeout=15,
    ))


def create_table(connection):
    if settings().get('backend') == 'mysql':
        connection.execute("""CREATE TABLE IF NOT EXISTS attempts(
            token VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
            mssv VARCHAR(40) COLLATE utf8mb4_general_ci UNIQUE,
            name TEXT, exam VARCHAR(10), started DOUBLE, deadline DOUBLE,
            updated DOUBLE, submitted DOUBLE, status VARCHAR(20),
            code1 MEDIUMTEXT NOT NULL, code2 MEDIUMTEXT NOT NULL,
            json_data MEDIUMTEXT NOT NULL, score DOUBLE, result MEDIUMTEXT,
            final_score DOUBLE, note TEXT NOT NULL, error TEXT NOT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    else:
        connection.execute("""CREATE TABLE IF NOT EXISTS attempts(
          token TEXT PRIMARY KEY, mssv TEXT UNIQUE COLLATE NOCASE, name TEXT, exam TEXT,
          started REAL, deadline REAL, updated REAL, submitted REAL, status TEXT,
          code1 TEXT DEFAULT '', code2 TEXT DEFAULT '', json_data TEXT DEFAULT '',
          score REAL, result TEXT, final_score REAL, note TEXT DEFAULT '', error TEXT DEFAULT '')""")
    if settings().get('backend') == 'mysql':
        connection.execute("""CREATE TABLE IF NOT EXISTS previews(
            token VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
            source_hash CHAR(64) NOT NULL, checked_at DOUBLE NOT NULL,
            result MEDIUMTEXT NOT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    else:
        connection.execute("""CREATE TABLE IF NOT EXISTS previews(
            token TEXT PRIMARY KEY, source_hash TEXT NOT NULL,
            checked_at REAL NOT NULL, result TEXT NOT NULL)""")
    if settings().get('backend') == 'mysql':
        connection.execute("""CREATE TABLE IF NOT EXISTS code_history(
            revision_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
            token VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            question INT NOT NULL, content_hash CHAR(64) NOT NULL,
            normalized_hash CHAR(64) NOT NULL, renamed_hash CHAR(64) NOT NULL,
            eligible INT NOT NULL, code MEDIUMTEXT NOT NULL, first_seen DOUBLE NOT NULL,
            timing_source VARCHAR(16) NOT NULL,
            UNIQUE KEY version_once(token,question,content_hash)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    else:
        connection.execute("""CREATE TABLE IF NOT EXISTS code_history(
            revision_id TEXT PRIMARY KEY, token TEXT NOT NULL, question INTEGER NOT NULL,
            content_hash TEXT NOT NULL, normalized_hash TEXT NOT NULL, renamed_hash TEXT NOT NULL,
            eligible INTEGER NOT NULL, code TEXT NOT NULL, first_seen REAL NOT NULL,
            timing_source TEXT NOT NULL, UNIQUE(token,question,content_hash))""")
    if settings().get('backend') == 'mysql':
        connection.execute("""CREATE TABLE IF NOT EXISTS similarity_alerts(
            left_token VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            right_token VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            question INT NOT NULL, left_revision CHAR(32) NOT NULL,
            right_revision CHAR(32) NOT NULL, similarity DOUBLE NOT NULL,
            PRIMARY KEY(left_token,right_token,question)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    else:
        connection.execute("""CREATE TABLE IF NOT EXISTS similarity_alerts(
            left_token TEXT NOT NULL, right_token TEXT NOT NULL, question INTEGER NOT NULL,
            left_revision TEXT NOT NULL, right_revision TEXT NOT NULL, similarity REAL NOT NULL,
            PRIMARY KEY(left_token,right_token,question))""")
    if settings().get('backend') == 'mysql':
        connection.execute("""CREATE TABLE IF NOT EXISTS activity_events(
            event_id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
            token VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
            question INT NOT NULL, kind VARCHAR(24) NOT NULL, received_at DOUBLE NOT NULL,
            metadata TEXT NOT NULL, code_before MEDIUMTEXT NOT NULL, code_after MEDIUMTEXT NOT NULL,
            INDEX activity_student(token,received_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    else:
        connection.execute("""CREATE TABLE IF NOT EXISTS activity_events(
            event_id TEXT PRIMARY KEY, token TEXT NOT NULL, question INTEGER NOT NULL,
            kind TEXT NOT NULL, received_at REAL NOT NULL, metadata TEXT NOT NULL,
            code_before TEXT NOT NULL, code_after TEXT NOT NULL)""")
        connection.execute('CREATE INDEX IF NOT EXISTS activity_student ON activity_events(token,received_at)')
