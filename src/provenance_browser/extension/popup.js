const $ = id => document.getElementById(id);
const words = {ready: 'connected, idle', driving: 'connected, agent is driving', waiting: 'waiting for the Provenance Browser daemon',
               denied: 'pairing failed', paused: 'stopped', unpaired: 'not paired yet', starting: 'starting',
               pairing: 'pairing request'};
const inTab = location.hash === '#pair';  // opened as a tab by a pairing offer
if (inTab) document.body.classList.add('tab');
let code = '', done = false;
async function refresh() {
  const c = await chrome.storage.local.get(['token', 'port', 'paused']);
  $('port').value = c.port || '';
  $('token').placeholder = c.token ? 'saved (paste to replace)' : 'paste token';
  $('pause').textContent = c.paused ? 'Resume' : 'Stop agent';
  const s = await chrome.runtime.sendMessage({type: 'status'}).catch(() => null);
  if (!s) return;
  $('st').className = s.state;
  $('st').textContent = (words[s.state] || s.state) + (s.detail ? ` — ${s.detail}` : '') + ` · ${s.tabs} agent tab(s)`;
  if (s.setupCmd) $('setupcmd').textContent = s.setupCmd;
  if (s.group) $('group').textContent = s.group;
  code = s.pairCode || '';
  $('pair').style.display = code ? 'block' : 'none';
  $('code').textContent = code;
  $('hint').style.display = !code && !c.token ? 'block' : 'none';
  if (inTab && done && (s.state === 'ready' || s.state === 'driving')) {
    $('st').textContent = 'paired and connected: you can close this tab';
    setTimeout(() => window.close(), 1500);
  }
}
$('approve').onclick = async () => {
  const ok = await chrome.runtime.sendMessage({type: 'pairApprove', code}).catch(() => false);
  if (!ok) $('st').textContent = `that request expired: run \`${$('setupcmd').textContent}\` again`;
  done = !!ok;
  setTimeout(refresh, 600);
};
$('ignore').onclick = async () => {
  await chrome.runtime.sendMessage({type: 'pairIgnore'}).catch(() => {});
  if (inTab) window.close(); else refresh();
};
$('save').onclick = async () => {
  const upd = {paused: false};
  const t = $('token').value.trim();
  if (t) upd.token = t;
  const p = parseInt($('port').value, 10);
  upd.port = p > 0 && p < 65536 ? p : 18765;
  await chrome.storage.local.set(upd);
  $('token').value = '';
  setTimeout(refresh, 700);
};
$('pause').onclick = async () => {
  const c = await chrome.storage.local.get('paused');
  await chrome.storage.local.set({paused: !c.paused});
  setTimeout(refresh, 300);
};
refresh();
setInterval(refresh, 1000);
