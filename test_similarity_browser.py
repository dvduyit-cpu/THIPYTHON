"""Teacher warning and comparison UI tested on a disposable local database."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / '.test_vendor'))
from playwright.sync_api import sync_playwright
from test_similarity import CODE, SimilarityTests


def main():
    fixture = SimilarityTests()
    fixture.setUp()
    try:
        first = fixture.start('FIRST_STUDENT')
        second = fixture.start('SECOND_STUDENT')
        fixture.save(first, CODE)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='chrome', headless=True)
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(fixture.base + '/teacher')
            page.wait_for_function("() => document.querySelector('#similaritySummary').textContent.includes('Chưa phát hiện')")
            fixture.save(second, CODE)
            page.locator('#refresh').click()
            page.locator('#similarityRows tr').wait_for()
            row = page.locator('#similarityRows tr')
            assert row.count() == 1
            text = row.inner_text()
            assert 'FIRST_STUDENT' in text and 'SECOND_STUDENT' in text and '100.0%' in text
            assert 'ghi nh\u1eadn tr\u01b0\u1edbc' in text
            assert page.locator('#rows .similarity-warning').count() == 2
            row.get_by_role('button').click()
            page.locator('#comparePanel').wait_for(state='visible')
            assert page.locator('#leftCode').text_content() == CODE
            assert page.locator('#rightCode').text_content() == CODE
            assert 'FIRST_STUDENT' in page.locator('#leftVersion').inner_text()
            assert 'SECOND_STUDENT' in page.locator('#rightVersion').inner_text()
            fixture.save(second, 'print("changed now")')
            page.locator('#refresh').click()
            page.wait_for_function("() => document.querySelector('#similarityRows').textContent.includes('Có phiên bản trong lịch sử')")
            page.locator('#similarityRows button').click()
            page.locator('#rightAttempt').click()
            page.locator('#detail').wait_for(state='visible')
            assert page.locator('#dCode1').inner_text() == 'print("changed now")'
            assert page.locator('#rightCode').text_content() == CODE
            assert not errors, errors
            page.locator('#comparePanel').scroll_into_view_if_needed()
            page.screenshot(path='data/similarity-teacher-test.png', full_page=True)
            page.set_viewport_size({'width': 390, 'height': 844})
            assert page.locator('#similarityPanel').is_visible()
            print('PASS: live warnings, before/after order, side-by-side evidence, preserved history, current code detail, mobile layout')
            browser.close()
    finally:
        fixture.tearDown()


if __name__ == '__main__':
    main()
