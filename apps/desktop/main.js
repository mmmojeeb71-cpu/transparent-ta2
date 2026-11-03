// غلاف Electron: يفتح الموقع مباشرة عند أول تشغيل. عنوان الموقع في config.json
// (يمكن تجاوزه بمتغير البيئة TTA_URL أو بملف config.json في مجلد بيانات المستخدم).
const { app, BrowserWindow, shell, session, Menu, screen } = require('electron');
const path = require('path');
const fs = require('fs');

function readJson(p) { try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch (e) { return {}; } }
const cfg = Object.assign({ url: 'https://transparent-ta2.onrender.com', startPath: '/welcome?source=app' },
  readJson(path.join(__dirname, 'config.json')), readJson(path.join(app.getPath('userData'), 'config.json')));
if (process.env.TTA_URL) cfg.url = process.env.TTA_URL;
const BASE = cfg.url.replace(/\/+$/, '');
const HOST = new URL(BASE).host;
const stateFile = path.join(app.getPath('userData'), 'window.json');

if (!app.requestSingleInstanceLock()) { app.quit(); }
let win = null;

function loadState() {
  const d = screen.getPrimaryDisplay().workAreaSize, s = readJson(stateFile);
  return { width: Math.min(s.width || 1280, d.width), height: Math.min(s.height || 820, d.height), x: s.x, y: s.y, max: !!s.max };
}
function saveState() {
  if (!win) return;
  const b = win.getNormalBounds(); fs.writeFile(stateFile, JSON.stringify({ ...b, max: win.isMaximized() }), () => {});
}
function internal(u) { try { return new URL(u).host === HOST; } catch (e) { return false; } }
function start() { win.loadURL(BASE + cfg.startPath).catch(() => {}); }

function create() {
  const st = loadState();
  win = new BrowserWindow({
    width: st.width, height: st.height, x: st.x, y: st.y, minWidth: 380, minHeight: 560,
    backgroundColor: '#faf7ff', title: 'Transparent TA', autoHideMenuBar: true,
    icon: path.join(__dirname, 'build', 'icon.png'),
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true, spellcheck: false }
  });
  if (st.max) win.maximize();
  win.webContents.setUserAgent(win.webContents.getUserAgent().replace(/ Electron\/\S+/, '') + ' TTAApp/1.0 Desktop');
  win.webContents.setWindowOpenHandler(({ url }) => { if (internal(url)) return { action: 'allow' }; shell.openExternal(url); return { action: 'deny' }; });
  win.webContents.on('will-navigate', (e, url) => { if (url.startsWith('file:')) return; if (!internal(url)) { e.preventDefault(); shell.openExternal(url); } });
  win.webContents.on('did-fail-load', (e, code, desc, url, main) => {
    if (main && code !== -3) win.loadFile(path.join(__dirname, 'offline.html'), { query: { u: BASE + cfg.startPath } });
  });
  win.on('close', saveState); win.on('closed', () => { win = null; });
  start();
}

app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
app.whenReady().then(() => {
  session.defaultSession.setPermissionRequestHandler((wc, perm, cb) => cb(['media', 'fullscreen', 'clipboard-sanitized-write', 'notifications'].includes(perm) && internal(wc.getURL())));
  session.defaultSession.on('will-download', (e, item) => { /* الحفظ الافتراضي: مجلد التنزيلات */ item.setSavePath(path.join(app.getPath('downloads'), item.getFilename())); });
  Menu.setApplicationMenu(null);
  create();
  app.on('activate', () => { if (!BrowserWindow.getAllWindows().length) create(); });
});
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
