"""Comparison and history tests run against a disposable SQLite database."""
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
import database
import server
import similarity

CODE = '''def calculate_total(records):
    total = 0
    for record in records:
        if record > 0:
            total += record * 2
    return total

print(calculate_total([1, 2, 3]))
'''


class SimilarityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=server.DATA, prefix='similarity-test-')
        self.path = Path(self.temp.name) / 'test.sqlite3'
        class ClosingConnection(sqlite3.Connection):
            def __exit__(self, *args):
                try:
                    return super().__exit__(*args)
                finally:
                    self.close()
        def connect():
            c = sqlite3.connect(self.path, timeout=15, factory=ClosingConnection)
            c.row_factory = sqlite3.Row
            return c
        self.db_patch = patch.object(server, 'db', side_effect=connect)
        self.db_patch.start()
        with connect() as c, patch.object(database, 'settings', return_value={'backend': 'sqlite'}):
            database.create_table(c)
        self.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        self.http.daemon_threads = False
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:' + str(self.http.server_port)

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        self.db_patch.stop()
        self.temp.cleanup()

    def request(self, path, data=None, token='', host=None):
        headers = {'Content-Type': 'application/json', 'X-Exam-Token': token}
        if host:
            headers['Host'] = host
        req = urllib.request.Request(self.base + path, headers=headers,
                                     data=None if data is None else json.dumps(data).encode())
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.load(r)

    def start(self, mssv, exam='PY01'):
        return self.request('/api/start', {'name': mssv, 'mssv': mssv, 'exam': exam})['token']

    def save(self, token, code, second=''):
        self.request('/api/save', {'code1': code, 'code2': second, 'json_data': ''}, token)

    def matches(self):
        return self.request('/api/teacher/similarity')['matches']

    def test_history_order_survives_repeat_saves_reverts_and_editing_away(self):
        first, second = self.start('first'), self.start('second', 'PY02')
        self.save(first, CODE)
        self.save(first, CODE)
        self.save(second, CODE)
        match = self.matches()[0]
        self.assertEqual(match['method'], 'exact')
        self.assertEqual(match['similarity'], 100)
        self.assertTrue(match['order_known'])
        self.assertEqual(match['left']['token'], first)
        with server.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM code_history WHERE token=?', (first,)).fetchone()['n'], 1)
        earliest = match['left']['first_seen']
        # Changing/clearing a current answer must not erase the earlier matching version.
        self.save(first, 'print("unrelated")')
        historical = self.matches()[0]
        self.assertFalse(historical['left']['is_current'])
        detail = self.request('/api/teacher/compare/' + historical['left']['revision_id'] + '/' + historical['right']['revision_id'])
        self.assertEqual(detail['left']['code'], CODE)
        self.save(first, CODE)
        self.assertEqual(self.matches()[0]['left']['first_seen'], earliest)
        self.assertTrue(self.matches()[0]['left']['is_current'])

    def test_comments_formatting_and_consistent_renames_are_detected(self):
        first, second = self.start('first'), self.start('second')
        self.save(first, CODE)
        self.save(second, '# comment\n' + CODE.replace('total +=', 'total  +='))
        self.assertEqual(self.matches()[0]['method'], 'tokens')
        renamed = CODE.replace('calculate_total', 'sum_positive').replace('records', 'values').replace('record', 'value').replace('total', 'answer')
        self.save(second, renamed)
        with server.db() as c:
            # Keep just the renamed evidence to exercise the rename comparison independently.
            c.execute('DELETE FROM code_history WHERE token=? AND content_hash<>?', (second, similarity.digest(renamed)))
        self.assertEqual(self.matches()[0]['method'], 'renamed')

    def test_blank_short_and_different_questions_do_not_trigger(self):
        first, second = self.start('first'), self.start('second')
        self.save(first, 'print(1)')
        self.save(second, 'print(1)')
        self.assertEqual(self.matches(), [])
        self.save(first, CODE)
        self.save(second, '', CODE)
        self.assertEqual(self.matches(), [])
        # Student-controlled Host headers cannot access teacher-only evidence.
        for path in ['/api/teacher/similarity', '/api/teacher/compare/' + 'a'*32 + '/' + 'b'*32]:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request(path, host='192.168.120.99')
            self.assertEqual(error.exception.code, 403)

    def test_baseline_does_not_invent_historical_order(self):
        first, second = self.start('first'), self.start('second')
        with server.db() as c:
            c.execute('UPDATE attempts SET code1=? WHERE token=?', (CODE, first))
            similarity.record_versions(c, first, (CODE, ''), baseline=True)
        self.save(second, CODE)
        match = self.matches()[0]
        self.assertFalse(match['order_known'])
        self.assertIn('baseline', [match['left']['timing_source'], match['right']['timing_source']])

    def test_near_match_and_transaction_rollback(self):
        first, second = self.start('first'), self.start('second')
        long_code = CODE + '\n'.join('print(calculate_total([' + str(i) + ', 2, 3]))' for i in range(10))
        self.save(first, long_code)
        self.save(second, long_code.replace('record * 2', 'record * 3'))
        match = self.matches()[0]
        self.assertEqual(match['method'], 'similar')
        self.assertGreaterEqual(match['similarity'], 90)
        self.save(second, 'print("changed away from near match")')
        remembered = self.matches()[0]
        self.assertEqual(remembered['method'], 'similar')
        self.assertFalse(remembered['right']['is_current'])
        with self.assertRaises(RuntimeError):
            with server.db() as c:
                similarity.record_versions(c, first, (CODE + '# rollback', ''))
                raise RuntimeError('rollback')
        with server.db() as c:
            self.assertIsNone(c.execute('SELECT revision_id FROM code_history WHERE content_hash=?',
                                       (similarity.digest(CODE + '# rollback'),)).fetchone())


if __name__ == '__main__':
    unittest.main()
