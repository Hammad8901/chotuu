// Same origin as the page: the dev server proxies /api and /ws/chat to the backend (see setupProxy.js).
// Works for http://localhost:3000, http://<ip>:3000 and https://chotuu.local alike.
export const API_BASE = '';
export const WS_URL = `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws/chat`;
