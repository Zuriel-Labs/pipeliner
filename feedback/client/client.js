'use strict';
(() => {
  const el = id => document.getElementById(id);
  const form = el('form'), review = el('review'), dialog = el('dialog'), status = el('status');
  const unavailable = 'Report could not be submitted. Please try again later.';
  let pending = null;
  el('attachment-label').hidden = form.dataset.textAttachment !== 'yes';
  review.disabled = false;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (review.disabled) return;
    review.disabled = true;
    status.textContent = '';
    try {
      const url = new URL(form.dataset.endpoint, location.href);
      if ((url.protocol !== 'https:' && !(url.protocol === 'http:' && ['localhost','127.0.0.1','[::1]'].includes(url.hostname))) ||
          url.username || url.password || url.search || url.hash || !/\/feedback\/(beta|stable)$/.test(url.pathname)) throw Error();
      const data = {text: el('report').value, version: form.dataset.version || 'Unknown', build: form.dataset.build || 'Unknown'};
      if (!data.text.trim() || new TextEncoder().encode(data.text).length > 12000) {
        status.textContent = 'Enter a report of up to 12,000 UTF-8 bytes.'; return;
      }
      if (el('system').checked) data.system = {approved:true, platform:navigator.platform || 'Unknown'};
      const file = !el('attachment-label').hidden && el('attachment').files[0];
      if (file) {
        try {
          if (file.size > 8192) throw Error();
          data.attachment = new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer());
          if (!data.attachment.trim() || /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(data.attachment)) throw Error();
        } catch { status.textContent = 'Choose a nonempty UTF-8 text file of up to 8 KiB.'; return; }
      }
      // A single immutable serialization drives both confirmation and delivery.
      pending = {url:url.href, body:JSON.stringify(data, null, 2)};
      el('destination').textContent = `Destination: ${pending.url}`;
      el('preview').textContent = pending.body;
      dialog.showModal();
    } catch { pending = null; status.textContent = unavailable; }
    finally { if (!pending) review.disabled = false; }
  });
  function discard() {
    pending = null; el('preview').textContent = ''; review.disabled = false;
  }
  el('cancel').addEventListener('click', () => { discard(); dialog.close(); });
  dialog.addEventListener('cancel', discard);
  el('send').addEventListener('click', async () => {
    if (!pending) return;
    const {url, body} = pending;
    pending = null;
    dialog.close(); el('preview').textContent = '';
    const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 30000);
    try {
      const res = await fetch(url, {method:'POST', body, headers:{'Content-Type':'application/json'},
        credentials:'omit', cache:'no-store', referrerPolicy:'no-referrer', redirect:'error', signal:controller.signal});
      if (res.status !== 201 || (await res.json()).message !== 'Feedback received.') throw Error();
      form.reset(); status.textContent = 'Feedback received.';
    } catch { status.textContent = unavailable; }
    finally { clearTimeout(timer); review.disabled = false; }
  });
})();
