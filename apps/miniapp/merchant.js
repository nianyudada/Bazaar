const pages = [
  ['home', '首页', '<path d="m3 10 9-7 9 7v10H5V10"/><path d="M9 20v-7h6v7"/>'],
  ['events', '活动', '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/>'],
  ['bookings', '我的报名', '<rect x="5" y="4" width="14" height="17" rx="3"/><path d="M9 9h6m-6 4h6m-6 4h4"/>'],
  ['rights', '我的权益', '<path d="m12 3 8 4v5c0 5-4 8-8 10-4-2-8-5-8-10V7z"/><path d="m8 12 3 3 5-6"/>']
];
const icons = {
  time:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  place:'<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0z"/><circle cx="12" cy="10" r="2"/>',
  people:'<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2m2-15a3 3 0 0 1 0 6m1 3a5 5 0 0 1 3 5"/>'
};
const svg = body => '<svg viewBox="0 0 24 24" aria-hidden="true">'+body+'</svg>';
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const content = document.getElementById('content');
const dialog = document.getElementById('dialog');
let state, page = 'home', detail = null, filter = '全部', merchantId = null, busy = false, toastTimer;
const statuses = {'待审核':'pending','已确认':'approved','待运营处理':'pending','已核销':'redeemed','已取消':'closed','已拒绝':'closed','缺席':'closed','已失效':'closed','已撤销':'closed'};
const activeStatuses = ['待审核','已确认','已核销','缺席'];
const currentMerchant = () => state?.merchants.find(m => m.id === merchantId);
const myBookings = () => (state?.bookings || []).filter(b => b.merchant_id === merchantId);
const contracts = () => (state?.contracts || []).filter(c => c.merchant_id === merchantId).sort((a,b) => b.start.localeCompare(a.start));
const published = () => (state?.events || []).filter(e => e.status === '已发布');
const eventOf = id => state.events.find(e => e.id === id);
const time = value => value ? value.replace('T',' ').slice(0,16) : '—';
const pill = (label, cls='') => '<span class="pill '+cls+'">'+escapeHTML(label)+'</span>';
const statusPill = label => pill(label,statuses[label] || '');
const line = (icon, value) => '<div class="detail-line">'+svg(icons[icon])+'<span>'+escapeHTML(value)+'</span></div>';
const entityMark = kind => '<span class="entity-mark entity-'+kind+'" aria-hidden="true"></span>';
const entityLabel = (kind, label) => entityMark(kind)+label;
const heading = (title, subtitle) => '<div class="pagehead"><h1>'+title+'</h1><p class="sub">'+subtitle+'</p></div>';
const empty = message => '<div class="empty">'+escapeHTML(message)+'</div>';
const button = (label, action, id='', cls='action') => '<button class="'+cls+'" data-action="'+action+'" data-id="'+id+'">'+label+'</button>';
const fact = (label,value) => '<div class="fact"><span>'+label+'</span><b>'+escapeHTML(value)+'</b></div>';
function notify(message) {
  const el = document.getElementById('toast');
  el.textContent = message; el.style.display = 'block';
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.style.display = 'none', 3200);
}
function showDialog(title, body) {
  dialog.innerHTML = '<div class="dialog-head"><h2>'+escapeHTML(title)+'</h2><button class="close" data-action="close" aria-label="关闭">×</button></div>'+body;
  if (!dialog.open) dialog.showModal();
}
function heroArt() {
  return '<svg class="hero-art" viewBox="0 0 180 180" aria-hidden="true"><g fill="#8bd0a6"><path d="M0 146 25 129 25 98 53 83 78 98 78 145 91 145 91 67 121 49 153 67 153 140 180 140 180 180 0 180z"/><path d="m19 99 34-22 32 22-5 6-27-17-29 18zm65-31 37-25 38 25-5 7-33-20-32 20z"/></g><g fill="#276b54"><path d="M35 110h12v14H35zm22 0h12v14H57zm43-32h13v17h-13zm25 0h15v17h-15zm-25 25h13v17h-13zm25 0h15v17h-15zm-7 29h15v24h-15z"/></g><path d="M0 158q42-19 91 2t89-4v24H0z" fill="#5aa87d"/></svg>';
}
function eventCard(e) {
  const existing = myBookings().find(b => b.event_id === e.id && activeStatuses.includes(b.status));
  return '<article class="card"><div class="card-top">'+pill(e.phase,e.phase==='商家报名阶段'?'open':'')+'</div><h3>'+entityLabel('event',escapeHTML(e.title))+'</h3>'+
    line('time',time(e.event_start)+' — '+time(e.event_end))+
    line('place',e.location || e.venue_name || e.community)+(e.community?'<div class="entity-meta">'+entityLabel('area','社区 · '+escapeHTML(e.community))+'</div>':'')+
    '<div class="card-foot"><span class="muted">'+(existing?escapeHTML(existing.status):'截止 '+time(e.signup_end))+'</span>'+
    button('查看详情','detail',e.id,'secondary')+'</div></article>';
}
function homeView() {
  const cs = contracts(), c = cs.find(x => x.start <= new Date().toLocaleDateString('sv-SE') && x.end >= new Date().toLocaleDateString('sv-SE')) || cs[0];
  const upcoming = published().filter(e => ['商家报名阶段','待开放报名','报名结束待开始','活动进行中'].includes(e.phase)).sort((a,b) => a.event_start.localeCompare(b.event_start)).slice(0,3);
  return heading('商家首页',escapeHTML(currentMerchant()?.name || '商家服务'))+
    '<section class="hero">'+heroArt()+'<div class="label">合同可用权益</div><div class="balance">'+(c?.available ?? '—')+'<small>次</small></div>'+
    '<div class="label">'+(c?escapeHTML(c.start+' 至 '+c.end):'暂无合同')+'</div><button class="hero-link" data-page="rights">查看权益流水 →</button></section>'+
    '<div class="summary"><button data-page="bookings"><span class="muted">待审核报名</span><strong>'+myBookings().filter(b=>b.status==='待审核').length+'</strong></button>'+
    '<button data-page="bookings"><span class="muted">已确认报名</span><strong>'+myBookings().filter(b=>b.status==='已确认').length+'</strong></button></div>'+
    '<div class="section-title"><h2>近期活动</h2><button class="text-button" data-page="events">查看全部 →</button></div><div class="stack">'+
    (upcoming.length?upcoming.map(eventCard).join(''):empty('暂无近期活动'))+'</div>';
}
function eventsView() {
  const items = published().filter(e => filter==='全部' || (filter==='可报名'?e.phase==='商家报名阶段':e.phase!=='商家报名阶段')).sort((a,b)=>a.event_start.localeCompare(b.event_start));
  return heading('活动','查看活动安排和报名要求')+
    '<div class="filters">'+['全部','可报名','其他活动'].map(f=>'<button data-filter="'+f+'" class="'+(filter===f?'selected':'')+'">'+f+'</button>').join('')+'</div>'+
    '<div class="stack">'+(items.length?items.map(eventCard).join(''):empty('暂无相关活动'))+'</div>';
}
function detailView(e) {
  if (!e) return empty('活动不存在');
  const count = state.bookings.filter(b=>b.event_id===e.id && activeStatuses.includes(b.status)).length;
  const existing = myBookings().find(b=>b.event_id===e.id && activeStatuses.includes(b.status));
  const canBook = e.phase==='商家报名阶段' && !existing && currentMerchant()?.status==='正常';
  return '<button class="text-button" data-action="back">← 返回</button><div class="pagehead"><h1>'+entityLabel('event',escapeHTML(e.title))+'</h1></div>'+
    '<article class="card"><div class="card-top">'+pill(e.phase,e.phase==='商家报名阶段'?'open':'')+'</div>'+
    line('time',time(e.event_start)+' — '+time(e.event_end))+line('place',e.location || e.venue_name || e.community)+(e.community?'<div class="entity-meta">'+entityLabel('area','社区 · '+escapeHTML(e.community))+'</div>':'')+
    line('people','报名名额 '+count+' / '+e.capacity)+
    '<div class="facts">'+fact('报名开始',time(e.signup_start))+fact('报名截止',time(e.signup_end))+'</div></article>'+
    '<article class="card" style="margin-top:12px"><h2>活动要求</h2><p class="sub" style="margin-top:8px">'+escapeHTML(e.requirement || '暂无补充要求')+'</p></article>'+
    '<div class="dialog-actions">'+(existing?button('查看我的报名','my-bookings','','secondary'):canBook?button('提交报名','book',e.id):'<span class="muted">当前不可报名</span>')+'</div>';
}
function bookingsView() {
  const items = myBookings().filter(b=>filter==='全部' || b.display_status===filter);
  return heading('我的报名','查看审核结果、参与凭证与历史记录')+
    '<div class="filters">'+['全部','待审核','已确认','待运营处理','已核销','已取消','已拒绝','缺席'].map(f=>'<button data-filter="'+f+'" class="'+(filter===f?'selected':'')+'">'+f+'</button>').join('')+'</div>'+
    '<div class="stack">'+(items.length?items.map(b=>'<article class="card"><div class="card-top">'+statusPill(b.display_status)+'</div><h3>'+entityLabel('event',escapeHTML(b.title))+'</h3>'+
      line('time',b.date)+(['已确认','已核销'].includes(b.status)?'<div class="voucher">参与凭证 · LP-'+b.id+'</div>':'')+
      (b.reason?'<p class="sub" style="margin-top:8px">'+escapeHTML(b.reason)+'</p>':'')+
      '<div class="card-foot">'+button('活动详情','detail',b.event_id,'secondary')+
      (['待审核','已确认'].includes(b.status) && ['商家报名阶段','报名结束待开始'].includes(eventOf(b.event_id)?.phase)?button('取消报名','cancel',b.id,'text-button'):'')+'</div></article>').join(''):empty('暂无报名记录'))+'</div>';
}
function rightsView() {
  const m = currentMerchant(), cs = contracts(), ids = cs.map(c=>c.id);
  const ledger = state.ledger.filter(l=>ids.includes(l.contract_id));
  return heading('我的权益','合同资料与权益变动记录')+
    '<article class="card"><h2>'+entityLabel('merchant',escapeHTML(m?.name || '商家'))+'</h2><div class="facts">'+fact('商家类别',m?.category || '—')+fact('签约状态',m?.status || '—')+'</div></article>'+
    '<div class="section-title" style="margin-top:22px"><h2>合同权益</h2></div><div class="stack">'+
    (cs.length?cs.map(c=>'<article class="card"><div class="facts">'+fact('合同周期',c.start+' 至 '+c.end)+fact('合同次数',c.total)+fact('调整次数',c.adjustment)+fact('已预占',c.held)+fact('已使用',c.used)+fact('可用次数',c.available)+'</div></article>').join(''):empty('暂无合同'))+'</div>'+
    '<div class="section-title" style="margin-top:22px"><h2>权益变动记录</h2></div><article class="card">'+
    (ledger.length?ledger.map(l=>'<div class="ledger-row"><div><strong>'+escapeHTML(l.kind)+'</strong><div class="muted">'+escapeHTML(time(l.time))+' · '+escapeHTML(l.reason)+'</div></div><b>余额 '+l.after_value+'</b></div>').join(''):empty('暂无权益流水'))+'</article>'+
    '<article class="card" style="margin-top:18px"><p class="muted">通过页面顶部的统一身份入口切换演示身份。</p><p style="margin-top:12px"><a href="/">返回运营后台 ↗</a></p></article>';
}
function render() {
  if (!state) return;
  document.getElementById('navigation').innerHTML = pages.map(([key,label,icon])=>'<button data-page="'+key+'" class="'+(page===key?'active':'')+'" '+(page===key?'aria-current="page"':'')+'>'+(key==='events'?entityMark('event'):svg(icon))+label+'</button>').join('');
  content.innerHTML = detail!==null ? detailView(eventOf(detail)) : ({home:homeView,events:eventsView,bookings:bookingsView,rights:rightsView}[page])();
}
async function load() {
  const identity = await window.LinjuIdentityReady;
  merchantId = identity.currentRole === 'merchant' ? identity.roles.find(r=>r.key==='merchant')?.businessId : null;
  if (!merchantId) throw new Error('请切换到商家身份');
  const response = await fetch('/api/state');
  if (!response.ok) throw new Error('加载失败，请稍后重试');
  const next = await response.json();
  const signature = s => s && JSON.stringify([s.events,s.bookings,s.contracts,s.ledger,s.merchants]);
  const changed = signature(next)!==signature(state);
  state = next;
  if (!state.merchants.some(m=>m.id===merchantId)) throw new Error('商家身份关联已变化');
  if (changed) render();
}
function navigate(target) {
  page=target; detail=null; filter='全部'; render(); window.scrollTo(0,0);
}
async function submitAction(payload) {
  if (busy) return;
  busy=true;
  try {
    const response=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const result=await response.json();
    if (!response.ok) throw new Error(result.error || '操作失败');
    dialog.close();
    await load();
    navigate('bookings');
    notify(payload.action==='book'?'报名已提交，等待审核':'报名已取消');
  } catch (error) { notify(error.message || '网络异常，请稍后重试'); }
  finally { busy=false; }
}
document.addEventListener('click', event => {
  const el=event.target.closest('[data-page],[data-action],[data-filter]');
  if (!el) return;
  if (el.dataset.page) { navigate(el.dataset.page); return; }
  if (el.dataset.filter) { filter=el.dataset.filter; render(); return; }
  const id=Number(el.dataset.id), action=el.dataset.action;
  if (action==='close') dialog.close();
  if (action==='detail') { detail=id; render(); window.scrollTo(0,0); }
  if (action==='back') { detail=null; render(); }
  if (action==='my-bookings') navigate('bookings');
  if (action==='book') {
    const e=eventOf(id);
    showDialog('确认报名','<p>'+escapeHTML(e?.title)+'</p><p class="sub">以 '+escapeHTML(currentMerchant()?.name)+' 的名义提交，等待运营审核。</p><div class="dialog-actions">'+button('返回','close','','secondary')+button('确认提交','confirm-book',id)+'</div>');
  }
  if (action==='confirm-book') submitAction({action:'book',event_id:id,merchant_id:merchantId,source:'商家报名'});
  if (action==='cancel') {
    showDialog('取消报名','<form id="cancel-form"><label>取消原因<textarea name="reason" required maxlength="200" placeholder="请输入取消原因"></textarea></label><div class="dialog-actions">'+button('返回','close','','secondary')+'<button class="action" type="submit">确认取消</button></div></form>');
    document.getElementById('cancel-form').addEventListener('submit', e=>{
      e.preventDefault(); submitAction({action:'cancel',id,reason:new FormData(e.target).get('reason').trim()});
    });
  }
});
load().catch(()=>{content.innerHTML=empty('无法加载数据，请启动本地服务后刷新页面。');});
setInterval(()=>{if (!busy && !dialog.open && document.visibilityState==='visible') load().catch(()=>{});},10000);
