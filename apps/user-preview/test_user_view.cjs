// Run with node --test apps/user-preview/test_user_view.cjs.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, 'user.js'), 'utf8');
const css = fs.readFileSync(path.join(__dirname, 'user.css'), 'utf8');

async function view(events, bookings = []) {
  const elements = Object.fromEntries(['content','nav','results'].map(id => [id, {innerHTML:''}]));
  const listeners = {};
  const context = vm.createContext({
    document: {
      getElementById: id => elements[id],
      addEventListener: (type, fn) => { listeners[type] = fn; }
    },
    window: {addEventListener() {}, scrollTo() {}},
    location: {hash:''},
    localStorage: {getItem() { return null; }, setItem() {}},
    fetch: async () => ({ok:true, json: async () => ({
      events, bookings, areas:[{id:1, street:'东街', community:'花园社区'}],
      merchants:[{id:1, name:'邻里商店'}]
    })})
  });
  vm.runInContext(script, context);
  await new Promise(resolve => setImmediate(resolve));
  return {elements, listeners, context, run: code => vm.runInContext(code, context)};
}
const event = (id, status, phase='活动进行中') => ({
  id, status, phase, title:'社区活动' + id, area_id:1, community:'花园社区',
  event_start:'2026-12-27T10:00', event_end:'2026-12-27T12:00', location:'花园广场'
});
test('published events and confirmed merchants appear, cancelled and draft events do not', async () => {
  const v = await view([event(1,'已发布'),event(2,'已取消'),event(3,'草稿')],
    [{event_id:1, merchant_id:1, status:'已确认'}]);
  assert.match(v.elements.content.innerHTML, /社区活动1/);
  assert.match(v.elements.content.innerHTML, /邻里商店/);
  assert.doesNotMatch(v.elements.content.innerHTML, /社区活动[23]/);
  assert.match(v.run("detail('1')"), /花园广场/);
  assert.match(v.run("detail('2')"), /暂不可查看/);
});
test('empty state and search, time and area filters', async () => {
  const v = await view([event(1,'已发布'),event(2,'已发布','活动结束')]);
  v.run("filter='已结束'");
  assert.match(v.run('results()'), /社区活动2/);
  assert.doesNotMatch(v.run('results()'), /社区活动1/);
  v.run("area='999'");
  assert.match(v.run('results()'), /暂无相关活动/);
  v.run("area=''; filter='全部'; query='不存在'");
  assert.match(v.run('results()'), /暂无相关活动/);
  const empty = await view([]);
  assert.match(empty.elements.content.innerHTML, /暂无相关活动/);
});
test('mobile layout includes viewport constraints and safe-area navigation', () => {
  assert.match(css, /max-width: 480px/);
  assert.match(css, /max-width: 360px/);
  assert.match(css, /safe-area-inset-bottom/);
  assert.match(css, /width: min\(100%, 480px\)/);
});
