const names=['运营看板','活动管理','商家管理',null,null,null,'社区管理','人员管理','用户管理'];
const visiblePages=[0,1,2,6,7,8];
const navIcons=[
 '<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="14" y="3" width="7" height="8" rx="2"/><rect x="3" y="14" width="8" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
 '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/>',
 '<path d="M4 10v11h16V10M3 9l2-6h14l2 6c0 4-5 4-5 0 0 4-4 4-4 0 0 4-4 4-4 0 0 4-5 4-5 0zM9 21v-7h6v7"/>',
 '', '',
 '<path d="m12 3 8 4v5c0 5-4 8-8 10-4-2-8-5-8-10V7z"/><path d="m8 12 3 3 5-6"/>',
 '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0z"/><circle cx="12" cy="10" r="2"/>'
];
const entityMark=kind=>['event','area','merchant'].includes(kind)?'<span class="entity-mark entity-'+kind+'" aria-hidden="true"></span>':'';
const entityLabel=(kind,label)=>entityMark(kind)+label;
const navIcon=i=>({1:entityMark('event'),2:entityMark('merchant'),6:entityMark('area'),7:'<svg class="nav-icon" viewBox="0 0 24 24"><circle cx="9" cy="8" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3m2-16a3 3 0 0 1 0 6m1 3a5 5 0 0 1 3 5v2"/></svg>',8:'<svg class="nav-icon" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/></svg>'}[i]||'<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true">'+navIcons[i]+'</svg>');
function productList(m){if(Array.isArray(m?.products))return m.products;try{return JSON.parse(m?.products||'[]')}catch{return []}}
function productTags(m){let tags=productList(m);return tags.length?'<span class="product-tags">'+tags.map(t=>'<span>'+esc(t)+'</span>').join('')+'</span>':'—'}
let S, page=0, query='', filter='', start='', end='', areaFilter='', activityScope='', activeEventId=null, detailTab='info'; let merchantSection='profile', merchantFilter='';
const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const today=()=>{let d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
const offset=n=>{let d=new Date();d.setDate(d.getDate()+n);return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
const localTime=(days,hour=9)=>offset(days)+'T'+String(hour).padStart(2,'0')+':00';
const venueLabel=v=>[v.district,v.street,v.name].filter(Boolean).join(' / ');
const badge=s=>'<span class="badge '+(['已确认','正常','已发布','活动进行中'].includes(s)?'good':['待审核','待运营处理','商家报名阶段','报名结束待开始'].includes(s)?'wait':['已核销'].includes(s)?'done':['已取消','已拒绝','缺席','暂停'].includes(s)?'bad':'')+'">'+esc(s)+'</span>';
const btn=(label,code,cls='')=>'<button class="btn '+cls+'" onclick="'+code+'">'+label+'</button>';
const link=(label,code)=>'<button class="link" onclick="'+code+'">'+label+'</button>';
const table=(heads,rows)=>'<div class="tablewrap"><table><thead><tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+(rows.length?rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join(''):'<tr><td colspan="'+heads.length+'" class="empty">暂无相关记录</td></tr>')+'</tbody></table></div>';
const confirmed=id=>S.bookings.filter(b=>b.event_id===id&&['待审核','已确认','已核销','缺席'].includes(b.status)).length;
const merchant=id=>S.merchants.find(m=>m.id===id)?.name||'';
const area=id=>S.areas.find(a=>a.id===id);
function mapTargets(scope='dashboard',id){
 const target=(kind,r)=>{
  const a=kind==='venue'?area(r.area_id):r;
  const city=a?.city||'上海市', district=r.district||a?.district||'', street=r.street||a?.street||'';
  const evidence=(S.region_verifications||[]).find(v=>v.entity===kind&&v.entity_id===r.id&&v.field==='estate_address');
  const name=kind==='venue'?r.name:r.community;
  return {key:kind+':'+r.id,label:name+(kind==='venue'?' · 小区':' · 社区'),city,
   mapName:kind==='venue'&&evidence?name:null,estateAddress:evidence?.value,
   query:evidence?.value.startsWith(city)?evidence.value:[city,district,street==='未注明街道'?'':street,evidence?.value||name].filter(Boolean).join(' '),
   hint:evidence?'按已记录的小区地址搜索，位置以高德结果为准':'按名称和区域搜索，结果需核对'};
 };
 const office=a=>{
  const v=(S.region_verifications||[]).find(x=>x.entity==='area'&&x.entity_id===a.id&&x.field==='office_address');
  return v?{key:'office:'+a.id,label:a.community+' · 居委办公点',city:a.city||'上海市',
   query:[a.city,a.district,v.value].filter(Boolean).join(' '),hint:'居委办公点，不能代表小区门牌'}:null;
 };
 if(scope==='area'){
  const a=area(id);if(!a)return [];
  return [...S.venues.filter(v=>v.area_id===id).map(v=>target('venue',v)),target('area',a),office(a)].filter(Boolean);
 }
 if(scope==='venue'){
  const v=S.venues.find(x=>x.id===id);if(!v)return [];
  const a=area(v.area_id);return [target('venue',v),a&&office(a)].filter(Boolean);
 }
 const counts=new Map();
 for(const e of S.events){if(e.status==='已发布'&&e.phase!=='已取消'){let key=e.venue_id?'venue:'+e.venue_id:'area:'+e.area_id;counts.set(key,(counts.get(key)||0)+1)}}
 return [...S.venues.map(v=>target('venue',v)),...S.areas.map(a=>target('area',a))]
  .sort((a,b)=>(counts.get(b.key)||0)-(counts.get(a.key)||0));
}
function mapUrls(t){
 const search=new URLSearchParams({keyword:t.query,city:t.city,view:'map'});
 // Amap's embedded search requires a center. This is a city search center,
 // never a claimed location for the selected community.
 const embed=new URLSearchParams({keyword:t.query,city:t.city,lng:'121.4737',lat:'31.2304',platform:'pc'});
 return {external:'https://uri.amap.com/search?'+search,
  embed:/^上海市?$/.test(t.city)?'https://www.amap.com/ssr/embed/search?'+embed:null};
}
function mapPanel(scope='dashboard',id){
 if(scope==='dashboard'){
  setTimeout(initCommunityOverview,0);
  return `<section class="geo-panel card">
   <div class="geo-head"><h3>社区活动地图</h3><p>滚轮缩放 · 拖拽平移</p></div>
   <div class="estate-layout">
    <div id="community-overview-map" class="geo-frame" aria-label="社区活动地图"></div>
    <aside class="estate-side"><strong>小区点位</strong>
     <div id="estate-filters" role="group" aria-label="按活动状态筛选"></div>
     <div id="community-map-list"></div>
    </aside>
   </div><div id="community-map-status" role="status"></div><div id="tile-warning" role="status"></div>
  </section>`;
 }
 const targets=mapTargets(scope,id);if(!targets.length)return '';
 const t=targets[0], urls=mapUrls(t), key=scope+(id==null?'':'-'+id);
 setTimeout(()=>{const panel=document.querySelector('[data-map="'+key+'"]');if(panel)renderDetailMap(panel,t)},0);
 return '<section class="geo-panel '+(scope==='dashboard'?'card':'')+'" data-map="'+key+'">'+
  '<div class="geo-head"><div><h3>'+(scope==='dashboard'?'社区地图':'位置地图')+'</h3><p>高德地图搜索定位</p></div>'+
  '<a class="btn geo-external" href="'+esc(urls.external)+'" target="_blank" rel="noopener">高德打开 ↗</a></div>'+
  (targets.length>1?'<label class="geo-select">选择小区或社区 <select onchange="changeMap(this,\''+scope+'\','+(id??'null')+')">'+targets.map(x=>'<option value="'+esc(x.key)+'">'+esc(x.label)+'</option>').join('')+'</select></label>':'')+
  '<p class="geo-hint">'+esc(t.hint)+'</p>'+
  '<div class="geo-frame detail-map"></div><p class="geo-unavailable" role="status"></p></section>';
}
function changeMap(select,scope,id){
 const t=mapTargets(scope,id).find(x=>x.key===select.value);if(!t)return;
 const panel=select.closest('.geo-panel'),urls=mapUrls(t);
 panel.querySelector('.geo-external').href=urls.external;
 panel.querySelector('.geo-hint').textContent=t.hint;
 renderDetailMap(panel,t);
}
async function renderDetailMap(panel,target){
 const box=panel.querySelector('.detail-map'),message=panel.querySelector('.geo-unavailable');
 if(!box||!message)return;
 if(box.communityMap){box.communityMap.remove();box.communityMap=null}
 const token={};box.mapRequest=token;
 box.hidden=true;message.textContent='正在读取本地坐标…';
 try{
  const points=await getMapPoints();
  if(!box.isConnected||box.mapRequest!==token)return;
  const point=target.mapName&&findMapPoint({name:target.mapName,estateAddress:target.estateAddress},points);
  if(!point){message.textContent='暂无该地址的本地坐标，可使用高德搜索。';return}
  box.hidden=false;message.textContent=point.note||'本地位置';
  const {map}=createCommunityMap(box);box.communityMap=map;
  map.setView([point.lat,point.lng],15);
  L.marker([point.lat,point.lng],{icon:communityIcon('无活动')}).addTo(map);
 }catch{message.textContent='地图加载失败，请检查本地资源。'}
}
function confirmedMapPlaces(state){
 return (state.region_verifications||[]).filter(v=>v.entity==='venue'&&v.field==='estate_address'&&v.value)
  .flatMap(v=>{
   const venue=state.venues.find(x=>x.id===v.entity_id);
   if(!venue)return [];
   const area=state.areas.find(x=>x.id===venue.area_id);
   const events=state.events.filter(e=>e.venue_id===venue.id&&e.status==='已发布'&&
    ['活动进行中','商家报名阶段','报名结束待开始','待开放报名'].includes(e.phase));
   const phase=['活动进行中','商家报名阶段','报名结束待开始','待开放报名'].find(p=>events.some(e=>e.phase===p));
   const status=phase==='活动进行中'?'进行中':phase==='商家报名阶段'?'报名中':phase?'待开始':'无活动';
   return [{id:venue.id,name:venue.name,estateAddress:v.value,address:v.value.startsWith('上海市')?v.value:[area?.city,venue.district,v.value].filter(Boolean).join(''),
    district:venue.district,events,status}];
  });
}
const validMapPoint=p=>p&&Number.isFinite(p.lat)&&Number.isFinite(p.lng)&&
 p.lat>=-85&&p.lat<=85&&p.lng>=-180&&p.lng<=180;
function findMapPoint(place,points){
 return points.find(p=>p.name===place.name&&p.address===place.estateAddress&&validMapPoint(p));
}
let mapPointsPromise;
function getMapPoints(){
 if(!mapPointsPromise)mapPointsPromise=fetch('/map-locations.json').then(r=>{
  if(!r.ok)throw Error('坐标文件加载失败');return r.json();
 }).catch(e=>{mapPointsPromise=null;throw e});
 return mapPointsPromise;
}
function createCommunityMap(box){
 const map=L.map(box,{scrollWheelZoom:true,dragging:true}).setView([31.2304,121.4737],11);
 const tiles=L.tileLayer('https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}',{
  subdomains:['1','2','3','4'],maxZoom:16,attribution:'地图底图 © 高德地图'
 }).addTo(map);
 return {map,tiles};
}
const mapColors={'进行中':'#16855c','报名中':'#c35b05','待开始':'#2563eb','无活动':'#64748b'};
function communityIcon(status){
 return L.divIcon({className:'community-map-icon',html:'<span class="community-pin" style="background:'+mapColors[status]+'">'+(status==='无活动'?'●':'★')+'</span>',iconSize:[32,32],iconAnchor:[16,16]});
}
let overviewMap;
async function initCommunityOverview(){
 const box=$('community-overview-map'), status=$('community-map-status'), list=$('community-map-list'),
  filters=$('estate-filters'), warning=$('tile-warning');
 if(!box||!S||box.dataset.ready)return;
 box.dataset.ready='1';
 const places=confirmedMapPlaces(S);
 status.textContent='正在读取小区坐标…';
 const points=await getMapPoints().catch(()=>null);
 if(!box.isConnected)return;
 let map,layer;
 if(window.L){
  const view=createCommunityMap(box);
  map=overviewMap=view.map;
  layer=L.layerGroup().addTo(map);
  view.tiles.on('tileerror',()=>{warning.textContent='部分高德底图瓦片加载失败，请检查网络。'});
 }else warning.textContent='地图组件加载失败，仍可查看小区列表。';
 const types=['全部',...Object.keys(mapColors)];
 const matching=type=>places.filter(p=>type==='全部'||p.status===type);
 filters.innerHTML=types.map(type=>`<button type="button" data-type="${type}" style="--dot:${mapColors[type]||'transparent'}">${type} ${matching(type).length}</button>`).join('');
 function show(type){
  for(const button of filters.children)button.setAttribute('aria-pressed',String(button.dataset.type===type));
  layer?.clearLayers();
  const rows=matching(type),bounds=[],markers=new Map();
  list.innerHTML=rows.map(p=>{
   const point=findMapPoint(p,points||[]);
   if(point&&map){
    const pos=[point.lat,point.lng],title=p.name+' · '+p.status;
    bounds.push(pos);
    const marker=L.marker(pos,{icon:communityIcon(p.status),title})
     .bindTooltip(esc(title)).on('click',()=>openRecord('venue',p.id)).addTo(layer);
    markers.set(p.id,marker);
   }
   return `<div class="estate-row">${recordLink('venue',p.id,p.name)}
    <span style="--dot:${mapColors[p.status]}">${p.status}</span>
    <small>${esc(p.address)}</small>
    ${point&&map?'<button class="link" data-locate="'+Number(p.id)+'">定位</button>':point?'':'<small>缺少坐标</small>'}</div>`;
  }).join('')||'<p class="muted">暂无符合条件的小区</p>';
  if(bounds.length)map.fitBounds(bounds,{padding:[36,36],maxZoom:14,animate:false});
  status.textContent='已定位 '+bounds.length+' / '+rows.length+' 个小区'+(points?'':'，坐标文件加载失败');
  list.onclick=e=>{
   const marker=markers.get(Number(e.target.dataset.locate));
   if(marker){map.setView(marker.getLatLng(),15,{animate:false});marker.openTooltip()}
  };
 }
 filters.onclick=e=>{if(e.target.dataset.type)show(e.target.dataset.type)};
 show('全部');
}
let currentRecord=null, recordTrail=[];
const recordLink=(kind,id,label)=>id==null?esc(label||'—'):'<button class="record-link" onclick="openRecord(\''+kind+'\','+Number(id)+')">'+entityLabel(kind,esc(label??('#'+id)))+'</button>';
function openRecord(kind,id){
 if(!Number.isInteger(id))return;
 if(currentRecord&&(currentRecord.kind!==kind||currentRecord.id!==id))recordTrail.push({...currentRecord});
 showRecord(kind,id);
}
function showRecord(kind,id,section='info'){
 if(kind==='event'){eventDetail(id,section);return}
 let collections={merchant:'merchants',area:'areas',venue:'venues',contract:'contracts',booking:'bookings',ledger:'ledger',staff:'staff',user:'users',log:'logs'};
 let r=S[collections[kind]]?.find(x=>x.id===id);if(!r)return;
 currentRecord={kind,id,section:'info'};activeEventId=null;
 const pairs=items=>'<div class="record-facts">'+items.map(([k,v])=>'<div><small>'+esc(k)+'</small><div>'+esc(v??'—')+'</div></div>').join('')+'</div>';
 const events=items=>table(['活动','日期','阶段'],items.map(e=>[recordLink('event',e.id,e.title),esc(e.date),badge(e.phase)]));
 const bookings=items=>table(['报名编号','活动','状态'],items.map(b=>[recordLink('booking',b.id,'#'+b.id),recordLink('event',b.event_id,b.title),badge(b.display_status)]));
 const sources=(entity,key)=>{let rows=(S.region_verifications||[]).filter(v=>v.entity===entity&&v.entity_id===key);return rows.length?'<h3>核验来源</h3>'+rows.map(v=>'<div class="note">'+esc(v.note)+' · '+(v.url?'<a href="'+esc(v.url)+'" target="_blank" rel="noopener">'+esc(v.value)+'</a>':esc(v.value))+'</div>').join(''):''};
 let title='', body='';
 if(kind==='merchant'){
  title=r.name;let bs=S.bookings.filter(b=>b.merchant_id===id);
  body=pairs([['商家编号',id],['类别',r.category],['联系人',r.contact],['状态',r.status]])+'<h3>售卖商品</h3>'+productTags(r)+'<h3>已确认及已核销活动</h3>'+bookings(bs.filter(b=>['已确认','已核销'].includes(b.status)))+'<h3>其他报名记录</h3>'+bookings(bs.filter(b=>!['已确认','已核销'].includes(b.status)))+'<h3>合同权益</h3>'+table(['合同编号','周期','可用次数','操作'],S.contracts.filter(c=>c.merchant_id===id).map(c=>[recordLink('contract',c.id),esc(c.start+' 至 '+c.end),c.available,link('调整','adjustForm('+c.id+')')]))+'<h3>权益流水</h3>'+table(['类型','变动','时间','原因'],S.ledger.filter(l=>S.contracts.some(c=>c.id===l.contract_id&&c.merchant_id===id)).map(l=>[recordLink('ledger',l.id,l.kind),l.delta,esc(l.time),esc(l.reason)]));
 }
 if(kind==='area'){
  title=r.community;let es=S.events.filter(e=>e.area_id===id);
  body=pairs([['社区编号',id],['城市',r.city],['区',r.district],['街道',r.street],['办公地址',r.address]])+mapPanel('area',id)+sources('area',id)+'<h3>下辖小区</h3>'+table(['小区','街道'],S.venues.filter(v=>v.area_id===id).map(v=>[recordLink('venue',v.id,v.name),esc(v.street)]))+'<h3>已结束活动</h3>'+events(es.filter(e=>e.phase==='活动结束'))+'<h3>其他活动</h3>'+events(es.filter(e=>e.phase!=='活动结束'));
 }
 if(kind==='venue'){
  title=r.name;let es=S.events.filter(e=>e.venue_id===id);
  body=pairs([['小区编号',id],['街道',r.street],['区',r.district]])+'<div>所属社区 '+recordLink('area',r.area_id,area(r.area_id)?.community)+'</div>'+mapPanel('venue',id)+sources('venue',id)+'<h3>关联活动</h3>'+events(es);
 }
 if(kind==='contract'){
  title='合同 #'+id;body=pairs([['开始',r.start],['结束',r.end],['总次数',r.total],['调整',r.adjustment],['预占',r.held],['已使用',r.used],['可用',r.available]])+'<div>商家 '+recordLink('merchant',r.merchant_id,merchant(r.merchant_id))+'</div><h3>权益流水</h3>'+table(['编号','类型','时间'],S.ledger.filter(l=>l.contract_id===id).map(l=>[recordLink('ledger',l.id),esc(l.kind),esc(l.time)]));
 }
 if(kind==='booking'){
  title='报名 #'+id;body=pairs([['状态',r.display_status],['来源',r.source],['时间',r.created],['原因',r.reason]])+'<div>活动 '+recordLink('event',r.event_id,r.title)+'</div><div>商家 '+recordLink('merchant',r.merchant_id,r.name)+'</div>';
 }
 if(kind==='ledger'){
  title='权益流水 #'+id;body=pairs([['类型',r.kind],['变动',r.delta],['变动前',r.before_value],['变动后',r.after_value],['时间',r.time],['原因',r.reason],['操作人',r.operator]])+'<div>商家 '+recordLink('merchant',S.contracts.find(c=>c.id===r.contract_id)?.merchant_id,r.name)+'</div><div>合同 '+recordLink('contract',r.contract_id)+'</div>'+(r.booking_id?'<div>报名 '+recordLink('booking',r.booking_id)+'</div>':'');
 }
 if(kind==='staff'){title=r.name;body=pairs([['人员编号',id],['角色',r.role]])}
 if(kind==='user'){title=r.nickname;body=pairs([['用户编号',id],['昵称',r.nickname],['来源',r.source],['状态',r.status],['首次使用',r.created],['最近使用',r.last_seen]])}
 if(kind==='log'){title='操作记录 #'+id;body=pairs([['操作',r.action],['对象',r.target],['操作人',r.operator],['时间',r.time]])}
 $('modal').innerHTML='<div class="overlay"><div class="dialog activity-dialog"><div class="dialoghead"><h2>'+entityLabel(kind,esc(title))+'</h2><div>'+recordBackButton()+'<button class="close" onclick="closeModal()">×</button></div></div><div class="fields">'+body+'</div></div></div>';
}
function recordBackButton(){return recordTrail.length?btn('返回上一项','backRecord()','tiny'):''}
function backRecord(){let r=recordTrail.pop();if(r)showRecord(r.kind,r.id,r.section)}
async function refresh(){S=await (await fetch('/api/state')).json();render()}
function toast(s){$('toast').textContent=s;$('toast').style.display='block';clearTimeout(window.tt);window.tt=setTimeout(()=>$('toast').style.display='none',2800)}
async function send(p){let r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});let j=await r.json();if(!r.ok){toast(j.error);return false}let record=currentRecord&&{...currentRecord},trail=[...recordTrail];closeModal();await refresh();if(record){recordTrail=trail;showRecord(record.kind,record.id,record.section)}toast('操作已保存');return true}
function go(n){if(n===5){goMerchantSection('ledger');return}if(n===3||n===4){goActivitiesFor(n===3?'review':'redeem');return}page=n;merchantSection='profile';merchantFilter='';query=filter=start=end=areaFilter=activityScope='';render()}
function goMerchantSection(section){page=2;merchantSection=section;merchantFilter='';query=filter=start=end=areaFilter=activityScope='';render()}
function merchantTabs(){return '<div class="merchant-tabs">'+[['profile','商家档案'],['contracts','合同权益'],['ledger','权益流水']].map(([key,label])=>'<button class="btn '+(merchantSection===key?'primary':'')+'" onclick="goMerchantSection(\''+key+'\')">'+label+'</button>').join('')+'</div>'}
function merchantMatches(id){return !merchantFilter||String(id)===merchantFilter}
function goActivitiesFor(scope){page=1;query=filter=start=end=areaFilter='';activityScope=scope;render()}
function scopeMatches(id){return !activityScope||S.bookings.some(b=>b.event_id===id&&(activityScope==='review'?b.status==='待审核':b.status==='已确认'))}
function toggle(){location.assign('/merchant')}
function heading(title,desc,action=''){return '<div class="heading"><div><div class="eyebrow">社区活动运营 / '+names[page]+'</div><h1>'+title+'</h1><p class="sub">'+desc+'</p></div>'+action+'</div>'}
function eventRows(list,compact=false){return list.map(e=>{let n=confirmed(e.id);let row=[recordLink('event',e.id,e.title),(e.venue_id?recordLink('venue',e.venue_id,e.venue_name)+'<div class="entity-meta">'+recordLink('area',e.area_id,e.community)+'</div>':recordLink('area',e.area_id,e.community)),esc(e.event_start?.replace('T',' ')||e.date),'<div class="progress"><div class="track"><div class="fill" style="width:'+Math.min(100,n/e.capacity*100)+'%"></div></div>'+n+'/'+e.capacity+'</div>',badge(e.phase)];if(!compact)row.push('<div class="actions">'+link('详情','eventDetail('+e.id+')')+(e.phase!=='已取消'?link('编辑','eventForm('+e.id+')'):'')+link('复制',"simple('event_copy',"+e.id+")")+(e.status==='草稿'?link('发布',"simple('publish',"+e.id+")"):'')+(!['已取消','活动结束','活动进行中'].includes(e.phase)?link('取消',"reasonAction('event_cancel',"+e.id+")"):'')+'</div>');return row})}
function dashboard(){
let count=s=>S.bookings.filter(b=>b.status===s).length;
let metrics=[['活动总数',S.events.length,'已发布 '+S.events.filter(e=>e.status==='已发布').length+' 场','▣','teal'],['报名总数',S.bookings.length,'待审核 '+count('待审核')+' 条','≡','blue'],['已核销',count('已核销'),'已完成现场核销','▤','violet'],['签约商家',S.merchants.filter(m=>m.status==='正常').length,'正常签约商家','♧','amber']];
let days=Array.from({length:7},(_,i)=>offset(i-6));let vals=days.map(d=>[S.bookings.filter(b=>b.created.slice(0,10)===d).length,S.ledger.filter(l=>l.time.slice(0,10)===d&&l.kind==='核销').length]);let max=Math.max(4,...vals.flat());
return heading('运营看板','社区活动与商家参与情况概览',btn('＋ 创建活动','eventForm()','primary'))+
'<div class="metrics">'+metrics.map(m=>'<div class="metric"><div class="metrichead">'+m[0]+'<span class="tile '+m[4]+'">'+(m[0]==='活动总数'?entityMark('event'):m[0]==='签约商家'?entityMark('merchant'):m[3])+'</span></div><div class="number">'+m[1]+'</div><small>'+m[2]+'</small></div>').join('')+'</div>'+
mapPanel()+'<div class="grid"><section class="card"><div class="cardhead"><h2>近七日业务趋势</h2><span class="muted">按日统计</span></div><div class="chart"><div class="legend"><span><i></i>报名</span><span><i class="alt"></i>核销流水</span></div><div class="plot">'+vals.map((v,i)=>'<div class="barset" title="'+days[i]+'：'+v.join(' / ')+'"><div class="bar" style="height:'+v[0]/max*95+'%"></div><div class="bar alt" style="height:'+v[1]/max*95+'%"></div></div>').join('')+'</div><div class="labels">'+days.map(d=>'<span>'+d.slice(5)+'</span>').join('')+'</div></div></section>'+
'<section class="card"><div class="cardhead"><h2>待办事项</h2><span class="muted">实时</span></div><div class="queue">'+[['待审核报名',count('待审核'),'前往审核','review'],['待核销 / 处理',S.bookings.filter(b=>b.status==='已确认').length,'查看名单','redeem'],['活动草稿',S.events.filter(e=>e.status==='草稿').length,'继续编辑',1]].map(([title,total,hint,target])=>{
 const action=typeof target==='string'?"goActivitiesFor('"+target+"')":'go('+target+')';
 return `<button type="button" class="queueitem" onclick="${action}">
  <span class="tile teal" aria-hidden="true">${target===1?entityMark('event'):'◈'}</span>
  <span><b>${title}</b><small>${hint}</small></span>
  <span class="count">${total}</span><span class="link" aria-hidden="true">›</span>
 </button>`;
}).join('')+'</div></section></div>'+
'<section class="card"><div class="cardhead"><h2>近期活动</h2>'+link('查看全部 →','go(1)')+'</div>'+table(['活动名称','场地 / 社区','活动日期','名额使用','状态'],eventRows(S.events.filter(e=>e.date>=today()&&e.status==='已发布').sort((a,b)=>a.date.localeCompare(b.date)).slice(0,5),true))+'</section>'}
function exportLink(kind,eventId){let params=new URLSearchParams({kind});if(eventId)params.set('event',eventId);if(!eventId&&start)params.set('start',start);if(!eventId&&end)params.set('end',end);return '<a class="btn" href="/api/export?'+params+'">导出 CSV</a>'}
function toolbar(options=[]){return (page===1&&activityScope?'<div class="note">当前筛选：'+(activityScope==='review'?'有待审核报名的活动':'有待核销或处理报名的活动')+' '+link('查看全部','go(1)')+'</div>':'')+'<div class="toolbar"><input placeholder="搜索名称或记录" value="'+esc(query)+'" oninput="query=this.value;drawList()">'+(options.length?'<select onchange="filter=this.value;drawList()"><option value="">全部状态</option>'+options.map(x=>'<option '+(filter===x?'selected':'')+'>'+x+'</option>').join('')+'</select>':'')+(page===2&&merchantSection!=='profile'?'<select aria-label="筛选商家" onchange="merchantFilter=this.value;drawList()"><option value="">全部商家</option>'+S.merchants.map(m=>'<option value="'+m.id+'" '+(merchantFilter==m.id?'selected':'')+'>'+esc(m.name)+'</option>').join('')+'</select>':'')+(page===1?'<select onchange="areaFilter=this.value;drawList()"><option value="">全部区域</option>'+S.areas.map(a=>'<option value="'+a.id+'" '+(areaFilter==a.id?'selected':'')+'>'+esc(a.street+' / '+a.community)+'</option>').join('')+'</select>':'')+'<input type="date" title="开始日期" value="'+start+'" onchange="start=this.value;drawList()"><input type="date" title="结束日期" value="'+end+'" onchange="end=this.value;drawList()"></div>'}
function matches(o,keys){return (!query||keys.some(k=>String(o[k]??'').toLowerCase().includes(query.toLowerCase())))&&(!filter||o.status===filter||o.phase===filter)&&(!areaFilter||!o.area_id||String(o.area_id)===areaFilter)&&(!start||!(o.date||o.time)||(o.date||o.time).slice(0,10)>=start)&&(!end||!(o.date||o.time)||(o.date||o.time).slice(0,10)<=end)}
function bookingActions(b){let e=S.events.find(x=>x.id===b.event_id), p=e?.phase, before=['商家报名阶段','报名结束待开始','待开放报名'].includes(p), after=['活动进行中','活动结束'].includes(p);return '<div class="actions">'+(detailTab==='bookings'&&b.status==='待审核'&&e?.status==='已发布'?(before?link('审核通过',"simple('approve',"+b.id+")"):'')+link('拒绝',"reasonAction('reject',"+b.id+")"):'')+(detailTab==='bookings'&&before&&['待审核','已确认'].includes(b.status)?link('取消',"reasonAction('cancel',"+b.id+")"):'')+(detailTab==='redemption'&&b.status==='已确认'&&after?(p==='活动结束'?link('补核销',"reasonAction('redeem',"+b.id+")"):link('现场核销',"simple('redeem',"+b.id+")"))+link('标记缺席',"reasonAction('absent',"+b.id+")"):'')+(detailTab==='redemption'&&b.status==='已核销'?link('撤销',"reasonAction('undo',"+b.id+")"):'')+'</div>'}
function drawList(){if(!$('list'))return;let html='';
if(page===1){let a=S.events.filter(e=>scopeMatches(e.id)&&matches(e,['title','street','community','venue_name','phase'])&&(!filter||e.phase===filter||e.status===filter));html=table(['活动名称','活动小区','活动开始','名额使用','活动阶段','操作'],eventRows(a))}
if(page===2&&merchantSection==='profile'){let a=S.merchants.filter(m=>matches({...m,productsText:productList(m).join(' ')},['name','category','productsText']));html=table(['商家','类别','售卖商品','合同周期','可用 / 总额','状态','操作'],a.map(m=>{let c=S.contracts.filter(c=>c.merchant_id===m.id).at(-1);return [recordLink('merchant',m.id,m.name),esc(m.category),productTags(m),c?c.start+' 至 '+c.end:'无',c?c.available+' / '+c.total:'—',badge(m.status),link('编辑','merchantForm('+m.id+')')+link('续签','contractForm('+m.id+')')]}))}
if(page===2&&merchantSection==='contracts'){html='<h3 style="padding:0 18px">合同权益余额</h3>'+table(['商家','合同周期','总次数','调整','预占','已使用','可用','操作'],S.contracts.filter(c=>merchantMatches(c.merchant_id)&&matches({...c,name:merchant(c.merchant_id)},['name'])).map(c=>[recordLink('merchant',c.merchant_id,merchant(c.merchant_id)),recordLink('contract',c.id,c.start+' 至 '+c.end),c.total,c.adjustment,c.held,c.used,'<b>'+c.available+'</b>',link('调整','adjustForm('+c.id+')')]))}
if(page===2&&merchantSection==='ledger'){html='<h3 style="padding:0 18px">权益流水</h3>'+table(['商家','类型','变动','变动前','变动后','时间','原因'],S.ledger.filter(l=>merchantMatches(S.contracts.find(c=>c.id===l.contract_id)?.merchant_id)&&matches(l,['name','kind'])).map(l=>[recordLink('merchant',S.contracts.find(c=>c.id===l.contract_id)?.merchant_id,l.name),recordLink('ledger',l.id,l.kind),l.delta,l.before_value,l.after_value,l.time,esc(l.reason)]))}
if(page===6&&S.community_columns?.length){html=registerTable()}else if(page===6){html='<h3 style="padding:0 18px">社区列表</h3>'+table(['城市','区','街道','社区 / 居委会','居委办公地址','核验状态','操作'],S.areas.filter(a=>matches(a,['city','district','street','community','address'])).map(a=>[esc(a.city),esc(a.district||'—'),esc(a.street),recordLink('area',a.id,a.community),esc(a.address||'—'),verified('area',a.id,'office_address')?'名称及办公地址已核对':verified('area',a.id,'name')?'名称已核对 · 地址待核实':'待核实',link('来源','regionDetail(0,'+a.id+')')+link('编辑','areaForm('+a.id+')')]))+'<h3 style="padding:0 18px">社区清单原始记录</h3><div style="padding:0 18px 14px">'+link('查看源数据（含未关联行）','sourceView()')+'</div>'}
if(page===7){html='<h3 style="padding:0 18px">运营人员</h3>'+table(['姓名','角色','操作'],S.staff.filter(s=>matches(s,['name','role'])).map(s=>[recordLink('staff',s.id,s.name),esc(s.role),link('编辑','staffForm('+s.id+')')]))+'<h3 style="padding:0 18px">操作记录</h3>'+table(['操作','对象','人员','时间'],S.logs.filter(l=>matches(l,['action','target','operator'])).map(l=>[recordLink('log',l.id,l.action),esc(l.target),esc(l.operator),esc(l.time)]))}
if(page===8){html=table(['用户','来源','状态','首次使用','最近使用','操作'],(S.users||[]).filter(u=>matches(u,['nickname','source'])).map(u=>[recordLink('user',u.id,u.nickname),esc(u.source),badge(u.status),esc(u.created),esc(u.last_seen),link('维护','userForm('+u.id+')')]))}
$('list').innerHTML=html}
function render(){if(!S)return;if(overviewMap){overviewMap.remove();overviewMap=null}let desc=['','维护活动信息及发布状态','管理商家档案、合同权益与流水','审核报名与运营代报名','现场确认核销及撤销','查询合同余额与权益流水','维护城市、街道与社区资料','维护运营人员与操作记录','查看小程序普通用户资料及状态'];
let actions=['',btn('＋ 创建活动','eventForm()','primary'),(merchantSection==='profile'?btn('＋ 新增商家','merchantForm()','primary'):merchantSection==='ledger'?exportLink('ledger').replace('导出 CSV','导出全部流水 CSV'):''),null,null,exportLink('ledger'),S.community_columns?.length?btn('＋ 新增记录','registerForm()','primary'):btn('＋ 新增小区','venueForm()','primary')+btn('查看小区','venueView()')+btn('＋ 新增社区','areaForm()'),btn('新增人员','staffForm()','primary'),''];
$('app').innerHTML='<div class="shell"><aside class="sidebar"><div class="brand"><div class="mark">邻</div><div><strong>邻聚</strong><small>社区活动运营平台</small></div></div><div class="navlabel">工作空间</div>'+visiblePages.map(i=>'<button class="nav '+(page===i?'active':'')+'" onclick="go('+i+')"><span class="nav-symbol" aria-hidden="true">'+navIcon(i)+'</span><span class="nav-label">'+names[i]+'</span></button>').join('')+''+previewLinks()+'<div class="sidefoot"><div class="avatar">运</div><div><b>运营演示员</b><small>本地运营账号</small></div></div></aside><main class="main"><header class="top"><div class="crumb">工作空间 <span>›</span> <b>'+names[page]+'</b></div><div class="top-tools"><div class="entity-legend" aria-label="对象图标说明"><span>'+entityLabel('event','活动')+'</span><span>'+entityLabel('area','社区')+'</span><span>'+entityLabel('merchant','商家')+'</span></div><span class="local"><i class="dot"></i>本地模拟环境</span></div></header><div class="content">'+(page===0?dashboard():heading(names[page],desc[page],actions[page])+'<section class="card">'+(page===2?merchantTabs():'')+toolbar(page===1?['草稿','待开放报名','商家报名阶段','报名结束待开始','活动进行中','活动结束','已取消']:page===2&&merchantSection==='profile'?['正常','暂停']:page===8?['正常','停用']:[])+'<div id="list"></div></section>')+'</div></main></div>';drawList()}
function closeModal(){activeEventId=null;currentRecord=null;recordTrail=[];detailTab='info';$('modal').innerHTML=''}
function cancelForm(){if(currentRecord)showRecord(currentRecord.kind,currentRecord.id,currentRecord.section);else closeModal()}
function verified(entity,id,field){return (S.region_verifications||[]).find(v=>v.entity===entity&&v.entity_id===id&&v.field===field)}
function eligibleVenues(current){return S.venues.filter(v=>v.id===current||S.community_rows?.some(r=>r.venue_id===v.id)||verified('venue',v.id,'name')||verified('venue',v.id,'estate_name'))}
function regionDetail(kind,id){let entity=kind===0?'area':'venue';let rows=(S.region_verifications||[]).filter(v=>v.entity===entity&&v.entity_id===id);let name=kind===0?area(id)?.community:S.venues.find(v=>v.id===id)?.name;$('modal').innerHTML='<div class="overlay"><div class="dialog"><div class="dialoghead"><h2>'+esc(name)+' · 核验来源</h2><button class="close" onclick="closeModal()">×</button></div><div class="fields">'+(rows.length?rows.map(v=>'<div class="note"><b>'+esc(v.note)+'</b><div>'+esc(v.value)+'</div><a href="'+esc(v.url)+'" target="_blank" rel="noopener noreferrer">查看政府原文</a><div class="muted">发布 '+esc(v.published)+' · 核对 '+esc(v.checked)+'</div></div>').join(''):'<div class="note">暂无政府公开资料核验，清单信息待确认。</div>')+'<p class="muted">办公地址仅代表居委办公点，活动场地和小区门牌需单独核实。</p></div></div></div>'}
function regionNote(entity,id){return (S.region_notes||[]).filter(n=>n.entity===entity&&n.entity_id===id).map(n=>({district:'区',street:'街道',city:'城市',address:'地址',community:'居委会',area_id:'所属居委会'}[n.field]||n.field)+'：'+n.note).join('；')}

