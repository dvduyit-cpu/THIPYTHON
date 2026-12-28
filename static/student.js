const $ = id => document.getElementById(id);
const fields = ['code1', 'code2', 'json_data'];
const storage = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); return true; } catch { return false; } },
  remove(key) { try { localStorage.removeItem(key); } catch {} }
};
let token = storage.get('py_exam_token') || '', session = null;
let deadline = 0, delta = 0, dirty = false, locked = false, initialized = false;
let pendingSave = null, checking = false, submitting = false, lastPreview = null;
let previewSource = null, cooldownUntil = 0;
let pendingActivity = [], activityToken = '', sendingActivity = false;
function restoreActivity() {
  if (activityToken === token) return;
  activityToken = token;
  try { pendingActivity = JSON.parse(storage.get('activity_' + token) || '[]'); }
  catch { pendingActivity = []; }
  if (!Array.isArray(pendingActivity)) pendingActivity = [];
  pendingActivity = pendingActivity.slice(0, 10);
}
function persistActivity() {
  if (pendingActivity.length) storage.set('activity_' + activityToken, JSON.stringify(pendingActivity));
  else storage.remove('activity_' + activityToken);
}
async function flushActivity() {
  if (!token || sendingActivity || !navigator.onLine) return;
  restoreActivity();
  if (!pendingActivity.length) return;
  sendingActivity = true;
  const owner = token;
  try {
    while (pendingActivity.length && owner === token) {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 5000);
      let response;
      try {
        response = await fetch('/api/activity', {method: 'POST', signal: controller.signal,
          headers: {'Content-Type': 'application/json', 'X-Exam-Token': owner},
          body: JSON.stringify(pendingActivity[0])});
      } finally { clearTimeout(timeout); }
      if (!response.ok && ![400, 409, 413].includes(response.status)) break;
      pendingActivity.shift(); persistActivity();
    }
  } catch {} // Submission saving runs independently when event delivery is unavailable.
  finally { sendingActivity = false; }
}
for (const [index, id] of fields.slice(0, 2).entries()) {
  $(id).addEventListener('paste', event => {
    if (!session || locked || !event.clipboardData) return;
    const before = $(id).value;
    const pasted = event.clipboardData.getData('text/plain');
    setTimeout(() => {
      const after = $(id).value;
      if (before === after || locked) return;
      restoreActivity();
      if (pendingActivity.length >= 10) return;
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      const eventId = Array.from(bytes, n => n.toString(16).padStart(2, '0')).join('');
      pendingActivity.push({event_id: eventId, question: index + 1,
        pasted_chars: [...pasted].length, pasted_lines: pasted.split(/\r\n|\r|\n/).length,
        code_before: before, code_after: after});
      persistActivity(); flushActivity();
    }, 0);
  });
}
function msg(el, text, kind = '') { el.hidden = false; el.textContent = text; el.className = 'notice ' + kind; }
async function api(path, body) {
  const opts = {headers: {'X-Exam-Token': token}};
  if (body !== undefined) {
    opts.method = 'POST'; opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body);
  }
  const r = await fetch(path, opts);
  const j = await r.json();
  if (!r.ok) throw Error(j.error || 'Lỗi máy chủ');
  return j;
}
function values() { return Object.fromEntries(fields.map(k => [k, $(k).value])); }
function same(a, b) { return fields.every(k => a[k] === b[k]); }
function rememberDraft() {
  if (!token || locked) return;
  if (!storage.set('draft_' + token, JSON.stringify({when: Date.now(), data: values()}))) {
    $('saveState').textContent = 'Không lưu được nháp trên trình duyệt. Hãy bấm Lưu ngay.';
  }
}
function renderExam(blocks) {
  $('examText').replaceChildren();
  for (const b of blocks) {
    if (b.table) {
      const t = document.createElement('table');
      for (let i = 0; i < b.table.length; i++) {
        const tr = document.createElement('tr');
        for (const cell of b.table[i]) { const td = document.createElement(i === 0 ? 'th' : 'td'); td.textContent = cell; tr.append(td); }
        t.append(tr);
      }
      $('examText').append(t);
    } else {
      const p = document.createElement('p'); p.textContent = b.text;
      if (/^Câu [12]\./.test(b.text)) p.className = 'question';
      else if (/^[a-f]\)/.test(b.text)) p.className = 'sub';
      $('examText').append(p);
    }
  }
}
function updatePreviewNotice() {
  if (!lastPreview) return;
  const current = previewSource && fields.slice(0, 2).every(k => previewSource[k] === $(k).value);
  $('previewState').textContent = current
    ? 'Điểm dự kiến của mã đã kiểm tra. Bạn vẫn có thể sửa bài và kiểm tra lại.'
    : 'Mã đã thay đổi hoặc có bản nháp chưa được kiểm tra. Bấm Kiểm tra mã & điểm để cập nhật điểm.';
}
function renderPreview(result, source) {
  lastPreview = result; previewSource = source;
  $('previewPanel').hidden = false;
  $('previewScore').textContent = Number(result.score).toFixed(2) + ' / 10';
  const items = result.items || [];
  $('previewSummary').textContent = items.filter(i => i.passed).length + '/' + items.length + ' tiêu chí đạt · Kiểm tra lúc ' + new Date(result.checked_at * 1000).toLocaleString('vi-VN');
  $('previewRows').replaceChildren();
  for (const question of ['1.', '2.']) {
    const part = items.filter(i => i.id.startsWith(question));
    const earned = part.reduce((n, i) => n + i.earned, 0);
    $(question === '1.' ? 'previewCode1' : 'previewCode2').textContent = 'Câu ' + question[0] + ': ' + earned.toFixed(2) + ' / ' + (question === '1.' ? '4' : '6');
  }
  for (const item of items) {
    const tr = document.createElement('tr');
    for (const text of [item.id + ' · ' + item.label, item.passed ? 'Đạt' : 'Chưa đạt', Number(item.earned).toFixed(2) + ' / ' + item.points]) {
      const td = document.createElement('td'); td.textContent = text; tr.append(td);
    }
    $('previewRows').append(tr);
  }
  updatePreviewNotice();
}
function showExam(d) {
  session = d.session; deadline = session.deadline * 1000;
  delta = deadline - Date.now() - session.remaining * 1000;
  if (session.status !== 'active') { showDone(session); return; }
  if (initialized) {
    if (!checking && d.preview && (!lastPreview || d.preview.checked_at > lastPreview.checked_at)) {
      renderPreview(d.preview, d.preview.matches_current ? {code1: session.code1, code2: session.code2} : null);
    }
    return;
  }
  initialized = true; locked = false;
  $('login').hidden = true; $('done').hidden = true; $('examPage').hidden = false; $('clock').hidden = false;
  renderExam(d.exam.blocks);
  $('studentName').textContent = session.name; $('studentID').textContent = session.mssv; $('examID').textContent = session.exam;
  $('jsonLabel').textContent = 'Tệp ' + d.exam.json_name + ' (nếu có)';
  for (const k of fields) $(k).value = session[k] || '';
  // A remaining draft is an unacknowledged edit, regardless of clock differences.
  try {
    const draft = JSON.parse(storage.get('draft_' + token) || 'null');
    if (draft && draft.data && fields.every(k => typeof draft.data[k] === 'string')) {
      if (!same(draft.data, values())) {
        for (const k of fields) $(k).value = draft.data[k];
        dirty = true;
      } else storage.remove('draft_' + token);
    }
  } catch {}
  $('saveState').textContent = dirty ? 'Đã khôi phục bản nháp · đang chờ lưu lên máy chủ' : 'Đã khôi phục bài lưu trên máy chủ';
  if (d.preview) {
    renderPreview(d.preview, d.preview.matches_current ? {code1: session.code1, code2: session.code2} : null);
    cooldownUntil = d.preview.checked_at * 1000 + 20000;
  }
  tick();
  flushActivity();
}
function showDone(s) {
  locked = true; $('login').hidden = true; $('examPage').hidden = true; $('previewPanel').hidden = true;
  $('clock').hidden = true; $('done').hidden = false;
  $('doneInfo').textContent = s.name + ' · ' + s.mssv + ' · ' + s.exam;
  const score = s.final_score ?? s.score;
  $('resultScore').textContent = score == null ? '—' : Number(score).toFixed(2) + ' / 10';
  $('resultStatus').textContent = ({queued: 'Đang chờ máy giảng viên chấm điểm.', grading: 'Đang kiểm thử bài làm.', graded: 'Điểm kiểm thử đã có.', error: 'Bài đã lưu. Máy chấm cần được giảng viên kiểm tra.'})[s.status] || 'Bài đã được lưu.';
  if (s.status === 'graded' || s.status === 'error') storage.remove('draft_' + token);
}
async function refresh(initial = false) {
  try { showExam(await api('/api/session')); }
  catch (e) { if (initial) msg($('loginMsg'), e.message + ' · Bản nháp vẫn được giữ trên trình duyệt.', 'error'); }
}
function tick() {
  if (!session || locked) return;
  const sec = Math.max(0, Math.ceil((deadline - Date.now() - delta) / 1000));
  $('clock').textContent = String(Math.floor(sec / 60)).padStart(2, '0') + ':' + String(sec % 60).padStart(2, '0');
  $('clock').classList.toggle('urgent', sec <= 300);
  const wait = Math.max(0, Math.ceil((cooldownUntil - Date.now()) / 1000));
  $('check').disabled = checking || submitting || wait > 0;
  $('check').textContent = checking ? 'Đang chấm điểm...' : wait ? 'Kiểm tra lại sau ' + wait + ' giây' : 'Kiểm tra mã & điểm';
  if (sec === 0) {
    locked = true;
    for (const k of [...fields, 'save', 'check', 'submit']) $(k).disabled = true;
    msg($('examMsg'), 'Hết giờ. Máy chủ đang ghi nhận bản lưu gần nhất.'); refresh();
  }
}
async function save(force = false) {
  if (pendingSave) { const ok = await pendingSave; if (ok && force && dirty) return save(true); return ok; }
  if (!session || locked) return false;
  if ((!force && (checking || submitting)) || (!dirty && !force)) return true;
  const data = values();
  pendingSave = (async () => {
    try {
      await api('/api/save', data);
      if (same(data, values())) { dirty = false; storage.remove('draft_' + token); }
      $('saveState').textContent = dirty ? 'Có thay đổi mới · đang chờ lưu' : 'Đã lưu ' + new Date().toLocaleTimeString('vi-VN');
      return true;
    } catch (e) {
      $('saveState').textContent = 'Chưa lưu · ' + e.message;
      if (/hết|khóa/i.test(e.message)) refresh();
      return false;
    }
  })();
  try { return await pendingSave; } finally { pendingSave = null; }
}
for (const k of fields) {
  $(k).addEventListener('input', () => {
    dirty = true; $('saveState').textContent = 'Đang chờ lưu...'; rememberDraft(); updatePreviewNotice();
  });
  $(k).addEventListener('keydown', e => {
    if (e.key === 'Tab') { e.preventDefault(); const el = e.target; el.setRangeText('    ', el.selectionStart, el.selectionEnd, 'end'); el.dispatchEvent(new Event('input')); }
  });
}
$('start').addEventListener('submit', async e => {
  e.preventDefault(); if (!confirm('Bắt đầu tính 120 phút ngay bây giờ?')) return;
  $('begin').disabled = true;
  try {
    const j = await api('/api/start', {name: $('name').value, mssv: $('mssv').value, exam: $('exam').value});
    token = j.token;
    if (!storage.set('py_exam_token', token)) msg($('examMsg'), 'Trình duyệt đang chặn lưu phiên. Cho phép lưu dữ liệu trang để khôi phục khi tải lại.', 'error');
    await refresh(true);
  } catch (e) { msg($('loginMsg'), e.message, 'error'); }
  finally { $('begin').disabled = false; }
});
$('save').onclick = () => save(true);
$('check').onclick = async () => {
  if (locked || checking || submitting || Date.now() < cooldownUntil) return;
  checking = true; $('save').disabled = true; $('submit').disabled = true; tick();
  rememberDraft(); msg($('examMsg'), 'Đang lưu bài và kiểm tra điểm; có thể mất vài chục giây...');
  try {
    if (!await save(true)) throw Error('Chưa gửi được bài lên máy chủ. Bản nháp vẫn được giữ, hãy thử lại khi có mạng.');
    const source = values();
    const result = await api('/api/preview', source);
    cooldownUntil = Date.now() + 20000;
    if (!locked) {
      renderPreview(result, source);
      msg($('examMsg'), 'Đã kiểm tra: ' + Number(result.score).toFixed(2) + '/10. Xem chi tiết từng tiêu chí bên dưới.', 'ok');
      $('previewPanel').scrollIntoView({behavior: 'smooth', block: 'start'});
    }
  } catch (e) { msg($('examMsg'), e.message, 'error'); }
  finally { checking = false; $('save').disabled = locked; $('submit').disabled = locked; tick(); if (dirty && !locked) save(); }
};
$('submit').onclick = async () => {
  if (locked || checking || submitting || !confirm('Nộp bài và khóa bài làm? Bạn không thể chỉnh sửa sau khi nộp.')) return;
  submitting = true; $('submit').disabled = true; $('save').disabled = true; $('check').disabled = true;
  for (const k of fields) $(k).disabled = true;
  rememberDraft();
  try {
    if (pendingSave) await pendingSave;
    await api('/api/submit', values()); dirty = false; locked = true; await refresh();
  } catch (e) {
    msg($('examMsg'), e.message, 'error');
    for (const k of [...fields, 'submit', 'save']) $(k).disabled = locked;
    refresh();
  } finally { submitting = false; tick(); }
};
setInterval(tick, 500);
setInterval(() => save(), 2000);
setInterval(flushActivity, 5000);
setInterval(() => { if (token) refresh(); }, 5000);
window.addEventListener('online', () => { if (token) { refresh(); save(); flushActivity(); } });
document.addEventListener('visibilitychange', () => { if (document.hidden && dirty) { rememberDraft(); save(); } });
window.addEventListener('beforeunload', e => { if (dirty && !locked) { rememberDraft(); e.preventDefault(); e.returnValue = ''; } });
(async () => {
  // Restore the attempt even if fetching the list of exams fails.
  if (token) await refresh(true);
  try {
    for (const e of await api('/api/exams')) {
      const o = document.createElement('option'); o.value = e.id; o.textContent = e.id; $('exam').append(o);
    }
  } catch (e) { if (!initialized) msg($('loginMsg'), e.message, 'error'); }
})();
