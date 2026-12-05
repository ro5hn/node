// WebSocket link to server.js. Reconnects forever; pages keep working (standalone) while offline.
export function connect(hello, onMessage, wsPath = '/ws') {
  const key = new URLSearchParams(location.search).get('key') || undefined;
  const url = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${wsPath}`;
  let ws = null;
  let delay = 1000;
  const link = { online: false, denied: false, send(msg) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(msg)); } };
  const open = () => {
    try {
      ws = new WebSocket(url);
    } catch {
      setTimeout(open, delay);
      return;
    }
    ws.onopen = () => {
      link.online = true;
      link.denied = false;
      delay = 1000;
      link.send({ type: 'hello', key, ...hello() });
    };
    ws.onmessage = (e) => {
      try {
        const m = JSON.parse(e.data);
        if (m.type === 'denied') link.denied = true;
        onMessage(m);
      } catch (err) {
        console.warn('bad message', err);
      }
    };
    ws.onclose = () => {
      link.online = false;
      setTimeout(open, delay);
      delay = Math.min(delay * 2, 10000);
    };
  };
  open();
  return link;
}

export function decodeThumb(b64) {
  const s = atob(b64);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

export function encodeThumb(bytes) {
  let s = '';
  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  return btoa(s);
}
