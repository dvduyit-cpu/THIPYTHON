"""Activity metadata, evidence, authorization and transaction tests on disposable SQLite."""
import json
import unittest
import urllib.error
import uuid
from unittest.mock import patch
import activity
import server
import test_similarity as fixtures

CODE = fixtures.CODE

LONG_CODE = CODE + '\n'.join('print("example line ' + str(i) + ': testing submission history")' for i in range(25))


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SimilarityTests()
        self.fixture.setUp()
        self.token = self.fixture.start('activity_student')

    def tearDown(self):
        self.fixture.tearDown()

    def request(self, path, data=None, token=None, host=None):
        return self.fixture.request(path, data, self.token if token is None else token, host)

    def paste(self, **changes):
        return dict(event_id=uuid.uuid4().hex, question=1, code_before='', code_after=LONG_CODE,
                    pasted_chars=len(LONG_CODE), pasted_lines=len(LONG_CODE.splitlines()), **changes)

    def test_server_large_changes_keep_before_after_without_affecting_score(self):
        initial = self.request('/api/session')['session']
        self.fixture.save(self.token, LONG_CODE)
        events = self.request('/api/teacher/activity')['events']
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['kind'], 'save_change')
        self.assertEqual(events[0]['metadata']['source'], 'server')
        self.assertTrue(events[0]['metadata']['flagged'])
        evidence = self.request('/api/teacher/activity/event/' + events[0]['event_id'])
        self.assertEqual(evidence['code_before'], '')
        self.assertEqual(evidence['code_after'], LONG_CODE)
        self.fixture.save(self.token, LONG_CODE)
        self.assertEqual(len(self.request('/api/teacher/activity')['events']), 1)
        after = self.request('/api/session')['session']
        self.assertEqual(after['deadline'], initial['deadline'])
        self.assertIsNone(after['score'])
        self.assertEqual(after['status'], 'active')

    def test_browser_paste_is_labelled_and_deduplicated_without_writing_answer(self):
        event = self.paste()
        self.request('/api/activity', event)
        self.request('/api/activity', event)
        report = self.request('/api/teacher/activity')
        self.assertEqual(report['counts'][self.token], {'pastes': 1, 'flags': 1})
        self.assertEqual(len(report['events']), 1)
        self.assertEqual(report['events'][0]['metadata']['source'], 'browser')
        self.assertEqual(self.request('/api/session')['session']['code1'], '')
        small = self.paste()
        small.update(code_after='print(1)', pasted_chars=8, pasted_lines=1)
        self.request('/api/activity', small)
        report = self.request('/api/teacher/activity')
        self.assertEqual(report['counts'][self.token], {'pastes': 2, 'flags': 1})
        self.assertFalse(report['events'][0]['metadata']['flagged'])

    def test_validation_filtering_and_teacher_access(self):
        for field, value in [('question', 3), ('event_id', 'bad'), ('pasted_chars', '600'), ('code_after', 'x'*60001)]:
            body = self.paste()
            body[field] = value
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request('/api/activity', body)
            self.assertEqual(error.exception.code, 400)
        other = self.fixture.start('other_student')
        self.request('/api/activity', self.paste())
        self.assertEqual(self.request('/api/teacher/activity/' + other)['events'], [])
        for path in ['/api/teacher/activity', '/api/teacher/activity/event/' + 'a'*32]:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request(path, host='192.168.120.99')
            self.assertEqual(error.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('/api/teacher/activity/event/' + 'a'*32)
        self.assertEqual(error.exception.code, 404)

    def test_failed_event_transaction_rolls_back_answer_and_history(self):
        self.fixture.save(self.token, CODE)
        with patch.object(activity, 'record_changes', side_effect=RuntimeError('simulated write failure')):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.fixture.save(self.token, LONG_CODE)
        self.assertEqual(error.exception.code, 500)
        self.assertEqual(self.request('/api/session')['session']['code1'], CODE)
        with server.db() as c:
            count = c.execute('SELECT COUNT(*) AS n FROM code_history WHERE token=?', (self.token,)).fetchone()['n']
            self.assertEqual(count, 1)
        self.assertEqual(self.request('/api/teacher/activity')['events'], [])

    def test_no_backdated_events_and_locked_attempt_rejects_paste(self):
        with server.db() as c:
            c.execute('UPDATE attempts SET code1=? WHERE token=?', (LONG_CODE, self.token))
        self.fixture.save(self.token, LONG_CODE)
        self.assertEqual(self.request('/api/teacher/activity')['events'], [])
        self.request('/api/submit', {'code1': LONG_CODE, 'code2': '', 'json_data': ''})
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('/api/activity', self.paste())
        self.assertEqual(error.exception.code, 409)


if __name__ == '__main__':
    unittest.main()
