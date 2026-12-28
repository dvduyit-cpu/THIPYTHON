"""Observable submission changes and browser-reported paste events, not AI detection."""
import json
import time
import uuid

LARGE_CHARS = 600
LARGE_LINES = 15


def changed_span(before, after):
    start = 0
    limit = min(len(before), len(after))
    while start < limit and before[start] == after[start]:
        start += 1
    end = 0
    while end < limit - start and before[-1-end] == after[-1-end]:
        end += 1
    inserted = after[start:len(after)-end if end else len(after)]
    removed = before[start:len(before)-end if end else len(before)]
    return {'changed_chars': len(inserted), 'changed_lines': len(inserted.splitlines()),
            'removed_chars': len(removed)}


def insert(connection, token, question, kind, before, after, metadata, event_id=None):
    event_id = event_id or uuid.uuid4().hex
    if connection.execute('SELECT event_id FROM activity_events WHERE event_id=?', (event_id,)).fetchone():
        return False
    connection.execute('''INSERT INTO activity_events
        (event_id,token,question,kind,received_at,metadata,code_before,code_after) VALUES(?,?,?,?,?,?,?,?)''',
        (event_id, token, question, kind, time.time(), json.dumps(metadata, ensure_ascii=False), before, after))
    return True


def record_changes(connection, token, before_row, codes):
    for question, after in enumerate(codes, 1):
        before = before_row['code' + str(question)] or ''
        if before == after:
            continue
        delta = changed_span(before, after)
        if delta['changed_chars'] >= LARGE_CHARS and delta['changed_lines'] >= LARGE_LINES:
            insert(connection, token, question, 'save_change', before, after,
                   dict(delta, flagged=True, source='server',
                        save_gap_seconds=max(0, time.time() - (before_row['updated'] or time.time()))))


def validate_paste(body, code_limit):
    event_id = body.get('event_id')
    question = body.get('question')
    if not isinstance(event_id, str) or len(event_id) != 32 or any(c not in '0123456789abcdef' for c in event_id):
        raise ValueError('Mã sự kiện không hợp lệ.')
    if type(question) is not int or question not in (1, 2):
        raise ValueError('Câu hỏi không hợp lệ.')
    for key in ('code_before', 'code_after'):
        if not isinstance(body.get(key), str) or len(body[key].encode('utf-8')) > code_limit:
            raise ValueError('Mã trong sự kiện vượt giới hạn bài làm.')
    for key in ('pasted_chars', 'pasted_lines'):
        if type(body.get(key)) is not int or not 0 <= body[key] <= code_limit:
            raise ValueError('Thông tin dán mã không hợp lệ.')
    return {'source': 'browser', 'pasted_chars': body['pasted_chars'], 'pasted_lines': body['pasted_lines'],
            'flagged': body['pasted_chars'] >= LARGE_CHARS and body['pasted_lines'] >= LARGE_LINES}


def report(connection, token=None):
    where = ' WHERE e.token=?' if token else ''
    params = (token,) if token else ()
    events = connection.execute('''SELECT e.event_id,e.token,e.question,e.kind,e.received_at,e.metadata,
        a.name,a.mssv,a.exam FROM activity_events e INNER JOIN attempts a ON a.token=e.token'''
        + where + ' ORDER BY e.received_at DESC,e.event_id LIMIT 200', params).fetchall()
    summaries = connection.execute('''SELECT e.token,e.kind,e.metadata FROM activity_events e
        INNER JOIN attempts a ON a.token=e.token''' + where, params).fetchall()
    counts = {}
    for item in summaries:
        count = counts.setdefault(item['token'], {'pastes': 0, 'flags': 0})
        count['pastes'] += item['kind'] == 'paste'
        count['flags'] += bool(json.loads(item['metadata']).get('flagged'))
    return {'events': [dict(e, metadata=json.loads(e['metadata'])) for e in events],
            'counts': counts, 'limit': 200, 'large_chars': LARGE_CHARS, 'large_lines': LARGE_LINES}
