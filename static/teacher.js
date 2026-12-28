const $=id=>document.getElementById(id);let rows=[],selected=null,lan='';
let similarityMatches=[],similarityLoading=false;
let activityCounts={},activityLoading=false;
const status={active:'Đang làm',queued:'Chờ chấm',grading:'Đang chấm',graded:'Đã chấm',error:'Cần kiểm tra'};
async function api(path,body){const o={};if(body!==undefined){o.method='POST';o.headers={'Content-Type':'application/json'};o.body=JSON.stringify(body)}const r=await fetch(path,o);let j=await r.json();if(!r.ok)throw Error(j.error);return j}
const fmt=n=>n==null?'—':Number(n).toFixed(2);
function td(tr,val){let c=document.createElement('td');c.textContent=val;tr.append(c);return c}
function previewText(preview) {
  if (!preview) return 'Chưa kiểm tra điểm';
  return fmt(preview.score) + ' / 10 · ' + new Date(preview.checked_at * 1000).toLocaleString('vi-VN') +
    (preview.matches_current ? ' · Khớp mã đang lưu' : ' · Đã sửa mã, cần kiểm tra lại');
}
function render(){
  const s=$('search').value.toLowerCase();$('rows').replaceChildren();
  const list=rows.filter(r=>(r.name+' '+r.mssv).toLowerCase().includes(s));$('empty').hidden=list.length>0;
  for(const r of list){
    const tr=document.createElement('tr');td(tr,r.mssv);td(tr,r.name);td(tr,r.exam);
    const m=Math.max(0,Math.floor(r.remaining/60));td(tr,r.status==='active'?m+' phút':'—');
    const c=td(tr,'');const tag=document.createElement('span');tag.className='status '+r.status;tag.textContent=status[r.status]||r.status;c.append(tag);
    const previewCell=td(tr,'');
    if(r.preview){
      const score=document.createElement('strong');score.textContent=fmt(r.preview.score)+' / 10';
      const when=document.createElement('small');when.textContent=new Date(r.preview.checked_at*1000).toLocaleString('vi-VN');
      const state=document.createElement('small');state.textContent=r.preview.matches_current?'Khớp mã đang lưu':'Đã sửa mã, cần kiểm tra lại';
      previewCell.append(score,document.createElement('br'),when,document.createElement('br'),state);
    }else previewCell.textContent='Chưa kiểm tra điểm';
    td(tr,fmt(r.score));td(tr,fmt(r.final_score??r.score));
    const related=similarityMatches.filter(m=>m.left.token===r.token||m.right.token===r.token);
    const warning=td(tr,related.length?'⚠ '+related.length+' cặp cần đối chiếu':'—');
    if(related.length){warning.className='similarity-warning';warning.title='Xem mục Cảnh báo mã giống nhau bên dưới';}
    const activity=activityCounts[r.token];
    const activityCell=td(tr,activity?(activity.flags?activity.flags+' dấu hiệu · ':'')+activity.pastes+' lần dán':'—');
    if(activity?.flags)activityCell.className='similarity-warning';
    const b=document.createElement('button');b.className='secondary';b.textContent='Chi tiết';b.onclick=()=>detail(r.token);td(tr,'').append(b);$('rows').append(tr);
    const history=document.createElement('button');history.className='secondary';history.textContent='Lịch sử';history.onclick=()=>openActivity(r.token);tr.lastChild.append(document.createElement('br'),history);
  }
}
async function load(){try{const d=await api('/api/teacher/list');rows=d.rows;lan=d.url;$('lan').textContent=lan;$('nTotal').textContent=rows.length;$('nActive').textContent=rows.filter(r=>r.status==='active').length;$('nSubmitted').textContent=rows.filter(r=>r.status!=='active').length;$('nGraded').textContent=rows.filter(r=>r.status==='graded').length;$('connection').textContent='Máy chủ đang hoạt động';render();await Promise.all([loadSimilarities(),loadActivity()])}catch(e){$('connection').textContent='Mất kết nối'}}
function activityDescription(event){
  const meta=event.metadata;
  return event.kind==='paste'?'Trình duyệt báo dán '+meta.pasted_lines+' dòng · '+meta.pasted_chars+' ký tự':
    'Phạm vi thay đổi: '+meta.changed_lines+' dòng · '+meta.changed_chars+' ký tự; thay thế/xóa '+meta.removed_chars+' ký tự';
}
async function loadActivity(){
  if(activityLoading)return;
  activityLoading=true;
  const selected=$('activityFilter').value;
  try{
    const data=await api('/api/teacher/activity'+(selected?'/'+encodeURIComponent(selected):''));
    if($('activityFilter').value!==selected)return;
    activityCounts=selected?{...activityCounts,...data.counts}:data.counts;
    const allFlags=Object.values(activityCounts).reduce((n,c)=>n+c.flags,0);
    $('activityBadge').hidden=!allFlags;$('activityBadge').textContent='⚑ '+allFlags+' dấu hiệu cần xác minh';
    const flags=Object.values(data.counts).reduce((n,c)=>n+c.flags,0);
    const pastes=Object.values(data.counts).reduce((n,c)=>n+c.pastes,0);
    $('activitySummary').textContent=pastes+' lần dán được ghi nhận · '+flags+' thay đổi/lần dán lớn cần đối chiếu. '+(data.events.length?'':'Chưa có sự kiện trong phạm vi này.');
    const filter=$('activityFilter');filter.replaceChildren();
    const all=document.createElement('option');all.value='';all.textContent='Tất cả sinh viên';filter.append(all);
    for(const row of rows){const option=document.createElement('option');option.value=row.token;option.textContent=row.name+' · '+row.mssv;filter.append(option)}
    filter.value=selected;
    $('activityRows').replaceChildren();
    for(const event of data.events){
      const tr=document.createElement('tr');td(tr,personText(event));td(tr,'Câu '+event.question);
      td(tr,activityDescription(event));
      td(tr,new Date(event.received_at*1000).toLocaleString('vi-VN')+'\n'+(event.metadata.source==='server'?'Máy chủ ghi nhận bản lưu':'Trình duyệt báo; chưa xác minh nguồn'));
      const related=similarityMatches.filter(m=>m.left.token===event.token||m.right.token===event.token).length;
      td(tr,(event.metadata.flagged?'Cần giáo viên đối chiếu':'Thao tác đã ghi nhận')+(related?'\nCó thêm '+related+' cặp mã giống nhau':''));
      const button=document.createElement('button');button.className='secondary';button.textContent='Xem trước/sau';button.onclick=()=>viewActivity(event.event_id);td(tr,'').append(button);
      $('activityRows').append(tr);
    }
    render();
  }catch(e){$('activitySummary').textContent='Chưa tải được lịch sử: '+e.message;}
  finally{activityLoading=false;if($('activityFilter').value!==selected)loadActivity();}
}
function openActivity(token){$('activityFilter').value=token;loadActivity();$('activityPanel').scrollIntoView({behavior:'smooth',block:'start'})}
async function viewActivity(id){
  try{
    const event=await api('/api/teacher/activity/event/'+id);
    $('activityComparePanel').hidden=false;
    $('activityCompareTitle').textContent=personText(event)+' · Câu '+event.question;
    $('activityCompareInfo').textContent=activityDescription(event)+' · Máy chủ nhận '+new Date(event.received_at*1000).toLocaleString('vi-VN')+'. '+(event.metadata.source==='server'?'Hai bản mã lấy từ lần lưu trên máy chủ.':'Hai bản mã do trình duyệt gửi để ghi nhận thao tác dán; chưa xác minh nguồn.')+' Không đủ để kết luận dùng AI.';
    $('eventBeforeCode').textContent=event.code_before||'(Trống)';$('eventAfterCode').textContent=event.code_after||'(Trống)';
    $('activityAttempt').onclick=()=>detail(event.token);
    $('activityComparePanel').scrollIntoView({behavior:'smooth',block:'start'});
  }catch(e){alert(e.message);}
}
const matchLabels={exact:'Trùng nguyên mã',tokens:'Trùng token, bỏ chú thích/khoảng trắng',renamed:'Trùng cấu trúc token khi chuẩn hóa tên',similar:'Giống nhiều đoạn token'};
function observedText(version){
  const when=new Date(version.first_seen*1000).toLocaleString('vi-VN',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',fractionalSecondDigits:3});
  return version.timing_source==='baseline'?'Đã có sẵn khi bật theo dõi · '+when:'Máy chủ ghi nhận · '+when;
}
function personText(version){return version.name+' · '+version.mssv+' · '+version.exam;}
async function loadSimilarities(){
  if(similarityLoading)return;
  similarityLoading=true;
  try{
    const data=await api('/api/teacher/similarity');similarityMatches=data.matches;
    $('similarityBadge').hidden=!similarityMatches.length;
    $('similarityBadge').textContent='⚠ '+similarityMatches.length+' cảnh báo mã';
    document.title=(similarityMatches.length?'('+similarityMatches.length+' cảnh báo) ':'')+'Quản lý thi Python';
    $('similaritySummary').textContent=similarityMatches.length?'⚠ '+similarityMatches.length+' cặp mã cần giáo viên đối chiếu':'Chưa phát hiện cặp mã giống nhau đạt ngưỡng cảnh báo.';
    $('similarityRows').replaceChildren();
    for(const match of similarityMatches){
      const tr=document.createElement('tr');
      td(tr,'Câu '+match.question);td(tr,match.similarity.toFixed(1)+'% · '+matchLabels[match.method]);
      td(tr,personText(match.left)+'\n'+observedText(match.left));
      td(tr,personText(match.right)+'\n'+observedText(match.right));
      const chronology=match.order_known?'Cột trái được ghi nhận trước cột phải':'Chưa xác định trước/sau';
      td(tr,chronology+'\n'+(match.left.is_current&&match.right.is_current?'Hai phiên bản đang lưu':'Có phiên bản trong lịch sử'));
      const button=document.createElement('button');button.className='secondary';button.textContent='Đối chiếu mã';button.onclick=()=>compareCodes(match);
      td(tr,'').append(button);$('similarityRows').append(tr);
    }
    render();
  }catch(e){$('similaritySummary').textContent='Chưa tải được cảnh báo: '+e.message;}
  finally{similarityLoading=false;}
}
async function compareCodes(match){
  try{
    const data=await api('/api/teacher/compare/'+match.left.revision_id+'/'+match.right.revision_id);
    $('comparePanel').hidden=false;
    $('compareTitle').textContent='Đối chiếu Câu '+match.question+' · '+match.similarity.toFixed(1)+'% · '+matchLabels[match.method];
    $('compareOrder').textContent=(match.order_known?'Bản bên trái được máy chủ ghi nhận trước bản bên phải.':'Chưa xác định trước/sau: có bản tồn tại trước khi bật theo dõi hoặc thời điểm ghi nhận bằng nhau.')+' Thứ tự ghi nhận không chứng minh ai là người viết gốc hay ai sao chép.';
    for(const side of ['left','right']){
      $(side+'Version').textContent=personText(data[side])+' · '+observedText(data[side]);
      $(side+'Code').textContent=data[side].code;
      const button=$(side+'Attempt');button.onclick=()=>detail(data[side].token);
    }
    $('comparePanel').scrollIntoView({behavior:'smooth',block:'start'});
  }catch(e){alert(e.message);}
}
function showMsg(text,err=false){$('detailMsg').hidden=false;$('detailMsg').textContent=text;$('detailMsg').className='notice '+(err?'error':'ok')}
async function detail(token){try{
  const d=await api('/api/teacher/detail/'+token);selected=token;$('detail').hidden=false;
  $('detailTitle').textContent=d.name+' · '+d.exam;
  $('detailMeta').textContent=d.mssv+' | '+status[d.status]+' | Điểm tự động sau nộp: '+fmt(d.score);
  $('detailPreview').textContent='Điểm dự kiến trước nộp: '+previewText(d.preview);
  $('dCode1').textContent=d.code1||'(Chưa có mã)';$('dCode2').textContent=d.code2||'(Chưa có mã)';$('dJSON').textContent=d.json_data||'(Không nộp JSON)';
  $('final').value=d.final_score??d.score??'';$('note').value=d.note||'';
  $('rubricSource').textContent=d.result?'Kết quả chấm sau khi nộp bài.':d.preview?'Kết quả lần kiểm tra dự kiến gần nhất. '+(d.preview.matches_current?'Khớp mã đang lưu.':'Sinh viên đã sửa mã; các điểm bên dưới thuộc lần kiểm tra trước.'):'Sinh viên chưa kiểm tra điểm. Các tiêu chí chưa có kết quả.';
  $('rubric').replaceChildren();
  for(const item of d.result?.items||d.preview?.items||d.rubric){const tr=document.createElement('tr');td(tr,item.id+(item.review?' *':''));td(tr,item.label);td(tr,(item.earned===undefined?'—':fmt(item.earned))+' / '+fmt(item.points));$('rubric').append(tr)}
  $('confirm').disabled=!['graded','error'].includes(d.status);$('retry').disabled=!['graded','error'].includes(d.status);$('detailMsg').hidden=true;if(d.error)showMsg(d.error,true);$('detail').scrollIntoView({behavior:'smooth'});
}catch(e){alert(e.message)}}
$('search').oninput=render;$('refresh').onclick=load;$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(lan);$('copy').textContent='Đã sao chép';setTimeout(()=>$('copy').textContent='Sao chép địa chỉ',2000)}catch{prompt('Sao chép địa chỉ:',lan)}};$('close').onclick=()=>{$('detail').hidden=true;selected=null};
$('confirm').onclick=async()=>{if($('final').value==='')return showMsg('Nhập điểm xác nhận.',true);try{await api('/api/teacher/final',{token:selected,score:Number($('final').value),note:$('note').value});showMsg('Đã lưu điểm xác nhận.');load()}catch(e){showMsg(e.message,true)}};
$('retry').onclick=async()=>{try{await api('/api/teacher/retry',{token:selected});showMsg('Đã đưa bài vào hàng chờ chấm lại.');$('retry').disabled=true;load()}catch(e){showMsg(e.message,true)}};
$('closeCompare').onclick=()=>{$('comparePanel').hidden=true};
$('similarityBadge').onclick=()=>{$('similarityPanel').scrollIntoView({behavior:'smooth',block:'start'})};
$('activityBadge').onclick=()=>{$('activityPanel').scrollIntoView({behavior:'smooth',block:'start'})};
$('activityFilter').onchange=loadActivity;
$('closeActivityCompare').onclick=()=>{$('activityComparePanel').hidden=true};
load();setInterval(load,4000);
