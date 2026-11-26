/* Shared helpers: dates (UTC -> local), formatting, speech, toasts, theme colours. */
(function () {
  const { reactive } = Vue;

  const RESULT_META = {
    correct: { label: 'Correct', icon: 'bi-check-circle-fill' },
    spelling_error: { label: 'Spelling error', icon: 'bi-spellcheck' },
    similar_word_confusion: { label: 'Similar word confusion', icon: 'bi-shuffle' },
    wrong_meaning: { label: 'Wrong meaning', icon: 'bi-x-circle-fill' },
  };

  // Server sends UTC as ISO with Z, unix seconds, or legacy 'YYYY-MM-DD HH:MM:SS' (UTC).
  function toDate(v) {
    if (v === null || v === undefined || v === '') return null;
    if (typeof v === 'number') return new Date(v * 1000);
    let s = String(v);
    if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(s)) s = s.replace(' ', 'T') + 'Z';
    const d = new Date(s);
    return isNaN(d) ? null : d;
  }
  function fmtDateTime(v) {
    const d = toDate(v);
    return d ? d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—';
  }
  function fmtDate(v) {
    const d = toDate(v);
    return d ? d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '—';
  }
  function fmtDay(isoDate) { // 'YYYY-MM-DD' local day key -> 'Mon 24'
    const [y, m, d] = isoDate.split('-').map(Number);
    return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' });
  }
  function fmtShortDay(isoDate) {
    const [y, m, d] = isoDate.split('-').map(Number);
    return new Date(y, m - 1, d).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  }
  function relTime(v) {
    const d = toDate(v);
    if (!d) return '—';
    const diff = (d.getTime() - Date.now()) / 1000;
    const abs = Math.abs(diff);
    const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });
    if (abs < 60) return diff >= 0 ? 'in under a minute' : 'just now';
    if (abs < 3600) return rtf.format(Math.round(diff / 60), 'minute');
    if (abs < 86400) return rtf.format(Math.round(diff / 3600), 'hour');
    if (abs < 86400 * 45) return rtf.format(Math.round(diff / 86400), 'day');
    return rtf.format(Math.round(diff / (86400 * 30)), 'month');
  }
  function fmtDuration(sec) {
    if (sec === null || sec === undefined) return '—';
    if (sec < 60) return sec + 's';
    const m = Math.floor(sec / 60), s = sec % 60;
    if (m < 60) return m + 'm ' + (s ? s + 's' : '');
    return Math.floor(m / 60) + 'h ' + (m % 60) + 'm';
  }
  function pct(v) { return v === null || v === undefined ? '—' : (Math.round(v * 10) / 10) + '%'; }
  function plural(n, word) { return n + ' ' + word + (n === 1 ? '' : 's'); }
  function modeLabel(m) { return m === 'zh_to_en' ? '中文 → EN' : 'EN → 中文'; }

  // ---------- speech
  const speechSupported = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
  function speak(text) {
    if (!speechSupported || !text) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'en-US';
    u.rate = 0.9;
    window.speechSynthesis.speak(u);
  }

  // ---------- toasts
  const toasts = reactive({ items: [] });
  let toastId = 0;
  function toast(title, opts = {}) {
    const id = ++toastId;
    toasts.items.push({ id, title, text: opts.text || '', type: opts.type || 'info', icon: opts.icon || null });
    setTimeout(() => dismissToast(id), opts.timeout || 4500);
  }
  function dismissToast(id) {
    const i = toasts.items.findIndex(t => t.id === id);
    if (i >= 0) toasts.items.splice(i, 1);
  }
  function announceAchievements(list) {
    (list || []).forEach(a => toast('Achievement unlocked: ' + a.title, { text: a.description, type: 'success', icon: a.icon || 'bi-trophy', timeout: 6500 }));
  }

  // ---------- theme colours (read from CSS variables so charts follow the theme)
  function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

  // ---------- example sentence masking
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  function blankWord(sentence, word) {
    if (!sentence || !word) return escapeHtml(sentence || '');
    const re = new RegExp('\\b' + escapeRe(word) + '[a-z]*\\b', 'gi');
    return escapeHtml(sentence).replace(re, '<span class="blank" aria-label="blank"></span>');
  }

  window.LU = {
    RESULT_META, toDate, fmtDateTime, fmtDate, fmtDay, fmtShortDay, relTime, fmtDuration, pct, plural, modeLabel,
    speechSupported, speak, toasts, toast, dismissToast, announceAchievements, cssVar, escapeHtml, blankWord,
  };
})();
