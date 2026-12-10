'use strict';

const $ = id => document.getElementById(id);
let records = [], schemas = {}, selected = null, disposePreview = () => {};
let busy = false;
const checkedScans = new Set();
const statusLabel = status => ({Pending: 'Needs review', 'Auto-approved': 'Auto-approved', Verified: 'Verified'})[status] || status;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function request(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let data;
    try { data = await response.json(); } catch {}
    throw new Error(typeof data?.detail === 'string' ? data.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

function message(text, error = false) {
  $('message').textContent = text;
  $('message').className = error ? 'error' : '';
}

async function refresh() {
  records = await request('/api/documents');
  const pending = records.filter(record => record.status === 'Pending').length;
  $('counts').textContent = records.length ? `${records.length} total · ${pending} need review · ${records.length - pending} saved` : 'No documents yet';
  const picker = $('documents');
  picker.replaceChildren();
  picker.disabled = !records.length;
  if (!records.length) picker.append(el('option', 'Upload a document to begin'));
  for (const record of records) {
    const option = el('option', `${record.filename} · ${statusLabel(record.status)} (#${record.id})`);
    option.value = record.id;
    picker.append(option);
  }
  for (const id of checkedScans) if (!records.some(record => record.id === id)) checkedScans.delete(id);
  renderScanList();
  if (records.length) show(records.find(record => record.id === selected) || records[0]);
  else {
    selected = null; disposePreview();
    $('detail').replaceChildren(el('p', 'Your document and extracted details will appear here.', 'empty'));
  }
}

function updateSelection() {
  $('delete-selected').textContent = `Delete selected (${checkedScans.size})`;
  $('delete-selected').disabled = busy || !checkedScans.size;
  $('select-all').disabled = busy || !records.length;
  $('select-all').checked = !!records.length && checkedScans.size === records.length;
  $('select-all').indeterminate = checkedScans.size > 0 && checkedScans.size < records.length;
}

function renderScanList() {
  const list = $('scan-list'); list.replaceChildren();
  if (!records.length) list.append(el('p', 'No scans to manage.', 'muted'));
  for (const record of records) {
    const row = el('div', undefined, 'scan-row'), label = el('label', undefined, 'check');
    const checkbox = el('input'); checkbox.type = 'checkbox'; checkbox.checked = checkedScans.has(record.id); checkbox.disabled = busy;
    checkbox.onchange = () => { if (checkbox.checked) checkedScans.add(record.id); else checkedScans.delete(record.id); updateSelection(); };
    label.append(checkbox, el('span', `${record.filename} (#${record.id}) · ${statusLabel(record.status)}`));
    const open = el('button', 'Open', 'secondary'); open.type = 'button'; open.disabled = busy;
    open.onclick = () => show(record);
    row.append(label, open); list.append(row);
  }
  updateSelection();
}

function setBusy(value) {
  busy = value;
  $('process').disabled = value; $('file').disabled = value;
  $('documents').disabled = value || !records.length;
  document.querySelectorAll('#detail button, #detail input, #detail select, #detail textarea').forEach(node => {
    if (value) { node.dataset.wasDisabled = String(node.disabled); node.disabled = true; }
    else if (node.dataset.wasDisabled !== undefined) { node.disabled = node.dataset.wasDisabled === 'true'; delete node.dataset.wasDisabled; }
  });
  if (!value) document.querySelectorAll('#detail .danger').forEach(node => { node.disabled = false; });
  renderScanList();
}

async function deleteScans(ids) {
  if (busy || !ids.length) return;
  if (ids.length > 500) { message('Select at most 500 scans per deletion.', true); return; }
  const name = ids.length === 1 ? records.find(record => record.id === ids[0])?.filename : `${ids.length} scans`;
  if (!window.confirm(`Delete ${name}? The original, extracted data and review history will be removed. There is no undo.`)) return;
  setBusy(true);
  try {
    const result = await request(ids.length === 1 ? `/api/documents/${ids[0]}` : '/api/documents/delete', {
      method: ids.length === 1 ? 'DELETE' : 'POST',
      ...(ids.length > 1 ? {headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ids})} : {})
    });
    await refresh(); message(`Deleted ${result.count} scan${result.count === 1 ? '' : 's'}.`);
  } catch (error) { message(error.message, true); }
  finally { setBusy(false); }
}

$('select-all').onchange = () => {
  checkedScans.clear();
  if ($('select-all').checked) for (const record of records) checkedScans.add(record.id);
  renderScanList();
};
$('delete-selected').onclick = () => deleteScans([...checkedScans]);
$('export-scope').onchange = () => {
  for (const format of ['csv', 'xlsx', 'json']) $('export-' + format).href = `/api/export/${format}?scope=${$('export-scope').value}`;
};

