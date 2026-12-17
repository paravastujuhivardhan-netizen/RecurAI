'use strict';
const el = id => document.getElementById(id);
let selected = null, busy = false;
const tell = (message, error = false) => {
  el('status').textContent = message;
  el('status').classList.toggle('error', error);
};

async function api(route, data) {
  const options = data ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)} : {};
  const response = await fetch('/api/' + route, options);
  const body = await response.json();
  if (!response.ok) throw Error(body.error || 'Request failed.');
  return body;
}

async function run(label, work) {
  if (busy) return;
  busy = true;
  const controls = document.querySelectorAll('button, input, textarea, select');
  controls.forEach(c => c.disabled = true);
  tell(label);
  try { await work(); }
  catch (err) { tell(err.message || 'Check your connection to the local server.', true); }
  finally { controls.forEach(c => c.disabled = false); busy = false; }
}

function clearReview() {
  selected = null;
  el('issue').hidden = el('audit').hidden = true;
  el('decision').textContent = 'Waiting for a report';
  el('next').textContent = 'Investigate to see what the selected store recalls.';
  el('facts').replaceChildren();
  el('count').textContent = '0 facts';
  el('note').value = '';
}

function show(result) {
  el('decision').textContent = result.decision;
  el('baseline').textContent = result.before;
  el('next').textContent = result.next;
  el('count').textContent = result.facts.length + (result.facts.length === 1 ? ' fact' : ' facts');
  el('query').textContent = result.query;
  el('audit').hidden = false;
  selected = result.issue;
  el('issue').hidden = !selected;
  if (selected) {
    el('title').textContent = selected.key + ' · ' + selected.title;
    el('failed').textContent = selected.failed;
    el('release').textContent = 'Fix shipped in v' + selected.fixed_in;
    el('fix').textContent = selected.fix;
    el('suggestion').hidden = !result.suggestion;
    el('suggestion').textContent = 'Hindsight suggestion — ' + (result.suggestion || '');
  }
  for (const item of result.facts) {
    const row = document.createElement('article');
    const source = document.createElement('strong');
    const copy = document.createElement('p');
    source.textContent = item.id;
    copy.textContent = item.text;
    row.append(source, copy);
    el('facts').append(row);
  }
  tell(result.warning || ('Recall complete · ' + result.mode), Boolean(result.warning));
}

el('form').addEventListener('input', clearReview);
el('form').onsubmit = event => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  data.reflect = el('reflect').checked;
  clearReview();
  run('Checking memory…', async () => show(await api('investigate', data)));
};
function write(route, data) {
  run('Saving to the selected memory store…', async () => {
    const reply = await api(route, data);
    clearReview();
    tell(reply.message);
  });
}
el('noteForm').onsubmit = event => {
  event.preventDefault();
  if (selected) write('note', {key:selected.key, note:el('note').value});
};
el('seed').onclick = () => write('history', {});
el('policy').onclick = () => write('policy', {});

run('Loading examples…', async () => {
  const state = await api('status');
  el('mode').textContent = state.mode;
  el('reflectBox').hidden = !state.remote;
  el('privacy').textContent = state.remote ? 'Use fictional data. Reports and saved notes go to the configured Hindsight bank.' : 'Synthetic examples · SQLite on this computer';
  const labels = ['Cart', 'Payment', 'Push alerts', 'Guest cart'];
  labels.forEach((name, index) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = name;
    btn.onclick = () => {
      clearReview();
      const guest = index === 3;
      el('report').value = state.examples[guest ? 0 : index].report;
      el('platform').value = 'Android';
      el('build').value = '2.5';
      el('account').value = guest ? 'guest' : 'signed in';
      el('minutes').value = guest ? '45' : '1';
      tell(name + ' example loaded.');
    };
    el('examples').append(btn);
    if (index === 0) btn.onclick();
  });
});
