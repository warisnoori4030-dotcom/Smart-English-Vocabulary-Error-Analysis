/* Fetch wrapper: sends the client's UTC offset, parses JSON errors into ApiError. */
(function () {
  class ApiError extends Error {
    constructor(status, code, message) { super(message); this.status = status; this.code = code; }
  }

  async function request(method, url, body) {
    const headers = { 'X-TZ-Offset': String(-new Date().getTimezoneOffset()), 'Accept': 'application/json' };
    const opts = { method, headers };
    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(url, opts);
    } catch (e) {
      throw new ApiError(0, 'network_error', 'Cannot reach the server. Is it still running?');
    }
    let data = null;
    const text = await res.text();
    if (text) {
      try { data = JSON.parse(text); } catch (e) { data = null; }
    }
    if (!res.ok) {
      const err = data && data.error;
      throw new ApiError(res.status, err ? err.code : 'http_' + res.status,
        err ? err.message : 'Request failed (' + res.status + ').');
    }
    return data;
  }

  function qs(params) {
    const p = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== false) p.set(k, v === true ? '1' : v);
    });
    const s = p.toString();
    return s ? '?' + s : '';
  }

  const unwrap = r => (r && Object.prototype.hasOwnProperty.call(r, 'data') ? r.data : r);

  window.API = {
    ApiError,
    get: (url, params) => request('GET', url + qs(params)).then(unwrap),
    getRaw: (url, params) => request('GET', url + qs(params)),
    post: (url, body) => request('POST', url, body === undefined ? {} : body).then(unwrap),
    postRaw: (url, body) => request('POST', url, body === undefined ? {} : body),
    put: (url, body) => request('PUT', url, body).then(unwrap),
    del: url => request('DELETE', url).then(unwrap),
  };
})();