function addPreview(container, record) {
  const image = el('img');
  image.alt = `Original document: ${record.filename}`;
  const pager = el('div', undefined, 'pager');
  const previous = el('button', 'Previous'), next = el('button', 'Next'), label = el('span', 'Loading…');
  previous.type = next.type = 'button';
  previous.disabled = next.disabled = true;
  pager.append(previous, label, next);
  container.append(el('h3', 'Original document'), image, pager);
  let page = 1, count = 1, objectURL = null;
  const controller = new AbortController();
  disposePreview = () => { controller.abort(); if (objectURL) URL.revokeObjectURL(objectURL); };
  async function loadPage() {
    previous.disabled = next.disabled = true;
    try {
      const response = await fetch(`/api/documents/${record.id}/source?page=${page}`, {signal: controller.signal});
      if (!response.ok) throw new Error('Preview unavailable');
      const blob = await response.blob();
      if (controller.signal.aborted) return;
      count = Number(response.headers.get('X-Page-Count')) || 1;
      if (objectURL) URL.revokeObjectURL(objectURL);
      objectURL = URL.createObjectURL(blob);
      image.src = objectURL;
      label.textContent = `Page ${page} of ${count}`;
      pager.hidden = count === 1;
      previous.disabled = page <= 1;
      next.disabled = page >= count;
    } catch (error) {
      if (error.name === 'AbortError') return;
      image.remove();
      pager.replaceChildren(el('p', 'Preview unavailable. Open the extracted text below.', 'muted'));
    }
  }
  previous.onclick = () => { if (page > 1) { page--; loadPage(); } };
  next.onclick = () => { if (page < count) { page++; loadPage(); } };
  loadPage();
  const text = el('details');
  text.append(el('summary', 'View extracted text'), el('pre', record.raw_text));
  container.append(text);
}

function addTechnicalDetails(container, record) {
  const confidence = record.confidence || {};
  const details = el('details', undefined, 'technical');
  details.append(el('summary', 'Processing details'));
  details.append(el('p', `Method: ${record.method} · Source: ${record.source}`, 'muted'));
  details.append(el('p', `Initial score: ${confidence.overall ?? '—'}/100 · Classification: ${confidence.classification ?? '—'}/100 · Threshold: ${confidence.threshold ?? '—'}`, 'muted'));
  details.append(el('p', 'Scores are evidence heuristics, not probabilities. They are not recalculated after manual verification.', 'muted'));
  details.append(el('pre', JSON.stringify(confidence.fields || {}, null, 2)));
  const history = el('details');
  history.append(el('summary', 'Review history'));
  let loaded = false;
  history.ontoggle = async () => {
    if (!history.open || loaded) return;
    loaded = true;
    try {
      const entries = await request(`/api/documents/${record.id}/audit`);
      for (const entry of entries) {
        history.append(el('p', `${entry.event} · ${new Date(entry.created).toLocaleString()}`, 'muted'));
        history.append(el('pre', JSON.stringify(entry.detail, null, 2)));
      }
    } catch (error) { loaded = false; history.append(el('p', error.message, 'error')); }
  };
  details.append(history);
  container.append(details);
}

