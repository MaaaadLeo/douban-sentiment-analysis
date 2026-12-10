if (location.origin === 'http://127.0.0.1:8767' && location.pathname === '/' && window === top) {
  const params = new URLSearchParams(location.search);
  chrome.runtime.sendMessage({type:'open-live-report', query:params.get('q') || ''});
}
