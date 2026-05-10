const { app, BrowserWindow, shell } = require('electron');
const path = require('path');
const { spawn } = require('child_process');
const http = require('http');

const PORT = 8000;
const SERVER_URL = `http://127.0.0.1:${PORT}`;

let mainWindow = null;
let pythonProcess = null;

// ── Find the Python backend executable ────────────────────────────────────
function getBackendPath() {
  if (app.isPackaged) {
    // Inside the installed app, extraResources lands at process.resourcesPath/backend/
    return path.join(process.resourcesPath, 'backend', 'LabVision.exe');
  }
  // Dev: use the PyInstaller dist directly
  return path.join(__dirname, '..', 'dist', 'LabVision', 'LabVision.exe');
}

// ── Start the FastAPI/Python server ───────────────────────────────────────
function startPythonServer() {
  const exePath = getBackendPath();
  console.log('[backend] launching:', exePath);

  pythonProcess = spawn(exePath, [], {
    detached: false,
    stdio: 'ignore',
    windowsHide: true,
  });

  pythonProcess.on('error', (err) => {
    console.error('[backend] failed to start:', err);
  });

  pythonProcess.on('exit', (code) => {
    console.log('[backend] exited with code', code);
  });
}

// ── Poll until the server is ready ───────────────────────────────────────
function waitForServer(retries = 40, delay = 500) {
  return new Promise((resolve, reject) => {
    const attempt = (remaining) => {
      http.get(SERVER_URL, (res) => {
        if (res.statusCode < 500) resolve();
        else if (remaining > 0) setTimeout(() => attempt(remaining - 1), delay);
        else reject(new Error('Server returned error status'));
      }).on('error', () => {
        if (remaining > 0) setTimeout(() => attempt(remaining - 1), delay);
        else reject(new Error('Server did not start in time'));
      });
    };
    attempt(retries);
  });
}

// ── Create the Electron window ────────────────────────────────────────────
function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 860,
    minWidth: 1024,
    minHeight: 680,
    backgroundColor: '#F8FAFC',
    title: 'LabVision',
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
    show: false,
  });

  // Set icon (Windows)
  const iconPath = app.isPackaged
    ? path.join(process.resourcesPath, 'icon.ico')
    : path.join(__dirname, '..', 'build', 'icon', 'labvision.ico');

  try { mainWindow.setIcon(iconPath); } catch (_) {}

  mainWindow.loadURL(SERVER_URL);

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
    mainWindow.webContents.openDevTools({ mode: 'detach' });
  });

  // Open external links in default browser, not inside Electron
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

// ── App lifecycle ─────────────────────────────────────────────────────────
app.whenReady().then(async () => {
  startPythonServer();

  try {
    await waitForServer();
  } catch (err) {
    console.error('[app] server never became ready:', err.message);
  }

  createWindow();
});

app.on('window-all-closed', () => {
  // Kill the Python server when the window closes
  if (pythonProcess) {
    try { pythonProcess.kill(); } catch (_) {}
    pythonProcess = null;
  }
  if (process.platform !== 'darwin') app.quit();
});

app.on('before-quit', () => {
  if (pythonProcess) {
    try { pythonProcess.kill(); } catch (_) {}
    pythonProcess = null;
  }
});

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});
