const content = document.getElementById('content');
const nav = document.getElementById('nav');
const icons = {
  home: '<path d="m3 10 9-7 9 7v11H5V10"/><path d="M9 21v-8h6v8"/>',
  events: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v5m10-5v5M3 11h18"/>',
  me: '<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
  time: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  place: '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0z"/><circle cx="12" cy="10" r="2"/>',
  shop: '<path d="M4 10v11h16V10M3 9l2-6h14l2 6c0 4-5 4-5 0 0 4-4 4-4 0 0 4-4 4-4 0 0 4-5 4-5 0zM9 21v-7h6v7"/>',
  search: '<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>'
};
const svg = key => '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">' + icons[key] + '</svg>';
const entityMark = kind => '<span class="entity-mark entity-'+kind+'" aria-hidden="true"></span>';
const entityLabel = (kind, label) => entityMark(kind)+label;
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state, filter = '全部', area = '', query = '';
let detailOrigin = 'events';
let recent = [];
try { recent = JSON.parse(localStorage.getItem('linju-resident-recent') || '[]'); } catch {}
if (!Array.isArray(recent)) recent = [];
const visible = () => (state?.events || []).filter(e => e.status === '已发布');
const ordered = items => [...items].sort((a,b) => (a.event_start || a.date || '').localeCompare(b.event_start || b.date || ''));
const upcoming = () => ordered(visible().filter(e => e.phase !== '活动结束'));
const time = s => s ? s.replace('T',' ').slice(0,16) : '时间待补充';
const place = e => e.location || e.venue_name || e.community || '地点待补充';
const phase = e => ({'活动进行中':'进行中','活动结束':'已结束','待开放报名':'即将举办','商家报名阶段':'即将举办','报名结束待开始':'即将举办'}[e.phase] || '已发布');
function participants(e) {
  const ids = new Set((state.bookings || []).filter(b => b.event_id === e.id && ['已确认','已核销'].includes(b.status)).map(b => b.merchant_id));
  return (state.merchants || []).filter(m => ids.has(m.id)).map(m => m.name).join('、') || '暂无已确认商家';
}
const meta = (icon, label) => '<div class="meta">' + svg(icon) + '<span>' + esc(label) + '</span></div>';
const empty = message => '<p class="empty">' + esc(message) + '</p>';
function card(e) {
  return '<button class="event" data-detail="' + e.id + '"><div class="card-top"><span class="tag">' + phase(e) +
    '</span><span class="arrow" aria-hidden="true">›</span></div><h3>' + entityLabel('event',esc(e.title)) + '</h3>' +
    meta('time', time(e.event_start) + ' 至 ' + time(e.event_end)) + meta('place', place(e)) + (e.community ? '<div class="entity-meta">'+entityLabel('area','社区 · '+esc(e.community))+'</div>' : '') +
    '<div class="merchant">' + entityMark('merchant') + '<span><b>参与商家</b> · ' + esc(participants(e)) + '</span></div></button>';
}
const cards = items => items.length ? '<div class="cards">' + items.map(card).join('') + '</div>' : empty('暂无相关活动');
function art() {
  return '<svg class="hero-art" viewBox="0 0 420 100" preserveAspectRatio="xMidYMax slice" aria-hidden="true">' +
    '<circle cx="350" cy="21" r="15" fill="#f5d38b"/><path d="M0 73 Q60 46 122 73 T250 69 T420 65 V100 H0Z" fill="#aac69e"/>' +
    '<g fill="#f4dfb1" stroke="#6b906d" stroke-width="1.5"><path d="M36 51 65 33 96 51V88H36Z"/><path d="M139 44 169 24 200 44V90H139Z"/><path d="M263 54 289 37 316 54V91H263Z"/></g>' +
    '<g fill="#b77e56"><path d="m30 52 35-24 37 24-5 5-32-21-30 21zM133 45l36-26 37 26-5 5-32-23-31 23zM257 54l32-22 33 22-5 5-28-19-27 19z"/></g>' +
    '<g fill="#62866e"><path d="M45 60h12v13H45zm27 0h12v13H72zm-16 16h15v15H56zm94-25h13v15h-13zm25 0h13v15h-13zm-12 20h14v22h-14zm109-9h12v13h-12zm24 0h11v13h-11z"/></g>' +
    '<g fill="#598564"><ellipse cx="17" cy="60" rx="10" ry="18"/><ellipse cx="118" cy="53" rx="12" ry="22"/><ellipse cx="232" cy="59" rx="12" ry="22"/><ellipse cx="375" cy="54" rx="15" ry="25"/><path d="M14 60h5v36h-5zm101-7h5v41h-5zm115 6h5v39h-5zm142-5h6v43h-6z"/></g>' +
    '<path d="M0 88 Q65 74 128 88 T258 87 T420 80 V100 H0Z" fill="#83a77e"/></svg>';
}
function home() {
  return '<section class="hero"><div class="eyebrow">邻聚 · 社区活动</div><h1>家门口的公益活动</h1><p>看看身边有哪些活动正在发生</p>' + art() + '</section>' +
    '<div class="section-head"><h2>近期活动</h2><button class="text-link" data-page="events">查看全部 →</button></div>' + cards(upcoming().slice(0,4));
}
function results() {
  const items = ordered(visible()).filter(e =>
    (filter === '全部' || (filter === '近期' ? e.phase !== '活动结束' : e.phase === '活动结束')) &&
    (!area || String(e.area_id) === area) &&
    [e.title, place(e), e.community, e.street, participants(e)].join(' ').toLowerCase().includes(query.toLowerCase()));
  return cards(items);
}
function events() {
  const areas = (state.areas || []).filter(a => visible().some(e => e.area_id === a.id));
  return '<div class="page-title"><h1>活动列表</h1><p class="muted">按时间和区域浏览社区活动</p></div>' +
    '<label class="search">' + svg('search') + '<input id="search" type="search" placeholder="搜索活动、地点或商家" value="' + esc(query) + '" aria-label="搜索活动"></label>' +
    '<div class="filters">' + ['全部','近期','已结束'].map(f => '<button class="chip ' + (filter === f ? 'active' : '') + '" data-filter="' + f + '" aria-pressed="' + (filter === f) + '">' + f + '</button>').join('') + '</div>' +
    '<select id="area" class="chip" aria-label="筛选社区"><option value="">全部社区</option>' +
    areas.map(a => '<option value="' + a.id + '" ' + (String(a.id) === area ? 'selected' : '') + '>' + esc([a.street,a.community].filter(Boolean).join(' · ')) + '</option>').join('') +
    '</select><div class="section-head"><h2>活动</h2></div><div id="results">' + results() + '</div>';
}
function detail(id) {
  const e = visible().find(x => String(x.id) === id);
  const back = '<button class="text-link back" data-back>← 返回上一页</button>';
  if (!e) return back + empty('活动已取消或暂不可查看');
  return back + '<div class="page-title"><span class="tag">' + phase(e) + '</span><h1>' + entityLabel('event',esc(e.title)) + '</h1></div>' +
    '<section class="panel"><h2>活动安排</h2>' + meta('time', time(e.event_start) + ' 至 ' + time(e.event_end)) +
    meta('place', place(e)) + (e.community ? '<div class="entity-meta">'+entityLabel('area','社区 · '+esc(e.community))+'</div>' : '') + '<p class="muted">' + esc([e.street,e.community].filter(Boolean).join(' · ')) + '</p></section>' +
    '<section class="panel"><h2>' + entityLabel('merchant','参与商家') + '</h2>' + meta('shop', participants(e)) + '</section>' +
    '<section class="panel"><h2>活动说明</h2><p>' + esc(e.requirement || '暂无补充说明') + '</p></section>';
}
function me() {
  const items = recent.map(id => visible().find(e => e.id === id)).filter(Boolean);
  return '<div class="page-title"><h1>我的</h1></div><section class="panel"><div class="profile-mark">' + svg('me') +
    '</div><h2>居民浏览</h2><p class="muted">本地模拟入口，无需登录。浏览记录仅保存在当前浏览器。</p></section>' +
    '<div class="section-head"><h2>最近浏览</h2>' + (items.length ? '<button class="text-link" data-clear>清除记录</button>' : '') +
    '</div>' + (items.length ? cards(items) : empty('还没有浏览记录，去活动页看看吧')) +
    '<div class="section-head"><button class="text-link" data-page="events">浏览活动 →</button></div>';
}
function render() {
  if (!state) return;
  const route = location.hash.slice(1) || 'home';
  const isDetail = /^activity\/\d+$/.test(route);
  const page = isDetail ? 'events' : ['home','events','me'].includes(route) ? route : 'home';
  nav.innerHTML = [['home','首页'],['events','活动'],['me','我的']].map(([key,label]) =>
    '<button data-page="' + key + '" class="' + (page === key ? 'active' : '') + '" ' + (page === key ? 'aria-current="page"' : '') + '>' + (key === 'events' ? entityMark('event') : svg(key)) + label + '</button>').join('');
  content.innerHTML = isDetail ? detail(route.split('/')[1]) : ({home,events,me}[page])();
}
function saveRecent() {
  try { localStorage.setItem('linju-resident-recent', JSON.stringify(recent)); } catch {}
}
document.addEventListener('click', ev => {
  const b = ev.target.closest('button');
  if (!b) return;
  if (b.dataset.page) {
    const dest = b.dataset.page;
    if (location.hash === '#' + dest) { render(); window.scrollTo(0,0); } else location.hash = dest;
  } else if (b.dataset.detail) {
    const id = Number(b.dataset.detail);
    const route = location.hash.slice(1) || 'home';
    if (['home','events','me'].includes(route)) detailOrigin = route;
    recent = [id, ...recent.filter(x => x !== id)].slice(0,20);
    saveRecent();
    location.hash = 'activity/' + id;
  } else if (b.hasAttribute('data-back')) {
    location.hash = detailOrigin;
  } else if (b.dataset.filter) {
    filter = b.dataset.filter; render();
  } else if (b.hasAttribute('data-clear')) {
    recent = []; saveRecent(); render();
  }
});
document.addEventListener('input', ev => {
  if (ev.target.id === 'search') { query = ev.target.value; document.getElementById('results').innerHTML = results(); }
});
document.addEventListener('change', ev => {
  if (ev.target.id === 'area') { area = ev.target.value; document.getElementById('results').innerHTML = results(); }
});
window.addEventListener('hashchange', () => { render(); window.scrollTo(0,0); });
async function load() {
  try {
    const response = await fetch('/api/state', {cache:'no-store'});
    if (!response.ok) throw new Error('load');
    state = await response.json();
    render();
  } catch {
    if (!state) {
      content.innerHTML = '<p class="empty">活动加载失败，请检查本地服务后重试。</p><button class="text-link" id="retry">重新加载</button>';
      document.getElementById('retry').onclick = load;
    }
  }
}
load();
window.addEventListener('focus', load);
