"""Integration checks against an isolated HTTP server and disposable test attempts."""
import json
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from unittest.mock import patch
import server


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with server.db() as c:
            server.create_table(c)
        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:' + str(cls.http.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def request(self, path, data=None):
        headers = {'X-Exam-Token': getattr(self, 'token', ''), 'Content-Type': 'application/json'}
        request = urllib.request.Request(self.base + path, headers=headers,
                                        data=None if data is None else json.dumps(data).encode())
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.load(response)

    def setUp(self):
        self.token = self.request('/api/start', {
            'name': 'Preview integration check', 'mssv': 'test_' + uuid.uuid4().hex[:20], 'exam': 'PY01'
        })['token']
        self.data = {'code1': 'print("Ti\u1ebfng Vi\u1ec7t \U0001f600 100% ?")', 'code2': '', 'json_data': '{}'}
        self.result = {'score': 0.25, 'items': [dict(server.EXAMS['PY01']['rubric'][0], earned=0.25, passed=True)]}

    def tearDown(self):
        with server.db() as c:
            c.execute('DELETE FROM activity_events WHERE token=?', (self.token,))
            c.execute('DELETE FROM code_history WHERE token=?', (self.token,))
            c.execute('DELETE FROM previews WHERE token=?', (self.token,))
            c.execute('DELETE FROM attempts WHERE token=?', (self.token,))
        server.PREVIEWS.pop(self.token, None)

    def test_preview_persists_without_submitting_and_becomes_stale_after_edit(self):
        before = self.request('/api/session')['session']
        with patch.object(server, 'docker_grade', return_value=self.result):
            result = self.request('/api/preview', self.data)
        self.assertEqual(result['score'], 0.25)
        self.assertEqual(len(result['items']), 1)
        restored = self.request('/api/session')
        self.assertEqual(restored['session']['status'], 'active')
        self.assertEqual(restored['session']['deadline'], before['deadline'])
        for key, value in self.data.items():
            self.assertEqual(restored['session'][key], value)
        self.assertTrue(restored['preview']['matches_current'])
        self.assertEqual(restored['preview']['items'], result['items'])
        teacher_rows = self.request('/api/teacher/list')['rows']
        teacher_row = next(row for row in teacher_rows if row['token'] == self.token)
        self.assertEqual(teacher_row['preview']['score'], 0.25)
        self.assertTrue(teacher_row['preview']['matches_current'])
        self.assertIsNone(teacher_row['score'])
        self.assertIsNone(teacher_row['final_score'])
        detail = self.request('/api/teacher/detail/' + self.token)
        self.assertEqual(detail['preview']['items'], result['items'])
        self.request('/api/save', dict(self.data, code1='print("changed")'))
        self.assertFalse(self.request('/api/session')['preview']['matches_current'])
        detail = self.request('/api/teacher/detail/' + self.token)
        self.assertFalse(detail['preview']['matches_current'])
        teacher_row = next(row for row in self.request('/api/teacher/list')['rows'] if row['token'] == self.token)
        self.assertFalse(teacher_row['preview']['matches_current'])

    def test_grader_failure_keeps_draft_and_does_not_invent_score(self):
        with patch.object(server, 'docker_grade', side_effect=RuntimeError('Docker unavailable')):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request('/api/preview', self.data)
        self.assertEqual(error.exception.code, 503)
        restored = self.request('/api/session')
        self.assertEqual(restored['session']['code1'], self.data['code1'])
        self.assertEqual(restored['session']['status'], 'active')
        self.assertIsNone(restored['preview'])
        row = next(row for row in self.request('/api/teacher/list')['rows'] if row['token'] == self.token)
        self.assertIsNone(row['preview'])

    def test_teacher_sees_zero_as_a_checked_score(self):
        with patch.object(server, 'docker_grade', return_value={'score': 0, 'items': []}):
            self.request('/api/preview', self.data)
        row = next(row for row in self.request('/api/teacher/list')['rows'] if row['token'] == self.token)
        self.assertEqual(row['preview']['score'], 0)
        self.assertTrue(row['preview']['matches_current'])
        self.assertEqual(row['status'], 'active')

    def test_preview_cooldown_and_submitted_attempt_cannot_be_changed(self):
        with patch.object(server, 'docker_grade', return_value=self.result):
            self.request('/api/preview', self.data)
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request('/api/preview', self.data)
            self.assertEqual(error.exception.code, 429)
        self.request('/api/submit', self.data)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('/api/preview', dict(self.data, code1='changed'))
        self.assertEqual(error.exception.code, 409)
        self.assertEqual(self.request('/api/session')['session']['code1'], self.data['code1'])


if __name__ == '__main__':
    unittest.main()
