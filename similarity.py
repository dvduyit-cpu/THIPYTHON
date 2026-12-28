"""Code comparison and server-observed revision history; never executes submissions."""
from collections import defaultdict
from functools import lru_cache
import hashlib
import io
import keyword
import threading
import time
import tokenize
import uuid

THRESHOLD = 90
MIN_TOKENS = 25
_lock = threading.Lock()
_cached_key = None
_cached_result = None


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


@lru_cache(maxsize=1024)
def profile(code):
    tokens, renamed, names, lines = [], [], {}, set()
    ignored = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
               tokenize.DEDENT, tokenize.ENDMARKER, tokenize.ENCODING}
    try:
        for token in tokenize.generate_tokens(io.StringIO(code).readline):
            if token.type in ignored:
                continue
            value = token.string
            tokens.append(value)
            lines.add(token.start[0])
            if token.type == tokenize.NAME and not keyword.iskeyword(value):
                value = names.setdefault(value, 'identifier_' + str(len(names)))
            renamed.append(value)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    if len(tokens) < MIN_TOKENS or len(lines) < 3:
        return None
    # NUL separators preserve token boundaries, including string literals.
    return {
        'normalized_hash': digest('\0'.join(tokens)),
        'renamed_hash': digest('\0'.join(renamed)),
        'shingles': frozenset(tuple(renamed[i:i+5]) for i in range(len(renamed)-4)),
        'length': len(tokens),
    }


def record_versions(connection, token, codes, observed_at=None, baseline=False):
    """Call in the same transaction as an accepted save. First observations are immutable."""
    observed_at = time.time() if observed_at is None else observed_at
    for question, code in enumerate(codes, 1):
        if not code.strip():
            continue
        fingerprint = digest(code)
        existing = connection.execute(
            'SELECT revision_id FROM code_history WHERE token=? AND question=? AND content_hash=?',
            (token, question, fingerprint)).fetchone()
        if existing:
            continue
        analyzed = profile(code)
        connection.execute('''INSERT INTO code_history
            (revision_id,token,question,content_hash,normalized_hash,renamed_hash,eligible,code,first_seen,timing_source)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (uuid.uuid4().hex, token, question, fingerprint,
             analyzed['normalized_hash'] if analyzed else '', analyzed['renamed_hash'] if analyzed else '',
             1 if analyzed else 0, code, observed_at, 'baseline' if baseline else 'observed'))


def find_matches(attempts, revisions, prior_matches=()):
    """Exact/token matches across history; near matches on the currently saved versions."""
    people = {row['token']: row for row in attempts}
    current = {(row['token'], question): digest(row['code' + str(question)] or '')
               for row in attempts for question in (1, 2)}
    revisions = [dict(r) for r in revisions if r['token'] in people]
    matches = {}

    def add(a, b, percentage, method):
        if a['token'] == b['token'] or a['question'] != b['question']:
            return
        a, b = sorted((a, b), key=lambda r: r['token'])
        key = (a['token'], b['token'], a['question'])
        rank = (percentage, {'exact': 3, 'tokens': 2, 'renamed': 1, 'similar': 0}[method],
                -max(a['first_seen'], b['first_seen']))
        if key in matches and matches[key][0] >= rank:
            return

        def participant(revision):
            person = people[revision['token']]
            return {**{k: person[k] for k in ('token', 'mssv', 'name', 'exam')},
                    **{k: revision[k] for k in ('revision_id', 'first_seen', 'timing_source')},
                    'is_current': revision['content_hash'] == current[(revision['token'], revision['question'])]}

        left, right = participant(a), participant(b)
        known = a['timing_source'] == b['timing_source'] == 'observed' and a['first_seen'] != b['first_seen']
        if known and left['first_seen'] > right['first_seen']:
            left, right = right, left
        matches[key] = (rank, {'question': a['question'], 'similarity': round(percentage, 1),
                              'method': method, 'left': left, 'right': right, 'order_known': known})

    by_id = {r['revision_id']: r for r in revisions}
    for prior in prior_matches:
        a, b = by_id.get(prior['left_revision']), by_id.get(prior['right_revision'])
        if a and b:
            add(a, b, prior['similarity'], 'similar')

    for field, method in [('content_hash', 'exact'), ('normalized_hash', 'tokens'), ('renamed_hash', 'renamed')]:
        groups = defaultdict(dict)
        for revision in revisions:
            if not revision[field]:
                continue
            group = groups[(revision['question'], revision[field])]
            old = group.get(revision['token'])
            if old is None or revision['first_seen'] < old['first_seen']:
                group[revision['token']] = revision
        for group in groups.values():
            members = list(group.values())
            for index, a in enumerate(members):
                for b in members[index+1:]:
                    add(a, b, 100, method)

    latest = {(r['token'], r['question']): r for r in revisions
              if r['content_hash'] == current[(r['token'], r['question'])]}
    for question in (1, 2):
        members = [(row, profile(people[row['token']]['code' + str(question)]))
                   for (token, q), row in latest.items() if q == question]
        for index, (a, pa) in enumerate(members):
            if not pa:
                continue
            for b, pb in members[index+1:]:
                if not pb or min(pa['length'], pb['length']) / max(pa['length'], pb['length']) < 0.8:
                    continue
                overlap = len(pa['shingles'] & pb['shingles'])
                score = 200 * overlap / (len(pa['shingles']) + len(pb['shingles']))
                if score >= THRESHOLD:
                    add(a, b, score, 'similar')
    result = [item for rank, item in matches.values()]
    result.sort(key=lambda item: (-item['similarity'], item['question'], item['left']['mssv'], item['right']['mssv']))
    return result


def report(connection, attempts):
    global _cached_key, _cached_result
    revisions = connection.execute('''SELECT h.revision_id,h.token,h.question,h.content_hash,
        h.normalized_hash,h.renamed_hash,h.first_seen,h.timing_source
        FROM code_history h INNER JOIN attempts a ON a.token=h.token WHERE h.eligible=1
        ORDER BY h.first_seen,h.revision_id''').fetchall()
    prior = connection.execute('SELECT * FROM similarity_alerts ORDER BY left_token,right_token,question').fetchall()
    key = (tuple((r['token'], r['code1'], r['code2']) for r in attempts),
           tuple(r['revision_id'] for r in revisions),
           tuple((p['left_revision'],p['right_revision'],p['similarity']) for p in prior))
    with _lock:
        if key != _cached_key:
            _cached_result = find_matches(attempts, revisions, prior)
            existing = {(p['left_token'],p['right_token'],p['question']):p for p in prior}
            for match in _cached_result:
                if match['method'] != 'similar':
                    continue
                a, b = sorted((match['left'],match['right']), key=lambda p:p['token'])
                pair = (a['token'],b['token'],match['question'])
                old = existing.get(pair)
                if old and old['similarity'] >= match['similarity']:
                    continue
                if old:
                    connection.execute('''UPDATE similarity_alerts SET left_revision=?,right_revision=?,similarity=?
                        WHERE left_token=? AND right_token=? AND question=?''',
                        (a['revision_id'],b['revision_id'],match['similarity'],*pair))
                else:
                    connection.execute('''INSERT INTO similarity_alerts
                        (left_token,right_token,question,left_revision,right_revision,similarity) VALUES(?,?,?,?,?,?)''',
                        (*pair,a['revision_id'],b['revision_id'],match['similarity']))
            _cached_key = key
        return {'matches': _cached_result, 'threshold': THRESHOLD, 'minimum_tokens': MIN_TOKENS}