function eventDetail(id,section='info'){let e=S.events.find(x=>x.id===id);if(!e)return;activeEventId=id;detailTab=section;currentRecord={kind:'event',id,section};let bs=S.bookings.filter(b=>b.event_id===id), stages=[['商家报名阶段',e.signup_start,e.signup_end],['报名结束待开始',e.signup_end,e.event_start],['活动进行中',e.event_start,e.event_end],['活动结束',e.event_end,'未核销报名等待运营处理']];let tabs=[['info','活动信息'],['bookings','报名管理'],['redemption','核销管理']];let content='';
if(section==='info')content='<div>'+((e.venue_id?recordLink('venue',e.venue_id,e.venue_name)+'<div class="entity-meta">'+recordLink('area',e.area_id,e.community)+'</div>':recordLink('area',e.area_id,e.community)))+' · '+recordLink('area',e.area_id,e.community)+' · 名额 '+confirmed(id)+' / '+e.capacity+' · '+badge(e.phase)+'</div>'+stages.map((s,i)=>'<div class="note"><b>'+(i+1)+'. '+s[0]+'</b><div>'+esc(s[1])+' → '+esc(s[2])+'</div></div>').join('')+'<div>地点：'+esc(e.location||'—')+'</div><div>招募要求：'+esc(e.requirement||'—')+'</div>';
if(section==='bookings'){content='<div class="workspace-actions">'+(e.phase==='商家报名阶段'?btn('＋ 运营代报名','bookForm('+id+')','primary'):'')+exportLink('bookings',id)+'</div>'+table(['商家','报名时间','状态','来源','操作'],bs.map(b=>[recordLink('merchant',b.merchant_id,b.name),esc(b.created),badge(b.display_status),esc(b.source),bookingActions(b)]))}
if(section==='redemption'){let rows=bs.filter(b=>['已确认','已核销','缺席'].includes(b.status));content='<div class="workspace-actions">'+(['活动进行中','活动结束'].includes(e.phase)?btn('凭证核销','voucherForm('+id+')','primary'):'')+exportLink('bookings',id)+'</div>'+table(['商家','凭证编号','状态','操作'],rows.map(b=>[recordLink('merchant',b.merchant_id,b.name),recordLink('booking',b.id),badge(b.display_status),bookingActions(b)]))}
$('modal').innerHTML='<div class="overlay"><div class="dialog activity-dialog"><div class="dialoghead"><h2>'+entityLabel('event',esc(e.title))+'</h2><div>'+recordBackButton()+'<button class="close" onclick="closeModal()">×</button></div></div><div class="activity-tabs">'+tabs.map(([key,label])=>btn(label,"eventDetail("+id+",'"+key+"')",section===key?'primary':'')).join('')+'</div><div class="fields">'+content+'</div></div></div>'}
function registerTable(){
 const keys=S.community_columns;
 const rows=S.community_rows.flatMap(r=>{
  const v=JSON.parse(r.values_json);
  if(!matches(v,keys))return [];
  const cells=keys.map(k=>{
   if(k==='居委会')return r.area_id?recordLink('area',r.area_id,v[k]):'<span class="muted">待关联</span>';
   if(k==='居委会下辖小区'&&r.venue_id)return recordLink('venue',r.venue_id,v[k]);
   return esc(v[k]||'—');
  });
  return [[...cells,link('编辑','registerForm('+Number(r.row_number)+')')]];
 });
 return '<div class="register"><h3>社区清单 · '+rows.length+' 条</h3>'+table([...keys.map(esc),'操作'],rows)+'</div>';
}
function registerForm(number){
 const row=S.community_rows.find(r=>r.row_number===number);
 const keys=S.community_columns,values=row?JSON.parse(row.values_json):{};
 const fields=keys.map((key,i)=>field('col'+i,esc(key),i===17||i===16?'textarea':'text',values[key]??'').replace(' required',''));
 form(row?'编辑社区记录':'新增社区记录',fields,p=>send({action:'community_row',number,
  values:Object.fromEntries(keys.map((key,i)=>[key,p['col'+i]]))}));
 if(row?.formula){
  const f=$('form').elements;
  f.col13.readOnly=true;
  f.col11.oninput=f.col12.oninput=()=>{const n=Number(f.col11.value)*Number(f.col12.value);f.col13.value=Number.isFinite(n)?Number(n.toPrecision(12)):''};
 }
}
function sourceView(){let rs=S.community_rows||[];let keys=['区','街道','居委会','居委会地址','居委会下辖小区','活动已举办过','已联系未举办','待联系','直接关系','第三方合作','社区总户数','倍数','社区总人数','社区老年人   总数','贫困户数','备注'];$('modal').innerHTML='<div class="overlay"><div class="dialog" style="width:min(1100px,100%)"><div class="dialoghead"><h2>社区清单源数据</h2><button class="close" onclick="closeModal()">×</button></div>'+table(['源行','区域关联',...keys],rs.map(r=>{let v=JSON.parse(r.values_json);return [r.row_number,r.area_id?'已关联':'待确认',...keys.map(k=>k==='居委会'&&r.area_id?recordLink('area',r.area_id,v[k]):esc(v[k]||'—'))]}))+'</div></div>'}
function field(key,label,type='text',value='',opts=[]){return '<label class="field">'+label+(type==='select'?'<select name="'+key+'">'+opts.map(o=>'<option value="'+esc(o[0])+'" '+(String(o[0])===String(value)?'selected':'')+'>'+esc(o[1])+'</option>').join('')+'</select>':type==='textarea'?'<textarea name="'+key+'">'+esc(value)+'</textarea>':'<input name="'+key+'" type="'+type+'" value="'+esc(value)+'" '+(key==='contact'||key==='requirement'?'':'required')+'>')+'</label>'}
function form(title,fields,submit){$('modal').innerHTML='<div class="overlay"><form class="dialog" id="form"><div class="dialoghead"><h2>'+title+'</h2><button type="button" class="close" onclick="cancelForm()">×</button></div><div class="fields">'+fields.join('')+'</div><div class="dialogfoot"><button type="button" class="btn" onclick="cancelForm()">取消</button><button class="btn primary">保存</button></div></form></div>';$('form').onsubmit=async e=>{e.preventDefault();let p=Object.fromEntries(new FormData(e.target));await submit(p)}}
function eventForm(id){let e=S.events.find(x=>x.id===id)||{title:'',venue_id:eligibleVenues()[0]?.id,signup_start:localTime(1),signup_end:localTime(4),event_start:localTime(6),event_end:localTime(6,17),capacity:12,location:'',requirement:'',status:'草稿'};form(id?'编辑活动':'创建活动',[field('venue_id','活动小区（每场限一个）','select',e.venue_id,eligibleVenues(e.venue_id).map(v=>[v.id,venueLabel(v)])),field('title','活动名称（留空使用小区名和活动日期）','text',e.title),field('signup_start','商家报名开始','datetime-local',e.signup_start),field('signup_end','商家报名截止','datetime-local',e.signup_end),field('event_start','活动开始','datetime-local',e.event_start),field('event_end','活动结束','datetime-local',e.event_end),field('capacity','商家名额上限','number',e.capacity),field('location','详细地点（可留空）','text',e.location),field('requirement','招募要求','textarea',e.requirement),field('status','状态','select',e.status,[['草稿','草稿'],['已发布','已发布']])],p=>send({...p,action:id?'event_edit':'event_create',id}));let f=$('form'),t=f.elements.title,v=f.elements.venue_id,d=f.elements.event_start;if(id&&!e.venue_id){v.add(new Option('请选择小区（原地点未匹配）','',true,true),0);v.required=true}
let manual=!!e.title;t.required=false;t.placeholder='自动生成活动名称';t.addEventListener('input',()=>{manual=!!t.value.trim()});let update=()=>{if(!manual)t.value=S.venues.find(x=>x.id===Number(v.value))?.name||'';if(!manual)t.value+=' '+d.value.slice(0,10)};v.addEventListener('change',update);d.addEventListener('change',update);if(!id)update();else manual=true;for(let k of ['location'])f.elements[k].required=false}
function merchantForm(id){let m=S.merchants.find(x=>x.id===id)||{};form(id?'编辑商家':'新增商家',[field('name','商家名称','text',m.name),field('category','商家类别','text',m.category),field('products','售卖商品标签（用逗号分隔）','textarea',productList(m).join('，')),field('contact','联系人','text',m.contact),...(id?[field('status','签约状态','select',m.status,[['正常','正常'],['暂停','暂停']])]:[field('start','合同开始','date',today()),field('end','合同结束','date',offset(365)),field('total','合同次数','number',200)])],p=>send({...p,action:'merchant',id}))}
function contractForm(id){form('新增合同周期',[field('start','开始日期','date',today()),field('end','结束日期','date',offset(365)),field('total','合同次数','number',200)],p=>send({...p,action:'contract',merchant_id:id}))}
function adjustForm(id){form('调整权益',[field('delta','调整次数（正数增加，负数减少）','number',1),field('reason','调整原因','textarea')],p=>send({...p,action:'adjust',id}))}
function areaForm(id){let a=area(id)||{};form('社区维护',[field('city','城市','text',a.city||'上海市'),field('street','街道','text',a.street),field('community','社区','text',a.community)],p=>send({...p,action:'area',id}))}
function venueForm(){form('新增活动小区',[field('area_id','所属居委会','select','',S.areas.map(a=>[a.id,[a.district,a.street,a.community].filter(Boolean).join(' / ')])),field('name','小区名称')],p=>send({...p,action:'venue'}))}
function venueView(){$('modal').innerHTML='<div class="overlay"><div class="dialog" style="width:min(850px,100%)"><div class="dialoghead"><h2>活动区域</h2><button class="close" onclick="closeModal()">×</button></div>'+table(['区','街道','名称','核验状态','详情'],S.venues.map(v=>[esc(v.district||'—'),esc(v.street||'待核实'),recordLink('venue',v.id,v.name),(verified('venue',v.id,'name')||verified('venue',v.id,'estate_name'))?'有政府公开来源':'待核实',link('来源','regionDetail(1,'+v.id+')')]))+'</div></div>'}
function staffForm(id){let s=S.staff.find(x=>x.id===id)||{};form(id?'编辑运营人员':'新增运营人员',[field('name','姓名','text',s.name),field('role','角色','select',s.role||'运营管理员',[['运营管理员','运营管理员'],['现场核销员','现场核销员']])],p=>send({...p,action:'staff',id}))}
function userForm(id){let u=(S.users||[]).find(x=>x.id===id);if(!u)return;form('维护用户状态',[field('status','状态','select',u.status,[['正常','正常'],['停用','停用']])],p=>send({...p,action:'user_status',id}))}
function bookForm(eid){let e=S.events.find(x=>x.id===eid);if(!e)return;form('运营代报名',[field('event_id','活动','select',eid,[[eid,e.title]]),field('merchant_id','商家','select','',S.merchants.map(m=>[m.id,m.name]))],p=>send({...p,action:'book',source:'运营代报名'}))}
async function simple(action,id){await send({action,id})}
function reasonAction(action,id){form('确认'+({event_cancel:'取消活动',cancel:'取消报名',reject:'拒绝报名',undo:'撤销核销',absent:'标记缺席',redeem:'补核销'}[action]||'操作'),[field('reason','处理原因','textarea',action==='absent'?'演示规则：缺席不扣次':'')],p=>send({...p,action,id}))}
function voucherForm(eid){form('凭证核销',[field('id','凭证编号（报名编号）','number'),field('reason','核销说明（活动结束后补核销必填）','textarea','')],p=>{if(!S.bookings.some(b=>b.id===Number(p.id)&&b.event_id===eid)){toast('凭证不属于当前活动');return}return send({...p,action:'redeem'})})}
let previewInfo=null, previewError=false;
function previewLinks(){
 if(!previewInfo)return '<div class="note">模拟入口未连接，请重启本地 Python 服务。</div>';
 let warning=!previewInfo.backendCurrent?'<div class="note">服务版本已过期，请重启服务。</div>':'';
 return warning+previewInfo.links.map(p=>p.ready?'<a class="switch" href="'+esc(p.path)+'" target="_blank" rel="noopener">'+esc(p.label)+' ↗</a>':'<div class="note">'+esc(p.label)+' 缺少资源</div>').join('');
}
async function loadPreviewStatus(){
 let previous=JSON.stringify([previewInfo,previewError]);
 try{let r=await fetch('/api/previews',{cache:'no-store'});if(!r.ok)throw Error();previewInfo=await r.json();previewError=false}
 catch{previewInfo=null;previewError=true}
 if(S&&!$('modal').innerHTML&&previous!==JSON.stringify([previewInfo,previewError]))render();
}
async function boot(){await loadPreviewStatus();await refresh()}
window.addEventListener('focus',loadPreviewStatus);
setInterval(loadPreviewStatus,30000);
boot().catch(()=>{document.body.textContent='无法加载本地数据，请先启动服务。'});
setInterval(async()=>{if(!S||$('modal').innerHTML||['INPUT','SELECT','TEXTAREA'].includes(document.activeElement?.tagName))return;try{let next=await(await fetch('/api/state')).json();let signature=x=>JSON.stringify([x.events.map(e=>[e.id,e.phase]),x.bookings.map(b=>[b.id,b.status])]);if(signature(next)!==signature(S)){S=next;render()}}catch(e){}},15000);
