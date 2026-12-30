// Local business identity display shared by all preview pages.
(() => {
  const key = 'linju-demo-identity';
  const paths = {'/user-preview':'user','/merchant':'merchant','/operator-preview':'operator'};
  const pageRole = paths[location.pathname.replace(/\/$/,'')];
  const read = () => { try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch { return null; } };
  const save = value => { try { localStorage.setItem(key, JSON.stringify(value)); } catch {} };
  const get = async (phone, role) => {
    const q = new URLSearchParams();
    if (phone) q.set('phone', phone);
    if (role) q.set('role', role);
    const r = await fetch('/api/identity?' + q);
    const data = await r.json();
    if (!r.ok) throw Error(data.error || '身份加载失败');
    return data;
  };
  const navigate = data => {
    save({phone:data.phone, role:data.currentRole});
    const target = data.roles.find(r => r.key === data.currentRole)?.path;
    if (target) location.assign(target);
  };
  async function init() {
    const saved = read();
    let data;
    try { data = await get(saved?.phone, saved?.role); }
    catch { data = await get(); }
    if (!data.roles) throw Error('暂无演示身份');
    // Opening a preview explicitly selects its associated business display.
    if (pageRole && data.currentRole !== pageRole) {
      if (data.roles.some(r => r.key === pageRole)) data = await get(data.phone, pageRole);
      // Keep the selected phone when the requested page is not associated.
    }
    save({phone:data.phone, role:data.currentRole});
    return data;
  }
  window.LinjuIdentityReady = init();
  document.addEventListener('DOMContentLoaded', async () => {
    const panel = document.createElement('details');
    panel.style.cssText = 'position:relative;z-index:10;background:#e7f0e7;color:#244638;padding:8px 14px;font:14px system-ui;max-width:100%;';
    document.body.prepend(panel);
    try {
      const data = await window.LinjuIdentityReady;
      const response = await fetch('/api/identities');
      const {phones} = await response.json();
      const summary = document.createElement('summary');
      summary.textContent = '当前身份 · ' + data.roles.find(r => r.key === data.currentRole).label + ' · 本地切换';
      panel.append(summary);
      const phone = document.createElement('select');
      phone.setAttribute('aria-label','演示手机号');
      phones.forEach(p => phone.add(new Option(p,p,false,p === data.phone)));
      const role = document.createElement('select');
      role.setAttribute('aria-label','业务身份');
      const fill = d => {
        role.replaceChildren();
        d.roles.forEach(r => role.add(new Option(r.label,r.key,false,r.key === d.currentRole)));
      };
      fill(data);
      let selected = data;
      const apply = document.createElement('button');
      apply.textContent = '切换身份';
      const note = document.createElement('span');
      note.textContent = ' 仅本地演示';
      for (const el of [phone,role,apply]) el.style.cssText = 'margin:8px 5px 3px 0;padding:8px;border:1px solid #b5cbbd;border-radius:8px;background:white;color:#244638;';
      panel.append(phone,role,apply,note);
      phone.addEventListener('change', async () => {
        apply.disabled = true;
        try { selected = await get(phone.value); fill(selected); }
        catch (e) { note.textContent = e.message; }
        finally { apply.disabled = false; }
      });
      apply.addEventListener('click', async () => {
        try { navigate(await get(selected.phone, role.value)); }
        catch (e) { note.textContent = e.message; }
      });
      if (pageRole && data.currentRole !== pageRole) {
        panel.open = true;
        note.textContent = ' 当前手机号未关联此页面身份，请选择已关联的身份。';
        const style = document.createElement('style');
        style.textContent = 'body .shell,body .phone{display:none!important}';
        document.head.append(style);
      }
    } catch { panel.textContent = '身份服务未连接，请刷新共享演示服务。'; }
  });
  window.addEventListener('storage', e => {
    if (e.key !== key || !e.newValue) return;
    if (!pageRole) { location.reload(); return; }
    try { const value = JSON.parse(e.newValue); get(value.phone,value.role).then(navigate).catch(() => {}); } catch {}
  });
})();
