"""Real paste, queued delivery, teacher evidence and existing draft flow in Chrome."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / '.test_vendor'))
from playwright.sync_api import sync_playwright
import test_similarity as fixtures
from test_activity import LONG_CODE


def main():
    fixture = fixtures.SimilarityTests()
    fixture.setUp()
    try:
        token = fixture.start('PASTE_STUDENT')
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='chrome', headless=True)
            context = browser.new_context(permissions=['clipboard-read', 'clipboard-write'])
            context.add_init_script('localStorage.setItem("py_exam_token",'+json.dumps(token)+');')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('dialog', lambda dialog: dialog.accept())
            page.goto(fixture.base)
            page.locator('#examPage').wait_for(state='visible')
            assert page.locator('#activityInfo').is_visible()
            page.evaluate('(text) => navigator.clipboard.writeText(text)', LONG_CODE)
            page.locator('#code1').click()
            page.keyboard.press('Control+V')
            page.wait_for_function('() => pendingActivity.length === 0 && !sendingActivity')
            assert page.locator('#code1').input_value() == LONG_CODE
            teacher = context.new_page()
            teacher.on('pageerror', lambda error: errors.append(str(error)))
            teacher.goto(fixture.base + '/teacher')
            teacher.wait_for_function("() => document.querySelector('#activityRows').textContent.includes('Trình duyệt báo dán')")
            paste_row = teacher.locator('#activityRows tr').filter(has_text='Trình duyệt báo dán')
            assert paste_row.count() == 1
            assert teacher.locator('#activityBadge').is_visible()
            paste_row.get_by_role('button').click()
            teacher.locator('#activityComparePanel').wait_for(state='visible')
            assert teacher.locator('#eventAfterCode').text_content() == LONG_CODE
            assert 'Trống' in teacher.locator('#eventBeforeCode').text_content()
            assert 'Không đủ để kết luận dùng AI' in teacher.locator('#activityCompareInfo').inner_text()
            print('PASS: actual browser paste is recorded, teacher sees facts and before/after without AI verdict')
            # Block only event delivery: saving answers must continue to work.
            page.route('**/api/activity', lambda route: route.abort())
            second = LONG_CODE + '\n# offline queue test'
            page.bring_to_front()
            page.evaluate('(text) => navigator.clipboard.writeText(text)', second)
            page.locator('#code2').click()
            page.keyboard.press('Control+V')
            page.wait_for_function('() => pendingActivity.length === 1 && !sendingActivity')
            page.locator('#save').click()
            page.wait_for_function('() => !dirty && !pendingSave')
            page.reload()
            page.locator('#examPage').wait_for(state='visible')
            assert page.locator('#code2').input_value() == second
            assert page.evaluate('pendingActivity.length') == 1
            page.unroute('**/api/activity')
            page.evaluate('flushActivity()')
            page.wait_for_function('() => pendingActivity.length === 0 && !sendingActivity')
            teacher.locator('#refresh').click()
            teacher.wait_for_function("() => document.querySelector('#activityRows').textContent.split('Trình duyệt báo dán').length === 3")
            assert teacher.locator('#activityRows tr').filter(has_text='Trình duyệt báo dán').count() == 2
            teacher.locator('#rows tr').get_by_role('button', name='Lịch sử', exact=True).click()
            assert teacher.locator('#activityFilter').input_value() == token
            assert not errors, errors
            print('PASS: unavailable telemetry does not block saving; queued paste survives F5 and delivers once')
            browser.close()
    finally:
        fixture.tearDown()


if __name__ == '__main__':
    main()
