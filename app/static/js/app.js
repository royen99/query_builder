let SCHEMA = null;

// UI refs
const tablesGrid = document.getElementById('tablesGrid');
const fromSel = document.getElementById('fromTable');
const reloadBtn = document.getElementById('reloadSchema');

const joinToggle = document.getElementById('joinToggle');
const joinTypeSel = document.getElementById('joinType');
const joinList = document.getElementById('joinList');
const joinHint = document.getElementById('joinHint');

const selectedCols = document.getElementById('selectedCols');
const clearSel = document.getElementById('clearSel');
const clearJoins = document.getElementById('clearJoins');

const filtersTA = document.getElementById('filters');
const orderByIn = document.getElementById('orderBy');
const limitIn = document.getElementById('limit');
const paramKeys = document.getElementById('paramKeys');
const paramVals = document.getElementById('paramVals');

const sqlOut = document.getElementById('sqlOut');
const btnBuild = document.getElementById('btnBuild');
const btnRun = document.getElementById('btnRun');
const resultsTbl = document.getElementById('results');
const resultInfo = document.getElementById('resultInfo');

// State
let selection = [];    // [{table, column}]
let manualJoins = [];  // [{from, fromCol, to, toCol, type}]
let joinMode = false;
let pendingJoin = null; // {table, column}

function opt(el, v, t){ const o=document.createElement('option'); o.value=v; o.textContent=t||v; el.appendChild(o); }
function li(text){ const n=document.createElement('li'); n.textContent=text; return n; }
function uniqPush(arr, item, keyFn){
  const k = keyFn(item);
  if (!arr.some(x => keyFn(x) === k)) arr.push(item);
}

async function loadSchema() {
  const r = await fetch('/api/schema');
  SCHEMA = await r.json();
  renderTables();
  fillFromOptions();
}

function fillFromOptions() {
  fromSel.innerHTML = '';
  opt(fromSel, '', '-- choose base table --');
  Object.keys(SCHEMA.tables).sort().forEach(t => opt(fromSel, t));
}

function renderTables() {
  tablesGrid.innerHTML = '';
  const tables = Object.keys(SCHEMA.tables).sort();

  tables.forEach(t => {
    const t0 = t.split('.').slice(-1)[0];

    const card = document.createElement('div');
    card.className = 'border rounded-lg p-2 min-w-[240px]';

    const header = document.createElement('div');
    header.className = 'flex items-center justify-between gap-2 mb-2';
    const title = document.createElement('div');
    title.className = 'font-medium';
    title.textContent = t;
    const setBase = document.createElement('button');
    setBase.className = 'text-xs px-2 py-1 rounded border hover:bg-neutral-50';
    setBase.textContent = 'Set as base';
    setBase.onclick = () => { fromSel.value = t; };
    header.appendChild(title); header.appendChild(setBase);

    const list = document.createElement('div');
    list.className = 'space-y-1 max-h-[380px] overflow-auto';

    const cols = SCHEMA.tables[t].columns;
    const pkset = new Set(SCHEMA.tables[t].pk || []);
    const idxs  = SCHEMA.tables[t].indexes || [];

    cols.forEach(c => {
      const row = document.createElement('div');
      row.className = 'flex items-center justify-between gap-2 group';

      const left = document.createElement('div');
      left.className = 'flex items-center gap-2';

      const chk = document.createElement('input');
      chk.type = 'checkbox';
      chk.className = 'cursor-pointer';
      chk.onchange = () => {
        if (chk.checked) {
          uniqPush(selection, { table: t, column: c.name }, x => `${x.table}::${x.column}`);
          selectedCols.appendChild(li(`${t0}.${c.name}`));
          if (!fromSel.value) fromSel.value = t;
        } else {
          selection = selection.filter(s => !(s.table===t && s.column===c.name));
          Array.from(selectedCols.children).forEach(li => {
            if (li.textContent === `${t0}.${c.name}`) li.remove();
          });
        }
      };

      const label = document.createElement('button');
      label.className = 'text-left hover:text-brand';
      label.textContent = `${c.name} : ${c.type}`;
      label.onclick = () => {
        if (!joinMode) {
          chk.click();
          return;
        }
        // JOIN MODE
        const here = { table: t, column: c.name };
        if (!pendingJoin) {
          pendingJoin = here;
          joinHint.textContent = `Picked ${t0}.${c.name} — now click the matching column in another table`;
        } else {
          // create join
          if (pendingJoin.table === here.table && pendingJoin.column === here.column) {
            pendingJoin = null;
            joinHint.textContent = '';
            return;
          }
          const a = pendingJoin, b = here;
          const type = joinTypeSel.value || 'INNER';
          // prefer {from} to be the one already in the chain (base or already joined); fallback to a
          let from = a, to = b;
          const usedTables = new Set([fromSel.value, ...manualJoins.flatMap(j => [j.from, j.to])]);
          if (usedTables.has(b.table) && !usedTables.has(a.table)) { from = b; to = a; }
          manualJoins.push({
            from: from.table, fromCol: from.column,
            to: to.table, toCol: to.column, type
          });
          const liNode = document.createElement('li');
          liNode.innerHTML = `${from.table}.${from.column} = ${to.table}.${to.column} <span class="text-xs text-neutral-500">(${type})</span> <button class="ml-2 text-xs text-brand">✕</button>`;
          const idx = manualJoins.length - 1;
          liNode.querySelector('button').onclick = () => {
            manualJoins.splice(idx,1);
            liNode.remove();
          };
          joinList.appendChild(liNode);
          pendingJoin = null;
          joinHint.textContent = 'Join added';
          // auto-select both columns for convenience
          if (!selection.find(s => s.table===a.table && s.column===a.column)) selection.push(a);
          if (!selection.find(s => s.table===b.table && s.column===b.column)) selection.push(b);
        }
      };

      left.appendChild(chk);
      left.appendChild(label);

      const badges = document.createElement('div');
      badges.className = 'flex items-center gap-1';
      if (pkset.has(c.name)) {
        const b = document.createElement('span'); b.className = 'badge-pk'; b.textContent = 'PK'; badges.appendChild(b);
      }
      if (idxs.some(ix => (ix.columns||[]).includes(c.name))) {
        const b = document.createElement('span'); b.className = 'badge-idx'; b.textContent = 'IDX'; badges.appendChild(b);
      }

      row.appendChild(left);
      row.appendChild(badges);
      list.appendChild(row);
    });

    card.appendChild(header);
    card.appendChild(list);
    tablesGrid.appendChild(card);
  });
}

