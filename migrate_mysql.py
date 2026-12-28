"""Copy existing SQLite attempts into an empty MySQL database."""
import sqlite3
from database import ROOT, connect, create_table, settings


def main():
    if settings().get('backend') != 'mysql':
        raise RuntimeError('Select mysql in database.json first.')
    source = ROOT / 'data' / 'exam.sqlite3'
    rows = []
    if source.exists():
        old = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
        old.row_factory = sqlite3.Row
        try:
            rows = old.execute('SELECT * FROM attempts').fetchall()
        finally:
            old.close()
    with connect() as target:
        create_table(target)
        if target.execute('SELECT COUNT(*) AS n FROM attempts').fetchone()['n']:
            raise RuntimeError('MySQL attempts is not empty; no data was copied.')
        for row in rows:
            columns = list(row.keys())
            sql = 'INSERT INTO attempts (' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')'
            target.execute(sql, tuple(row))
    print(f'Copied {len(rows)} attempts. Original SQLite file is unchanged.')


if __name__ == '__main__':
    main()
