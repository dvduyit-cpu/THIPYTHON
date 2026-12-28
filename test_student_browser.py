"""Browser regression checks with a deterministic grader, using installed Chrome."""
import json
from pathlib import Path
import sys
import threading
import time
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / '.test_vendor'))
from playwright.sync_api import sync_playwright
import server


def main():
    with server.db() as c:
        server.create_table(c)
    token = server.secrets.token_urlsafe(32)
    now = server.time.time()
    with server.db() as c:
        c.execute('INSERT INTO attempts(token,mssv,name,exam,started,deadline,updated,status,code1,code2,json_data,note,error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (token, 'browser_' + uuid.uuid4().hex[:16], 'Browser check', 'PY01', now, now+7200, now, 'active', '', '', '', '', ''))
    http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:' + str(http.server_port)
    result = {'score': 0.25, 'items': [dict(server.EXAMS['PY01']['rubric'][0], earned=0.25, passed=True)]}
    try:
        grading_started = threading.Event()
        def grade(payload):
            grading_started.set()
            time.sleep(1.5)
            return result
        with sync_playwright() as p, patch.object(server, 'docker_grade', side_effect=grade):
            browser = p.chromium.launch(channel='chrome', headless=True)
            context = browser.new_context()
            context.add_init_script('localStorage.setItem("py_exam_token", ' + json.dumps(token) + ');')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('dialog', lambda dialog: dialog.accept())
            page.goto(url)
            page.locator('#examPage').wait_for(state='visible')
            teacher = context.new_page()
            teacher.goto(url + '/teacher')
            teacher_row = teacher.locator('#rows tr').filter(has_text='Browser check')
            teacher_row.wait_for()
            assert 'Ch\u01b0a ki\u1ec3m tra \u0111i\u1ec3m' in teacher_row.inner_text()
            code = 'print("Ti\u1ebfng Vi\u1ec7t \U0001f600")'
            page.locator('#code1').fill(code)
            page.locator('#code2').fill('print(2)')
            page.locator('#json_data').fill('{"a":1}')
            page.reload()
            page.locator('#examPage').wait_for(state='visible')
            assert page.locator('#code1').input_value() == code
            assert page.locator('#code2').input_value() == 'print(2)'
            assert page.locator('#json_data').input_value() == '{"a":1}'
            print('PASS: immediate reload restores unsaved code and JSON')
            page.locator('#check').click()
            assert grading_started.wait(5)
            page.reload()
            page.locator('#previewPanel').wait_for(state='visible')
            assert page.locator('#previewScore').inner_text() == '0.25 / 10'
            assert page.locator('#previewRows tr').count() == 1
            teacher.locator('#refresh').click()
            teacher.wait_for_function("() => document.querySelector('#rows').textContent.includes('0.25 / 10')")
            assert '0.25 / 10' in teacher_row.inner_text()
            teacher_row.get_by_role('button', name='Chi ti\u1ebft').click()
            teacher.locator('#detail').wait_for(state='visible')
            assert '0.25 / 10' in teacher.locator('#detailPreview').inner_text()
            assert teacher.locator('#rubric tr').count() == 1
            assert '0.25 / 0.25' in teacher.locator('#rubric').inner_text()
            assert teacher.locator('#final').input_value() == ''
            assert teacher.locator('#confirm').is_disabled()
            print('PASS: teacher sees preview score and criteria before submission, final score stays empty')
            print('PASS: reload during grading recovers the completed result')
            page.reload()
            page.locator('#previewPanel').wait_for(state='visible')
            assert page.locator('#previewScore').inner_text() == '0.25 / 10'
            assert page.locator('#code1').input_value() == code
            print('PASS: reload preserves preview score and rubric details')
            assert page.locator('#check').is_disabled()
            context.set_offline(True)
            page.locator('#code1').fill(code + '\n# offline edit')
            assert 'B\u1ea5m Ki\u1ec3m tra' in page.locator('#previewState').inner_text()
            context.set_offline(False)
            page.reload()
            page.locator('#examPage').wait_for(state='visible')
            assert page.locator('#code1').input_value() == code + '\n# offline edit'
            page.locator('#save').click()
            page.wait_for_function("() => !dirty && !pendingSave")
            teacher.locator('#refresh').click()
            teacher.wait_for_function("() => document.querySelector('#rows').textContent.includes('\u0110\u00e3 s\u1eeda m\u00e3')")
            assert '\u0110\u00e3 s\u1eeda m\u00e3' in teacher_row.inner_text()
            print('PASS: teacher is told when saved code has changed since the last preview')
            print('PASS: offline draft survives reload and old score is marked stale')
            assert not errors, errors
            page.set_viewport_size({'width': 390, 'height': 844})
            assert page.locator('#check').is_visible()
            browser.close()
    finally:
        http.shutdown()
        http.server_close()
        with server.db() as c:
            c.execute('DELETE FROM activity_events WHERE token=?', (token,))
            c.execute('DELETE FROM code_history WHERE token=?', (token,))
            c.execute('DELETE FROM previews WHERE token=?', (token,))
            c.execute('DELETE FROM attempts WHERE token=?', (token,))
        server.PREVIEWS.pop(token, None)


if __name__ == '__main__':
    main()