reloadBtn.addEventListener('click', loadSchema);
clearSel.addEventListener('click', () => { selection = []; selectedCols.innerHTML = ''; });
clearJoins.addEventListener('click', () => { manualJoins = []; joinList.innerHTML = ''; });
fromSel.addEventListener('change', () => { /* keep user choice */ });

joinToggle.addEventListener('click', () => {
  joinMode = !joinMode;
  joinToggle.textContent = joinMode ? 'ON' : 'OFF';
  joinToggle.className = `px-3 py-1 rounded border ${joinMode ? 'bg-emerald-100 border-emerald-300' : 'bg-neutral-50 hover:bg-neutral-100'}`;
  pendingJoin = null;
  joinHint.textContent = joinMode ? 'Click a column (A), then the matching column (B).' : '';
});

btnBuild.addEventListener('click', async () => {
  const base = fromSel.value;
  if (!base) { sqlOut.textContent = 'Pick a base table first.'; return; }

  const filters = (filtersTA.value || '')
    .split('\n').map(s => s.trim()).filter(Boolean)
    .map(expr => ({ expr }));

  const orderBy = (orderByIn.value || '').trim()
    ? [{ expr: orderByIn.value.trim() }] : [];

  const payload = {
    select: selection,
    from: base,
    manualJoins,
    // you can still add FK auto-joins if desired via `joins: [{to:"schema.table"}]`
    filters,
    orderBy,
    limit: parseInt(limitIn.value || '200', 10)
  };

  const r = await fetch('/api/build-sql', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(payload)
  });
  const j = await r.json();
  sqlOut.textContent = j.sql || j.error || '(no output)';
});

btnRun.addEventListener('click', async () => {
  const sql = sqlOut.textContent.trim();
  if (!sql) return;

  const keys = (paramKeys.value || '').split(',').map(s=>s.trim()).filter(Boolean);
  const vals = (paramVals.value || '').split(',').map(s=>s.trim());
  const params = {};
  keys.forEach((k,i) => params[':'+k] = vals[i] ?? null);

  const r = await fetch('/api/run', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ sql, params })
  });
  const j = await r.json();

  if (j.error) {
    resultInfo.textContent = j.error;
    resultsTbl.tHead.innerHTML = '';
    resultsTbl.tBodies[0].innerHTML = '';
    return;
  }
  resultInfo.textContent = `Rows: ${j.count}`;

  const rows = j.rows || [];
  if (!rows.length) {
    resultsTbl.tHead.innerHTML = '';
    resultsTbl.tBodies[0].innerHTML = '';
    return;
  }
  const cols = Object.keys(rows[0]);

  // header
  const th = document.createElement('thead');
  const hr = document.createElement('tr');
  cols.forEach(c => {
    const h = document.createElement('th');
    h.className = 'text-left border-b px-2 py-1';
    h.textContent = c;
    hr.appendChild(h);
  });
  th.appendChild(hr);
  resultsTbl.tHead.innerHTML = '';
  resultsTbl.tHead.replaceWith(th);

  // body
  const tb = document.createElement('tbody');
  rows.forEach(rw => {
    const tr = document.createElement('tr');
    cols.forEach(c => {
      const td = document.createElement('td');
      td.className = 'border-b px-2 py-1 align-top';
      let v = rw[c];
      if (v === null || v === undefined) v = '';
      td.textContent = String(v);
      tr.appendChild(td);
    });
    tb.appendChild(tr);
  });
  resultsTbl.tBodies[0].innerHTML = '';
  resultsTbl.tBodies[0].replaceWith(tb);
});

// init
loadSchema();
