// DEVELOPERS ONLY. Normally Chotuu serves the built app itself on http://localhost:3000 (see backend/main.py,
// serve_app). For live-reload development: keep Chotuu running, then start the dev server on another port:
//   cd F:\local_ai_system\frontend && set PORT=3001 && npm start
// and open http://localhost:3001. This file forwards its /api and /ws/chat calls to Chotuu on 3000.
// xfwd adds X-Forwarded-For so the backend still knows who the real client is.
const { createProxyMiddleware } = require('http-proxy-middleware');

const BACKEND = 'http://127.0.0.1:3000';

module.exports = function (app) {
  app.use('/api', createProxyMiddleware({ target: BACKEND, xfwd: true }));
  // Mounted at the root with a path filter (not app.use('/ws/chat', ...)): http-proxy-middleware only hooks
  // the server's WebSocket "upgrade" event once a normal request has passed through it.
  app.use(createProxyMiddleware('/ws/chat', { target: BACKEND, ws: true, xfwd: true }));
};