function show(record) {
  disposePreview();
  selected = record.id;
  $('documents').value = record.id;
  const detail = $('detail');
  detail.replaceChildren();
  const pending = record.status === 'Pending', confidence = record.confidence || {};
  const heading = el('div', undefined, 'result-heading'), title = el('div');
  title.append(el('h3', record.filename), el('p', `${record.category} · ${record.method}`, 'muted'));
  heading.append(title, el('span', statusLabel(record.status), 'status' + (pending ? ' pending' : '')));
  detail.append(heading);
  const remove = el('button', 'Delete this scan', 'danger'); remove.type = 'button'; remove.disabled = busy;
  remove.onclick = () => deleteScans([record.id]); detail.append(remove);
  if (record.warning) detail.append(el('p', record.warning, 'error'));
  if (pending) {
    const notice = el('div', undefined, 'review-info');
    notice.append(el('p', 'Check the details before saving.'));
    if (confidence.reasons?.length) {
      const reasons = el('ul');
      for (const reason of confidence.reasons) reasons.append(el('li', reason));
      notice.append(reasons);
    }
    detail.append(notice);
  }
  const layout = el('div', undefined, 'inspect'), source = el('div', undefined, 'sourceview');
  const form = el('form', undefined, 'review-form');
  layout.append(source, form); detail.append(layout);
  addPreview(source, record);
  form.append(el('h3', 'Extracted details'));
  const categoryLabel = el('label', 'Document type'), category = el('select');
  category.id = 'result-category'; categoryLabel.htmlFor = category.id; category.disabled = !pending;
  for (const name of Object.keys(schemas)) {
    const option = el('option', name); option.value = name; category.append(option);
  }
  category.value = record.category;
  form.append(categoryLabel, category);
  const fields = el('div', undefined, 'fieldgrid'); form.append(fields);
  function renderFields(values) {
    fields.replaceChildren();
    for (const [index, key] of schemas[category.value].entries()) {
      const originalCategory = category.value === record.category;
      const issues = originalCategory ? confidence.issues?.[key] : null;
      const score = originalCategory ? confidence.fields?.[key] : undefined;
      const flagged = pending && (issues?.length || (score !== undefined && score < (confidence.threshold || 90)));
      const label = el('label', undefined, flagged ? 'flagged' : ''); label.append(el('span', key));
      const input = el('input');
      input.name = key; input.value = values[key] || ''; input.maxLength = 1000; input.readOnly = !pending;
      label.append(input);
      if (flagged) {
        const issue = el('small', issues?.join('; ') || 'Check this value against the original.');
        issue.id = `field-issue-${index}`; input.setAttribute('aria-describedby', issue.id); label.append(issue);
      }
      fields.append(label);
    }
  }
  renderFields(record.fields);
  const drafts = new Map([[record.category, {...record.fields}]]);
  let previousCategory = record.category;
  category.onchange = () => {
    drafts.set(previousCategory, Object.fromEntries(new FormData(form)));
    renderFields(drafts.get(category.value) || {}); previousCategory = category.value;
  };
  if (pending) {
    form.append(el('p', 'Compare with the original. Leave unavailable details blank.', 'muted'));
    const noteLabel = el('label', 'Review note (optional)'), note = el('textarea');
    note.id = 'review-note'; noteLabel.htmlFor = note.id; note.maxLength = 1000;
    form.append(noteLabel, note);
    const confirm = el('input'); confirm.type = 'checkbox'; confirm.required = true;
    const check = el('label', undefined, 'check'); check.append(confirm, 'I checked the original document and the details.');
    const save = el('button', 'Verify and save'); save.type = 'submit'; form.append(check, save);
    form.onsubmit = async event => {
      event.preventDefault();
      if (busy || !form.reportValidity()) return;
      setBusy(true);
      save.disabled = true;
      const selectedCategory = category.value, values = Object.fromEntries(new FormData(form));
      try {
        await request(`/api/documents/${record.id}/verify`, {
          method: 'PUT', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({category: selectedCategory, fields: values, note: note.value})
        });
        await refresh(); message('Document verified and saved. It is now included in exports.');
      } catch (error) { message(error.message, true); }
      finally { setBusy(false); save.disabled = false; }
    };
  } else form.append(el('p', 'Saved. This document is included in exports.', 'release-note'));
  addTechnicalDetails(detail, record);
}

$('documents').onchange = () => {
  const record = records.find(record => record.id === Number($('documents').value));
  if (record) show(record);
};

$('upload').onsubmit = async event => {
  event.preventDefault();
  const files = [...$('file').files]; if (busy || !files.length) return;
  const useAI = $('ai').checked;
  setBusy(true); $('process').textContent = 'Processing…';
  $('upload-results').replaceChildren();
  let succeeded = 0;
  try {
    for (const [index, file] of files.entries()) {
      message(`Processing ${index + 1} of ${files.length}: ${file.name}`);
      const outcome = el('li', `${file.name}: processing…`); $('upload-results').append(outcome);
      try {
        if (file.size > 10 * 1024 * 1024) throw new Error('File exceeds 10 MB.');
        const data = new FormData(); data.append('file', file); data.append('use_ai', useAI);
        const record = await request('/api/documents', {method: 'POST', body: data});
        selected = record.id; succeeded++;
        outcome.textContent = `${file.name}: ${statusLabel(record.status)}`;
      } catch (error) { outcome.textContent = `${file.name}: ${error.message}`; outcome.className = 'error'; }
    }
    await refresh();
    message(`${succeeded} of ${files.length} files processed. ${files.length - succeeded} failed. Check each result below.`, succeeded < files.length);
    $('file').value = '';
    if (succeeded) $('result-heading').scrollIntoView({behavior: 'smooth', block: 'start'});
  } catch (error) { message(error.message, true); }
  finally { setBusy(false); $('process').textContent = 'Process documents'; }
};

(async () => {
  try {
    const config = await request('/api/config'); schemas = config.schemas;
    $('ai').disabled = !config.groq_configured;
    $('config').textContent = config.groq_configured
      ? 'Optional. Sends the extracted text to Groq. Leave off to use local rules.'
      : 'Local rules are ready. Configure a Groq key to enable AI.';
    await refresh();
  } catch (error) { message(error.message, true); }
})();
