// Run with node --test test_admin_details.cjs.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function workspace() {
  const elements = {app:{}, list:{}, modal:{innerHTML:''}};
  const state = {
    events:[{id:10,title:'活动甲',area_id:3,venue_id:4,venue_name:'小区甲',community:'社区甲',phase:'活动结束',date:'2026-01-01',status:'已发布',capacity:5}],
    merchants:[{id:2,name:'商家甲',status:'正常',products:['橘子','鸡蛋']}],
    areas:[{id:3,community:'社区甲'}],
    venues:[{id:4,area_id:3,name:'小区甲'}],
    bookings:[{id:5,event_id:10,merchant_id:2,title:'活动甲',name:'商家甲',status:'已核销',display_status:'已核销',created:'2026-01-01'}],
    contracts:[{id:6,merchant_id:2}], ledger:[], staff:[{id:1,name:'运营甲',role:'运营管理员'}],
    users:[{id:1,nickname:'小林',source:'小程序模拟',status:'正常'}], logs:[]
  };
  const source = fs.readFileSync(path.join(__dirname,'app.js'),'utf8')
    .split("window.addEventListener('focus'")[0];
  const context = {document:{getElementById:id=>elements[id]||null},window:{},URLSearchParams,setTimeout:()=>{}};
  vm.runInNewContext(source + '\n;globalThis.controls={go,goMerchantSection,drawList,openRecord,backRecord,closeModal,mapTargets,mapUrls,mapPanel,changeMap,confirmedMapPlaces,findMapPoint,validMapPoint,setState:s=>{S=s}};',context);
  context.controls.setState(state);
  return {elements,...context.controls};
}

test('activity, merchant and community names open their records', () => {
  const w=workspace();
  for (const [page,link] of [[1,"openRecord('event',10)"],[2,"openRecord('merchant',2)"],[6,"openRecord('area',3)"]]) {
    w.go(page);
    assert.ok(w.elements.list.innerHTML.includes(link));
  }
});

test('related activities and return navigation use the selected record', () => {
  const w=workspace();
  w.openRecord('merchant',2);
  assert.ok(w.elements.modal.innerHTML.includes('活动甲'));
  w.openRecord('event',10);
  assert.ok(w.elements.modal.innerHTML.includes('返回上一项'));
  w.backRecord();
  assert.ok(w.elements.modal.innerHTML.includes('已确认及已核销活动'));
  w.closeModal();
  w.openRecord('area',3);
  assert.ok(w.elements.modal.innerHTML.includes('已结束活动'));
  assert.ok(w.elements.modal.innerHTML.includes("openRecord('event',10)"));
});


test('entity icons distinguish activity, community and merchant links', () => {
  const w=workspace();
  for (const [page,kind] of [[1,'event'],[2,'merchant'],[6,'area']]) {
    w.go(page);
    assert.ok(w.elements.list.innerHTML.includes('entity-mark entity-'+kind));
  }
});

test('community and venue details offer Amap searches without treating an office as a venue', () => {
  const w=workspace();
  w.openRecord('area',3);
  assert.ok(w.elements.modal.innerHTML.includes('detail-map'));
  assert.ok(w.elements.modal.innerHTML.includes('https://uri.amap.com/search?'));
  assert.ok(w.elements.modal.innerHTML.includes('按名称和区域搜索'));
  w.openRecord('venue',4);
  assert.ok(w.elements.modal.innerHTML.includes('位置地图'));
  assert.equal(w.mapTargets('area',3)[0].key,'venue:4');
  const url=new URL(w.mapUrls(w.mapTargets('venue',4)[0]).external);
  assert.ok(url.searchParams.get('keyword').includes('小区甲'));
});

test('map separates recorded estate and office addresses and switches unsupported cities to external search', () => {
  const w=workspace();
  w.setState({areas:[{id:3,community:'社区甲',city:'杭州市',district:'西湖区'}],
    venues:[{id:4,area_id:3,name:'小区甲'}],events:[],
    region_verifications:[{entity:'venue',entity_id:4,field:'estate_address',value:'文一路1弄'},
      {entity:'area',entity_id:3,field:'office_address',value:'办公楼2号'}]});
  const targets=w.mapTargets('area',3);
  assert.ok(targets[0].query.includes('文一路1弄'));
  assert.ok(!targets[0].query.includes('办公楼'));
  assert.ok(targets[2].hint.includes('居委办公点'));
  assert.equal(w.mapUrls(targets[0]).embed,null);
  assert.ok(w.mapPanel('area',3).includes('geo-unavailable'));
});

test('local coordinates match both estate name and verified address',()=>{
  const w=workspace();
  const points=JSON.parse(fs.readFileSync(path.join(__dirname,'map-locations.example.json'),'utf8'));
  for(const p of points){
    assert.ok(w.validMapPoint(p));
    assert.equal(w.findMapPoint({name:p.name,estateAddress:p.address},points).lng,p.lng);
    assert.equal(w.findMapPoint({name:p.name,estateAddress:'其他地址'},points),undefined);
  }
  assert.equal(w.validMapPoint({lat:91,lng:121}),false);
});

test('merchant management contains contracts and ledger and removes the separate navigation', () => {
  const w=workspace();
  w.go(2);
  assert.ok(w.elements.app.innerHTML.includes('商家档案'));
  assert.ok(w.elements.app.innerHTML.includes('合同权益'));
  assert.ok(w.elements.app.innerHTML.includes('权益流水'));
  assert.ok(!w.elements.app.innerHTML.includes('go(5)'));
  w.goMerchantSection('contracts');
  assert.ok(w.elements.list.innerHTML.includes('合同权益余额'));
  w.go(5);
  assert.ok(w.elements.list.innerHTML.includes('权益流水'));
  w.openRecord('merchant',2);
  assert.ok(w.elements.modal.innerHTML.includes('权益流水'));
});

test('products and separate community, staff and user management are visible', () => {
  const w=workspace();
  w.go(2);
  assert.ok(w.elements.list.innerHTML.includes('橘子'));
  w.openRecord('merchant',2);
  assert.ok(w.elements.modal.innerHTML.includes('鸡蛋'));
  w.go(6);
  assert.ok(w.elements.list.innerHTML.includes('社区清单'));
  assert.ok(!w.elements.list.innerHTML.includes('运营甲'));
  w.go(7);
  assert.ok(w.elements.list.innerHTML.includes('运营甲'));
  w.go(8);
  assert.ok(w.elements.list.innerHTML.includes('小林'));
  w.openRecord('user',1);
  assert.ok(w.elements.modal.innerHTML.includes('小程序模拟'));
});

test('overview uses verified estate addresses and prioritizes active events', () => {
  const w=workspace();
  const places=w.confirmedMapPlaces({
    areas:[{id:3,city:'上海市'}],
    venues:[{id:4,area_id:3,name:'小区甲',district:'徐汇区'},{id:5,area_id:3,name:'小区乙'}],
    region_verifications:[
      {entity:'venue',entity_id:4,field:'estate_address',value:'文一路1弄'},
      {entity:'venue',entity_id:5,field:'office_address',value:'办公楼'}],
    events:[{venue_id:4,status:'已发布',phase:'商家报名阶段'},
      {venue_id:4,status:'已发布',phase:'活动进行中'},
      {venue_id:4,status:'已取消',phase:'活动进行中'}]
  });
  assert.equal(places.length,1);
  assert.equal(places[0].status,'进行中');
  assert.equal(places[0].events.length,2);
  assert.ok(places[0].address.includes('文一路1弄'));
});
