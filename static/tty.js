(() => {
  const login = document.getElementById('login'), form = document.getElementById('login-form');
  const password = document.getElementById('password'), error = document.getElementById('error');
  const terminalHost = document.getElementById('terminal'), status = document.getElementById('status');
  const reconnect = document.getElementById('reconnect'), logout = document.getElementById('logout');
  let term, fit, socket;
  function setStatus(v) { status.textContent = v; }
  async function checkAuth() {
    try { const r = await fetch('/tty/auth', {credentials:'same-origin',cache:'no-store'}); if ((await r.json()).authenticated) openTerminal(); } catch (_) {}
  }
  form.addEventListener('submit', async e => {
    e.preventDefault(); error.textContent = '';
    try {
      const r = await fetch('/tty/login', {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:password.value})});
      const data = await r.json(); if (!r.ok) throw new Error(data.error || 'Authentication failed.');
      password.value = ''; openTerminal();
    } catch (e) { error.textContent = e.message; }
  });
  function openTerminal() {
    login.hidden = true; terminalHost.hidden = false; reconnect.hidden = true; logout.hidden = false;
    if (!term) {
      term = new Terminal({cursorBlink:true,convertEol:false,scrollback:5000,fontFamily:'ui-monospace, SFMono-Regular, Consolas, monospace',fontSize:13,theme:{background:'#101113',foreground:'#e5e7eb',cursor:'#e5e7eb',selectionBackground:'#444a55'}});
      fit = new FitAddon.FitAddon(); term.loadAddon(fit); term.open(terminalHost);
      term.onData(data => { if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({type:'input',data})); });
      window.addEventListener('resize', sendSize);
    }
    fit.fit(); connect();
  }
  function sendSize() {
    if (fit) fit.fit();
    if (socket && socket.readyState === WebSocket.OPEN && term) socket.send(JSON.stringify({type:'resize',rows:term.rows,cols:term.cols}));
  }
  function connect() {
    if (socket && socket.readyState === WebSocket.OPEN) socket.close();
    const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:';
    socket = new WebSocket(scheme + '//' + location.host + '/tty/ws'); setStatus('Connecting…');
    socket.onopen = () => { setStatus('Connected'); reconnect.hidden = true; term.focus(); sendSize(); };
    socket.onmessage = e => { try { const m = JSON.parse(e.data); if (m.type === 'output') term.write(m.data); else if (m.type === 'error') term.write('\r\n\x1b[31m' + m.data + '\x1b[0m\r\n'); } catch (_) {} };
    socket.onclose = () => { setStatus('Disconnected'); reconnect.hidden = false; };
    socket.onerror = () => setStatus('Connection error');
  }
  reconnect.addEventListener('click', connect);
  logout.addEventListener('click', async () => {
    if (socket) socket.close(); await fetch('/tty/logout',{method:'POST',credentials:'same-origin'});
    terminalHost.hidden = true; login.hidden = false; logout.hidden = true; setStatus('Locked');
  });
  checkAuth();
})();