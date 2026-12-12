function show() {
  chrome.runtime.sendMessage('status', (r) => {
    const s = (r && r.status) || 'not running';
    document.getElementById('status').className = s === 'connected' ? 'on' : '';
    document.getElementById('text').textContent = s === 'connected'
      ? `Connected to Chotuu${r.tabs.length ? ` · working in ${r.tabs.length} tab(s)` : ''}` : s;
  });
}
document.getElementById('retry').onclick = () => chrome.runtime.sendMessage('reconnect', () => setTimeout(show, 1500));
show();
