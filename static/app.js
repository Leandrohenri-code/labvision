/* LabVision — app.js */
'use strict';

// ── State ──────────────────────────────────────────────────────────────────
const state = {
  currentResult: null,
  currentAnaliseId: null,
  currentFile: null,
  roiImage: null,      // HTMLImageElement of current upload
  selection: null,     // {x, y, w, h} in canvas pixels, or null
  rotation: 0,         // degrees, applied to crop before analysis
  sessionHistory: [],
  cameraStream: null,
  cameraFrozen: false,
  selectedPatientId: null,
  editingPatientId: null,
  calibRanges: null,
  calibImage: null,
};

// ── DOM helpers ────────────────────────────────────────────────────────────
const $ = (sel, ctx = document) => ctx.querySelector(sel);
const $$ = (sel, ctx = document) => [...ctx.querySelectorAll(sel)];

function toast(msg, type = '') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast' + (type ? ` toast--${type}` : '');
  el.classList.add('show');
  setTimeout(() => el.classList.remove('show'), 3000);
}

function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleDateString('pt-BR') + ' ' + d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

function calcAge(data_nasc) {
  if (!data_nasc) return null;
  const birth = new Date(data_nasc);
  const today = new Date();
  let age = today.getFullYear() - birth.getFullYear();
  const m = today.getMonth() - birth.getMonth();
  if (m < 0 || (m === 0 && today.getDate() < birth.getDate())) age--;
  return age;
}

const DIAG_LABELS = {
  normal:             'Normal',
  lipemia:            'Lipemia',
  ictericia:          'Ictérica',
  hemolise:           'Hemólise',
  metahemoglobinemia: 'MetaHgb',
  carotenemia:        'Carotenemia',
};

const DIAG_DOT_COLORS = {
  normal:             '#10B981',
  lipemia:            '#94A3B8',
  ictericia:          '#F59E0B',
  hemolise:           '#EF4444',
  metahemoglobinemia: '#78350F',
  carotenemia:        '#EA580C',
};

const COND_DOTS = {
  normal:             '#10B981',
  lipemia:            '#94A3B8',
  ictericia:          '#F59E0B',
  hemolise:           '#EF4444',
  metahemoglobinemia: '#78350F',
  carotenemia:        '#EA580C',
};

// ── Tab switching ──────────────────────────────────────────────────────────
function initTabs() {
  $$('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.tab;
      $$('.tab-btn').forEach(b => b.classList.toggle('active', b === btn));
      $$('.tab-panel').forEach(p => p.classList.toggle('active', p.id === `tab-${target}`));
      if (target === 'camera') initCamera();
      if (target === 'calib') loadCalibration();
    });
  });
}

// ── Upload tab ─────────────────────────────────────────────────────────────
function initUpload() {
  const zone = document.getElementById('dropZone');
  const fileInput = document.getElementById('fileInput');

  zone.addEventListener('click', () => fileInput.click());

  zone.addEventListener('dragover', e => {
    e.preventDefault();
    zone.classList.add('drag-over');
  });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('drag-over');
    const file = e.dataTransfer.files[0];
    if (file) handleFileSelected(file);
  });

  fileInput.addEventListener('change', () => {
    if (fileInput.files[0]) handleFileSelected(fileInput.files[0]);
  });
}

function handleFileSelected(file) {
  const allowed = ['image/jpeg', 'image/png', 'image/webp', 'image/bmp'];
  if (!allowed.includes(file.type)) {
    toast('Formato não suportado. Use JPG, PNG, WEBP ou BMP.', 'error');
    return;
  }

  state.currentFile = file;
  state.selection = null;
  state.rotation  = 0;
  console.log('[LV] arquivo selecionado:', file.name, file.type, file.size);

  document.getElementById('previewSection').style.display = 'flex';
  document.getElementById('dropZone').style.display = 'none';

  const url = URL.createObjectURL(file);
  const img = new Image();
  img.onload = () => {
    state.roiImage = img;
    const canvas = document.getElementById('roiCanvas');
    // Fit inside max 340 × 580 keeping aspect ratio
    const maxW = 340, maxH = 580;
    const scale = Math.min(maxW / img.naturalWidth, maxH / img.naturalHeight, 1);
    canvas.width  = Math.round(img.naturalWidth  * scale);
    canvas.height = Math.round(img.naturalHeight * scale);
    canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
    canvas.classList.remove('roi-canvas--active');
    document.getElementById('roiInstruction').textContent =
      'Arraste para selecionar a área do plasma';
    document.getElementById('roiInstruction').classList.remove('roi-instruction--done');
    initROISelector(canvas);
  };
  img.src = url;

  const btn = document.getElementById('analyzeBtn');
  btn.disabled = false;
  console.log('[LV] botão habilitado:', !btn.disabled);

  const formData = new FormData();
  formData.append('file', file);
  fetch('/api/quality', { method: 'POST', body: formData })
    .then(r => r.json())
    .then(q => renderUploadQuality(q))
    .catch(e => console.warn('[LV] quality check falhou:', e.message));
}

function resetUpload() {
  const dropZone      = document.getElementById('dropZone');
  const previewSec    = document.getElementById('previewSection');
  const qEl           = document.getElementById('uploadQuality');
  const fileInput     = document.getElementById('fileInput');
  const analyzeBtn    = document.getElementById('analyzeBtn');

  if (dropZone)   dropZone.style.display    = 'flex';
  if (previewSec) previewSec.style.display  = 'none';
  if (qEl)        qEl.style.display         = 'none';
  if (fileInput)  fileInput.value           = '';
  if (analyzeBtn) analyzeBtn.disabled       = true;

  state.currentFile = null;
  state.roiImage    = null;
  state.selection   = null;
  state.rotation    = 0;

  // Force switch to upload tab
  $$('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === 'upload'));
  $$('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'tab-upload'));
}

// ── ROI canvas drawing + interaction ──────────────────────────────────────
// state.selection = {cx, cy, w, h} — centre + dimensions in canvas pixels
// state.rotation  = degrees, applied by rotating the selection box itself

function drawCanvasWithSelection() {
  const canvas = document.getElementById('roiCanvas');
  const img    = state.roiImage;
  if (!canvas || !img) return;

  const ctx = canvas.getContext('2d');
  const sel = state.selection;
  const rot = state.rotation || 0;
  const rad = rot * Math.PI / 180;

  // 1. Draw full image
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

  if (!sel || sel.w < 2 || sel.h < 2) return;
  const { cx, cy, w, h } = sel;
  const cos = Math.cos(rad), sin = Math.sin(rad);

  // Helper: rotate local (lx,ly) around selection centre → canvas coords
  const toC = (lx, ly) => [cx + lx * cos - ly * sin, cy + lx * sin + ly * cos];

  // 2. Dim everything outside the rotated selection (even-odd rule = punched hole)
  ctx.save();
  ctx.fillStyle = 'rgba(0,0,0,0.45)';
  ctx.beginPath();
  ctx.rect(0, 0, canvas.width, canvas.height);   // outer (any winding)
  const [tlx, tly] = toC(-w/2, -h/2);
  const [trx, try_] = toC( w/2, -h/2);
  const [brx, bry]  = toC( w/2,  h/2);
  const [blx, bly]  = toC(-w/2,  h/2);
  ctx.moveTo(tlx, tly);
  ctx.lineTo(trx, try_);
  ctx.lineTo(brx, bry);
  ctx.lineTo(blx, bly);
  ctx.closePath();
  ctx.fill('evenodd');                            // inner winding = transparent hole
  ctx.restore();

  // 3. Rotated selection border + 3 corner resize handles
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(rad);
  ctx.strokeStyle = '#3B82F6';
  ctx.lineWidth = 2;
  ctx.setLineDash([]);
  ctx.strokeRect(-w/2, -h/2, w, h);
  const hs = 6;
  ctx.fillStyle = '#fff';
  ctx.strokeStyle = '#3B82F6';
  ctx.lineWidth = 1.5;
  // top-left, bottom-left, bottom-right (top-right is the rotation handle)
  [[-w/2, -h/2], [-w/2, h/2], [w/2, h/2]].forEach(([hx, hy]) => {
    ctx.fillRect(hx - hs/2, hy - hs/2, hs, hs);
    ctx.strokeRect(hx - hs/2, hy - hs/2, hs, hs);
  });
  ctx.restore();

  // 4. Rotation handle: extends from the rotated top-right corner outward
  const [tr2x, tr2y] = toC(w/2, -h/2);
  const handleDist   = 16;
  const rhx = tr2x + sin * handleDist;   // "up" in rotated frame = (sin, −cos)
  const rhy = tr2y - cos * handleDist;

  ctx.save();
  ctx.setLineDash([3, 3]);
  ctx.strokeStyle = 'rgba(59,130,246,0.7)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(tr2x, tr2y);
  ctx.lineTo(rhx, rhy);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.beginPath();
  ctx.arc(rhx, rhy, 9, 0, Math.PI * 2);
  ctx.fillStyle = '#3B82F6';
  ctx.fill();
  ctx.strokeStyle = '#fff';
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.fillStyle = '#fff';
  ctx.font = 'bold 11px sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('↻', rhx, rhy + 0.5);
  ctx.restore();

  // 5. Angle badge near top-centre of rotated box
  if (rot !== 0) {
    const [tcx, tcy] = toC(0, -h/2);
    const badgeW = 42, badgeH = 18;
    ctx.save();
    ctx.fillStyle = 'rgba(245,158,11,0.90)';
    ctx.beginPath();
    ctx.roundRect(tcx - badgeW/2, tcy + 4, badgeW, badgeH, 4);
    ctx.fill();
    ctx.fillStyle = '#fff';
    ctx.font = 'bold 11px DM Mono, monospace';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(`${rot}°`, tcx, tcy + 4 + badgeH/2);
    ctx.restore();
  }
}

function initROISelector(canvas) {
  // Clone to strip prior event listeners (cloneNode does NOT copy pixel data)
  const fresh = canvas.cloneNode(true);
  canvas.parentNode.replaceChild(fresh, canvas);
  const c = fresh;

  if (state.roiImage) {
    c.getContext('2d').drawImage(state.roiImage, 0, 0, c.width, c.height);
  }

  let dragging    = false;
  let rotDragging = false;
  let startX = 0, startY = 0;
  let rotStartAngle = 0;
  let rotRefDeg     = 0;

  function canvasPos(clientX, clientY) {
    const rect = c.getBoundingClientRect();
    return {
      x: (clientX - rect.left) * (c.width  / rect.width),
      y: (clientY - rect.top)  * (c.height / rect.height),
    };
  }

  // Rotation handle position — must match drawCanvasWithSelection exactly
  function rotHandlePos() {
    const sel = state.selection;
    if (!sel || sel.w < 4 || sel.h < 4) return null;
    const rad = (state.rotation || 0) * Math.PI / 180;
    const cos = Math.cos(rad), sin = Math.sin(rad);
    const { cx, cy, w, h } = sel;
    const tr2x = cx + (w/2) * cos + (h/2) * sin;  // toC(w/2, -h/2)
    const tr2y = cy + (w/2) * sin - (h/2) * cos;
    return { x: tr2x + sin * 16, y: tr2y - cos * 16 };
  }

  function isNearRotHandle(p) {
    const h = rotHandlePos();
    if (!h) return false;
    return (p.x - h.x) ** 2 + (p.y - h.y) ** 2 <= 13 ** 2;
  }

  function onStart(e) {
    e.preventDefault();
    const src = e.touches ? e.touches[0] : e;
    const p = canvasPos(src.clientX, src.clientY);

    if (state.selection && isNearRotHandle(p)) {
      rotDragging = true;
      const { cx, cy } = state.selection;
      rotStartAngle  = Math.atan2(p.y - cy, p.x - cx);
      rotRefDeg      = state.rotation;
      c.style.cursor = 'grabbing';
    } else {
      startX = p.x; startY = p.y;
      state.selection = { cx: p.x, cy: p.y, w: 0, h: 0 };
      state.rotation  = 0;
      dragging = true;
      c.classList.add('roi-canvas--active');
    }
  }

  function onMove(e) {
    if (!dragging && !rotDragging) return;
    e.preventDefault();
    const src = e.touches ? e.touches[0] : e;
    const p = canvasPos(src.clientX, src.clientY);

    if (rotDragging) {
      const { cx, cy } = state.selection;
      const angle = Math.atan2(p.y - cy, p.x - cx);
      const delta = (angle - rotStartAngle) * (180 / Math.PI);
      state.rotation = Math.max(-180, Math.min(180, Math.round(rotRefDeg + delta)));
    } else {
      state.selection = {
        cx: (startX + p.x) / 2,
        cy: (startY + p.y) / 2,
        w:  Math.abs(p.x - startX),
        h:  Math.abs(p.y - startY),
      };
    }
    drawCanvasWithSelection();
  }

  function onHover(e) {
    if (dragging || rotDragging) return;
    const p = canvasPos(e.clientX, e.clientY);
    c.style.cursor = isNearRotHandle(p) ? 'grab' : 'crosshair';
  }

  function onEnd() {
    if (rotDragging) {
      rotDragging = false;
      c.style.cursor = 'crosshair';
      return;
    }
    if (!dragging) return;
    dragging = false;
    const sel = state.selection;
    const instrEl = document.getElementById('roiInstruction');
    if (!sel || sel.w < 4 || sel.h < 4) {
      state.selection = null;
      if (state.roiImage) c.getContext('2d').drawImage(state.roiImage, 0, 0, c.width, c.height);
      if (instrEl) {
        instrEl.textContent = 'Arraste para selecionar a área do plasma';
        instrEl.classList.remove('roi-instruction--done');
      }
      c.classList.remove('roi-canvas--active');
    } else {
      if (instrEl) {
        instrEl.textContent = 'Selecionado — arraste ↻ para girar, depois clique em Analisar';
        instrEl.classList.add('roi-instruction--done');
      }
    }
  }

  c.addEventListener('mousedown', onStart);
  c.addEventListener('mousemove', onHover);
  document.addEventListener('mousemove', onMove);
  document.addEventListener('mouseup',   onEnd);
  c.addEventListener('touchstart', onStart, { passive: false });
  document.addEventListener('touchmove',  onMove, { passive: false });
  document.addEventListener('touchend',   onEnd);
}

function renderUploadQuality(q) {
  const el = document.getElementById('uploadQuality');
  el.innerHTML = `
    <div class="card__title">Qualidade da imagem</div>
    ${qualityRows(q)}
    <span class="quality-badge quality-badge--${q.overall}">${
      { good: 'Boa', acceptable: 'Aceitável', poor: 'Ruim' }[q.overall] || q.overall
    }</span>
  `;
  el.style.display = 'block';
}

function qualityRows(q) {
  const items = [
    { label: 'Iluminação', val: q.brightness },
    { label: 'Contraste', val: q.contrast },
    { label: 'Nitidez', val: q.blur },
  ];
  const color = v => v > 0.6 ? '#10B981' : v > 0.3 ? '#F59E0B' : '#EF4444';
  return items.map(i => `
    <div class="quality-row">
      <div style="width:8px;height:8px;border-radius:50%;background:${color(i.val)};flex-shrink:0"></div>
      <div class="quality-label">${i.label}</div>
      <div class="quality-val">${(i.val * 100).toFixed(0)}%</div>
      <div class="quality-bar-wrap"><div class="quality-bar" style="width:${i.val*100}%;background:${color(i.val)}"></div></div>
    </div>
  `).join('');
}

async function cropToSelection() {
  const sel = state.selection;
  const img = state.roiImage;
  const canvas = document.getElementById('roiCanvas');
  if (!sel || !img || !canvas || sel.w < 4 || sel.h < 4) return null;

  // Map canvas pixels → natural image pixels
  const scaleX = img.naturalWidth  / canvas.width;
  const scaleY = img.naturalHeight / canvas.height;

  const cropW = Math.max(1, Math.round(sel.w * scaleX));
  const cropH = Math.max(1, Math.round(sel.h * scaleY));
  const imgCx = sel.cx * scaleX;  // selection centre in image pixels
  const imgCy = sel.cy * scaleY;

  // Output canvas is exactly sel.w × sel.h (in image pixels)
  const out = document.createElement('canvas');
  out.width  = cropW;
  out.height = cropH;
  const ctx = out.getContext('2d');

  const deg = state.rotation || 0;
  const rad = deg * Math.PI / 180;

  // Translate to output centre, counter-rotate, then draw the full image
  // offset so the selection centre lands at the origin — giving a straight
  // crop of whatever the rotated box was covering.
  ctx.translate(cropW / 2, cropH / 2);
  ctx.rotate(-rad);
  ctx.drawImage(img, -imgCx, -imgCy);

  return new Promise(resolve => out.toBlob(resolve, 'image/jpeg', 0.95));
}

async function runAnalysis(fileOrBlob, patientId = null) {
  console.log('[LV] runAnalysis iniciado, arquivo:', fileOrBlob?.name || fileOrBlob?.size, 'paciente:', patientId);

  const analyzeBtn = document.getElementById('analyzeBtn');
  if (analyzeBtn) {
    analyzeBtn.disabled = true;
    analyzeBtn.innerHTML = '<span class="spinner"></span> Analisando…';
  }

  // Use cropped region if user drew a selection, otherwise send full file
  let payload = fileOrBlob;
  const cropped = await cropToSelection();
  if (cropped) {
    console.log('[LV] usando recorte manual:', cropped.size, 'bytes');
    payload = cropped;
  }

  const formData = new FormData();
  formData.append('file', payload, 'imagem.jpg');
  if (patientId) formData.append('paciente_id', patientId);

  try {
    console.log('[LV] enviando POST /api/analyze...');
    const res = await fetch('/api/analyze', { method: 'POST', body: formData });
    console.log('[LV] resposta status:', res.status);
    if (!res.ok) {
      const txt = await res.text();
      console.error('[LV] erro do servidor:', txt);
      throw new Error(txt);
    }
    const data = await res.json();
    console.log('[LV] diagnóstico:', data.diagnostico, 'confiança:', data.confianca);
    renderResult(data);
    addToHistory(data);
    state.currentAnaliseId = data.id;
  } catch (err) {
    console.error('[LV] runAnalysis erro:', err.message);
    toast('Erro na análise: ' + err.message, 'error');
  } finally {
    if (analyzeBtn) {
      analyzeBtn.disabled = false;
      analyzeBtn.innerHTML = '🔬 Analisar Amostra';
    }
  }
}

function showPlasmaOverlay(overlay) {
  if (!overlay) return;
  const img = document.getElementById('previewImg');
  const ov = document.getElementById('plasmaOverlay');
  if (!img || !ov) return;

  const scaleX = img.offsetWidth / (overlay.img_width || 1);
  const scaleY = img.offsetHeight / (overlay.img_height || 1);

  ov.style.cssText = `
    display: block;
    left: ${overlay.x * scaleX}px;
    top: ${overlay.y * scaleY}px;
    width: ${overlay.width * scaleX}px;
    height: ${overlay.height * scaleY}px;
  `;
}

// ── Camera tab ─────────────────────────────────────────────────────────────
async function initCamera() {
  const video = document.getElementById('cameraVideo');
  const unavail = document.getElementById('cameraUnavailable');
  const cameraBox = document.getElementById('cameraVideoBox');

  if (state.cameraStream) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    cameraBox.style.display = 'none';
    unavail.style.display = 'flex';
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 1280, height: 720 },
    });
    state.cameraStream = stream;
    video.srcObject = stream;
    await video.play();
    cameraBox.style.display = 'block';
    unavail.style.display = 'none';
    state.cameraFrozen = false;
  } catch (e) {
    cameraBox.style.display = 'none';
    unavail.style.display = 'flex';
  }
}

function stopCamera() {
  if (state.cameraStream) {
    state.cameraStream.getTracks().forEach(t => t.stop());
    state.cameraStream = null;
  }
}

function initCameraControls() {
  const captureBtn = document.getElementById('captureBtn');
  const newCaptureBtn = document.getElementById('newCaptureBtn');

  captureBtn.addEventListener('click', () => {
    if (state.cameraFrozen) return;
    const video = document.getElementById('cameraVideo');
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    canvas.getContext('2d').drawImage(video, 0, 0);
    const b64 = canvas.toDataURL('image/jpeg', 0.9);

    // Freeze
    video.pause();
    state.cameraFrozen = true;
    captureBtn.style.display = 'none';
    newCaptureBtn.style.display = 'inline-flex';

    const patientId = document.getElementById('cameraPatientId')?.value || null;
    sendCapture(b64, patientId ? parseInt(patientId) : null);
  });

  newCaptureBtn.addEventListener('click', () => {
    const video = document.getElementById('cameraVideo');
    video.play();
    state.cameraFrozen = false;
    newCaptureBtn.style.display = 'none';
    document.getElementById('captureBtn').style.display = 'flex';
  });
}

async function sendCapture(b64, patientId) {
  try {
    const res = await fetch('/api/capture', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image: b64, paciente_id: patientId }),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    renderResult(data);
    addToHistory(data);
    state.currentAnaliseId = data.id;
  } catch (err) {
    toast('Erro ao processar captura: ' + err.message, 'error');
  }
}

// ── Calibration tab ────────────────────────────────────────────────────────
async function loadCalibration() {
  const res = await fetch('/api/calibration');
  state.calibRanges = await res.json();
  renderCalibSliders();
  updateCalibJSON();
}

const COND_LABELS = {
  normal: 'Normal',
  lipemia: 'Lipemia',
  ictericia: 'Ictérica',
  hemolise: 'Hemólise',
};

function renderCalibSliders() {
  const container = document.getElementById('calibSliders');
  container.innerHTML = '';
  const ranges = state.calibRanges;

  for (const cond of ['normal', 'lipemia', 'ictericia', 'hemolise']) {
    const r = ranges[cond] || {};
    const div = document.createElement('div');
    div.className = 'calib-condition';
    const sliders = [
      ['H mín', 'h_min', 0, 179, r.h_min ?? 0],
      ['H máx', 'h_max', 0, 179, r.h_max ?? 179],
      ['S mín', 's_min', 0, 255, r.s_min ?? 0],
      ['S máx', 's_max', 0, 255, r.s_max ?? 255],
      ['V mín', 'v_min', 0, 255, r.v_min ?? 0],
      ['V máx', 'v_max', 0, 255, r.v_max ?? 255],
    ];
    div.innerHTML = `
      <div class="calib-condition__header">
        <div class="calib-dot" style="background:${COND_DOTS[cond]}"></div>
        ${COND_LABELS[cond]}
      </div>
      ${sliders.map(([label, key, mn, mx, val]) => `
        <div class="slider-row">
          <span class="slider-label">${label}</span>
          <input type="range" min="${mn}" max="${mx}" value="${val}"
            data-cond="${cond}" data-key="${key}"
            id="sl_${cond}_${key}">
          <span class="slider-val" id="sv_${cond}_${key}">${val}</span>
        </div>
      `).join('')}
    `;
    container.appendChild(div);
  }

  // Attach events
  $$('input[type=range]', container).forEach(sl => {
    sl.addEventListener('input', onSliderChange);
  });
}

function onSliderChange(e) {
  const cond = e.target.dataset.cond;
  const key = e.target.dataset.key;
  const val = parseInt(e.target.value);
  document.getElementById(`sv_${cond}_${key}`).textContent = val;
  if (!state.calibRanges[cond]) state.calibRanges[cond] = {};
  state.calibRanges[cond][key] = val;
  updateCalibJSON();
  if (state.calibImage) debounceCalibPreview(cond);
}

let calibPreviewTimer = null;
function debounceCalibPreview(cond) {
  clearTimeout(calibPreviewTimer);
  calibPreviewTimer = setTimeout(() => updateCalibPreview(cond), 400);
}

async function updateCalibPreview(cond) {
  if (!state.calibImage) return;
  const form = new FormData();
  form.append('file', state.calibImage);
  form.append('condition', cond);
  form.append('ranges', JSON.stringify({ [cond]: state.calibRanges[cond] }));

  try {
    const res = await fetch('/api/calibration/preview', { method: 'POST', body: form });
    const data = await res.json();
    const img = document.getElementById('calibMaskImg');
    img.src = 'data:image/png;base64,' + data.mask;
    img.style.display = 'block';
  } catch (_) {}
}

function updateCalibJSON() {
  document.getElementById('calibJSON').textContent =
    JSON.stringify(state.calibRanges, null, 2);
}

function initCalibration() {
  const saveBtn = document.getElementById('saveCalibBtn');
  const resetBtn = document.getElementById('resetCalibBtn');
  const calibFileInput = document.getElementById('calibFileInput');
  const calibDropHint = document.getElementById('calibDropHint');

  saveBtn.addEventListener('click', async () => {
    try {
      const res = await fetch('/api/calibration', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ranges: state.calibRanges }),
      });
      if (!res.ok) throw new Error();
      toast('Calibração salva!', 'success');
    } catch (_) {
      toast('Erro ao salvar calibração.', 'error');
    }
  });

  resetBtn.addEventListener('click', async () => {
    const defaults = {
      normal:    { h_min: 15, h_max: 40,  s_min: 10,  s_max: 80,  v_min: 180, v_max: 255 },
      lipemia:   { h_min: 0,  h_max: 179, s_min: 0,   s_max: 40,  v_min: 200, v_max: 255 },
      ictericia: { h_min: 15, h_max: 35,  s_min: 100, s_max: 255, v_min: 120, v_max: 255 },
      hemolise:  { h_min: 0,  h_max: 10,  s_min: 40,  s_max: 255, v_min: 100, v_max: 255, h_min2: 160, h_max2: 179 },
    };
    state.calibRanges = defaults;
    renderCalibSliders();
    updateCalibJSON();
    toast('Padrões restaurados.');
  });

  if (calibFileInput) {
    calibFileInput.addEventListener('change', () => {
      if (calibFileInput.files[0]) {
        state.calibImage = calibFileInput.files[0];
        if (calibDropHint) calibDropHint.style.display = 'none';
      }
    });
  }
}

// ── Sidebar result ─────────────────────────────────────────────────────────
function renderResult(data) {
  state.currentResult = data;
  const sidebar = document.getElementById('sidebarContent');

  const diag = data.diagnostico || 'normal';
  const label = DIAG_LABELS[diag] || diag;
  const sev = data.severidade || 'Normal';
  const scores = data.scores || {};
  const q = data.qualidade || {};

  sidebar.innerHTML = `
    <div class="result-card result-card--${diag}">
      <div class="result-card__top">
        <div class="color-circle" style="background:${data.cor_hex}"></div>
        <div class="result-card__info">
          <div class="result-diag result-diag--${diag}">${label}</div>
          <div class="result-hex">${data.cor_hex}</div>
        </div>
        <span class="severity-badge severity-badge--${sev}">${sev}</span>
      </div>
      <div class="result-card__sub">
        ${data.grau && data.grau !== 'Normal' ? `<span class="grau-badge">${data.grau}</span>` : ''}
        <span class="result-ts">${formatDate(data.criado_em)}</span>
      </div>
    </div>

    <div class="card__title">Confiança da análise</div>
    <div class="conf-section" id="confSection"></div>

    <div class="divider"></div>
    <div class="card__title">Qualidade da imagem</div>
    <div class="quality-section">
      ${qualityRows(q)}
      <span class="quality-badge quality-badge--${q.overall}">${
        { good: 'Boa', acceptable: 'Aceitável', poor: 'Ruim' }[q.overall] || q.overall
      }</span>
    </div>

    <div class="divider"></div>
    <div class="card__title">Interpretação clínica</div>
    <div class="clinical-box clinical-box--${diag}">
      ${data.mensagem || ''}
      <div class="clinical-disclaimer">
        Este resultado é para triagem auxiliar. Não substitui avaliação clínica laboratorial.
      </div>
    </div>

    <div class="divider"></div>
    <div class="card__title">Confirmar diagnóstico</div>
    <div class="feedback-section" id="feedbackSection">
      <div class="feedback-hint">O técnico confirma ou corrige para treinar o modelo.</div>
      <div class="feedback-btns">
        <button class="btn btn--primary btn--sm feedback-confirm-btn">✓ Confirmar: ${label}</button>
      </div>
      <div class="feedback-correction">
        <span class="feedback-correction__label">Ou corrigir para:</span>
        <div class="feedback-alts" id="feedbackAlts"></div>
      </div>
      <div class="feedback-status" id="feedbackStatus"></div>
    </div>

    <div class="divider"></div>
    <div class="card__title">Exportar resultado</div>
    <div class="actions-row">
      <button class="btn btn--ghost btn--sm" onclick="exportReport('pdf')">📄 PDF</button>
      <button class="btn btn--ghost btn--sm" onclick="exportReport('txt')">📝 TXT</button>
    </div>
  `;

  // Render confidence bars
  const confSection = document.getElementById('confSection');
  for (const [cond, condLabel] of Object.entries(DIAG_LABELS)) {
    const pct = (scores[cond] || 0) * 100;
    const isWinner = cond === diag;
    const row = document.createElement('div');
    row.className = 'conf-row' + (isWinner ? '' : ' dim');
    row.innerHTML = `
      <div class="conf-dot" style="background:${COND_DOTS[cond]}"></div>
      <div class="conf-label">${condLabel}</div>
      <div class="conf-bar-wrap">
        <div class="conf-bar" style="width:${pct}%;background:${COND_DOTS[cond]}"></div>
      </div>
      <div class="conf-pct">${pct.toFixed(1)}%</div>
    `;
    confSection.appendChild(row);
  }

  // Render feedback alternative buttons
  const altsEl = document.getElementById('feedbackAlts');
  if (altsEl) {
    Object.entries(DIAG_LABELS).forEach(([cond, condLabel]) => {
      if (cond === diag) return;
      const btn = document.createElement('button');
      btn.className = 'btn btn--ghost btn--xs feedback-alt-btn';
      btn.style.borderColor = COND_DOTS[cond];
      btn.textContent = condLabel;
      btn.dataset.diag = cond;
      btn.addEventListener('click', () => sendFeedback(cond));
      altsEl.appendChild(btn);
    });
  }

  // Confirm button
  const confirmBtn = document.querySelector('.feedback-confirm-btn');
  if (confirmBtn) confirmBtn.addEventListener('click', () => sendFeedback(diag));

  // Model source indicator
  if (data.fonte === 'ml') {
    const instrEl = document.getElementById('feedbackStatus');
    if (instrEl) instrEl.innerHTML = '<span class="fonte-badge fonte-badge--ml">🤖 Modelo ML ativo</span>';
  }
}

async function sendFeedback(diagConfirmado) {
  const analiseId = state.currentAnaliseId;
  if (!analiseId) { toast('Sem análise para confirmar.', 'error'); return; }

  const statusEl = document.getElementById('feedbackStatus');
  if (statusEl) statusEl.textContent = 'Salvando…';

  try {
    const res = await fetch('/api/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ analise_id: analiseId, diagnostico_confirmado: diagConfirmado }),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();

    const feedbackSec = document.getElementById('feedbackSection');
    if (feedbackSec) {
      const label = DIAG_LABELS[diagConfirmado] || diagConfirmado;
      let msg = `✓ Confirmado como <strong>${label}</strong>. Total: ${data.total_amostras} amostras.`;
      if (data.retreinado) msg += ` <span class="fonte-badge fonte-badge--ml">🤖 Modelo retreinado!</span>`;
      else if (data.retrain_msg) msg += `<br><small>${data.retrain_msg}</small>`;
      feedbackSec.innerHTML = `<div class="feedback-done">${msg}</div>`;
    }
  } catch (err) {
    if (statusEl) statusEl.textContent = 'Erro ao salvar: ' + err.message;
  }
}

function exportReport(format) {
  if (!state.currentAnaliseId) return;
  window.open(`/api/report/${state.currentAnaliseId}?format=${format}`, '_blank');
}

// ── History ────────────────────────────────────────────────────────────────
function addToHistory(data) {
  state.sessionHistory.unshift(data);
  renderHistory();
}

function renderHistory() {
  const list = document.getElementById('historyList');
  list.innerHTML = '';
  if (state.sessionHistory.length === 0) {
    list.innerHTML = '<span style="color:var(--gray-400);font-size:12px">Nenhuma análise nesta sessão</span>';
    return;
  }
  state.sessionHistory.forEach((item, idx) => {
    const el = document.createElement('div');
    el.className = 'history-item';
    el.innerHTML = `
      <img src="data:image/jpeg;base64,${item.thumb}" alt="thumb">
      <div class="history-item__dot" style="background:${DIAG_DOT_COLORS[item.diagnostico] || '#999'}"></div>
      <div class="history-item__tooltip">
        ${DIAG_LABELS[item.diagnostico] || item.diagnostico}<br>
        ${formatDate(item.criado_em)}
      </div>
    `;
    el.addEventListener('click', () => renderResult(item));
    list.appendChild(el);
  });
}

async function loadHistory() {
  try {
    const res = await fetch('/api/history');
    const items = await res.json();
    state.sessionHistory = items;
    renderHistory();
    if (items.length > 0) {
      renderResult(items[0]);
      state.currentAnaliseId = items[0].id;
    }
  } catch (_) {}
}

// ── Patients view ──────────────────────────────────────────────────────────
function showPatientsView() {
  document.getElementById('mainApp').style.display = 'none';
  document.getElementById('patientsView').style.display = 'block';
  loadPatients();
}

function showMainApp() {
  document.getElementById('patientsView').style.display = 'none';
  document.getElementById('profileView').style.display = 'none';
  document.getElementById('mainApp').style.display = 'flex';
}

async function loadPatients(q = '') {
  const url = '/api/patients' + (q ? `?q=${encodeURIComponent(q)}` : '');
  try {
    const res = await fetch(url);
    const patients = await res.json();
    renderPatientCards(patients);
  } catch (_) {}
}

function renderPatientCards(patients) {
  const grid = document.getElementById('patientCards');
  if (patients.length === 0) {
    grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1">
      <div class="empty-state__icon">👥</div>
      <div class="empty-state__text">Nenhum paciente encontrado.</div>
    </div>`;
    return;
  }
  grid.innerHTML = patients.map(p => `
    <div class="patient-card" data-id="${p.id}">
      <div class="patient-card__name">${escHtml(p.nome)}</div>
      <div class="patient-card__meta">${p.data_nasc ? new Date(p.data_nasc + 'T00:00').toLocaleDateString('pt-BR') : '—'} · ${p.sexo || '—'}</div>
      <div class="patient-card__stats">
        <div class="patient-stat">
          <div class="patient-stat__val">${p.total_analises}</div>
          <div class="patient-stat__label">análises</div>
        </div>
        ${p.ultima_analise ? `<div class="patient-stat">
          <div class="patient-stat__val" style="font-size:12px">${formatDate(p.ultima_analise)}</div>
          <div class="patient-stat__label">última</div>
        </div>` : ''}
      </div>
    </div>
  `).join('');

  $$('.patient-card', grid).forEach(card => {
    card.addEventListener('click', () => showPatientProfile(parseInt(card.dataset.id)));
  });
}

function escHtml(str) {
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

async function showPatientProfile(id) {
  document.getElementById('patientsView').style.display = 'none';
  const profileView = document.getElementById('profileView');
  profileView.style.display = 'block';
  state.selectedPatientId = id;

  try {
    const res = await fetch(`/api/patients/${id}`);
    const p = await res.json();
    renderProfile(p);

    const chartRes = await fetch(`/api/patients/${id}/chart`);
    const chartData = await chartRes.json();
    renderChart(chartData);
  } catch (_) {
    toast('Erro ao carregar perfil.', 'error');
  }
}

function renderProfile(p) {
  const age = calcAge(p.data_nasc);
  const sexoMap = { M: 'Masculino', F: 'Feminino', Outro: 'Outro' };
  document.getElementById('profileContent').innerHTML = `
    <button class="back-btn" id="backToPatients">← Voltar aos pacientes</button>
    <div class="profile-header">
      <div class="profile-avatar">👤</div>
      <div class="profile-info">
        <div class="profile-info__name">${escHtml(p.nome)}</div>
        <div class="profile-info__meta">
          ${age !== null ? `${age} anos · ` : ''}${sexoMap[p.sexo] || p.sexo || '—'}
          ${p.data_nasc ? ' · ' + new Date(p.data_nasc + 'T00:00').toLocaleDateString('pt-BR') : ''}
        </div>
        ${p.observacoes ? `<div class="profile-info__obs">${escHtml(p.observacoes)}</div>` : ''}
      </div>
      <button class="btn btn--ghost btn--sm" id="editProfileBtn">Editar</button>
      <button class="btn btn--primary btn--sm" id="newAnalysisForPatient">+ Nova análise</button>
    </div>

    <div class="section-title">Histórico de análises</div>
    <div class="timeline" id="profileTimeline">
      ${p.analises.length === 0
        ? '<div class="empty-state"><div class="empty-state__icon">🔬</div><div class="empty-state__text">Sem análises.</div></div>'
        : p.analises.map(a => `
          <div class="timeline-item">
            ${a.thumb
              ? `<img class="timeline-thumb" src="data:image/jpeg;base64,${a.thumb}" alt="">`
              : '<div class="timeline-thumb" style="background:var(--gray-100)"></div>'}
            <div class="timeline-item__date">${formatDate(a.criado_em)}</div>
            <div class="timeline-item__diag" style="color:${DIAG_DOT_COLORS[a.diagnostico]}">${DIAG_LABELS[a.diagnostico] || a.diagnostico}</div>
            <div class="timeline-item__conf">${((a.confianca || 0)*100).toFixed(1)}%</div>
            <span class="severity-badge severity-badge--${a.diagnostico === 'normal' ? 'Normal' : a.diagnostico === 'hemolise' ? 'Alerta' : 'Atenção'}">
              ${a.diagnostico === 'normal' ? 'Normal' : a.diagnostico === 'hemolise' ? 'Alerta' : 'Atenção'}
            </span>
            <a href="/api/report/${a.id}?format=pdf" target="_blank" class="btn btn--ghost btn--sm">PDF</a>
          </div>
        `).join('')}
    </div>

    <div class="section-title" style="margin-top:24px">Distribuição de diagnósticos</div>
    <canvas id="chartCanvas" width="400" height="220"></canvas>
  `;

  document.getElementById('backToPatients').addEventListener('click', () => {
    document.getElementById('profileView').style.display = 'none';
    document.getElementById('patientsView').style.display = 'block';
  });

  document.getElementById('editProfileBtn').addEventListener('click', () => {
    openPatientModal(p);
  });

  document.getElementById('newAnalysisForPatient').addEventListener('click', () => {
    showMainApp();
    document.getElementById('patientSearch').value = p.nome;
    document.getElementById('patientHiddenId').value = p.id;
  });
}

function renderChart(data) {
  const canvas = document.getElementById('chartCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const labels = Object.keys(data).map(k => DIAG_LABELS[k] || k);
  const values = Object.values(data);
  const colors = Object.keys(data).map(k => DIAG_DOT_COLORS[k] || '#999');

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const max = Math.max(...values, 1);
  const barW = 60;
  const gap = 20;
  const startX = 40;
  const baseY = 180;
  const chartH = 140;

  ctx.font = '12px DM Sans, sans-serif';
  ctx.fillStyle = '#94A3B8';

  labels.forEach((label, i) => {
    const x = startX + i * (barW + gap);
    const h = (values[i] / max) * chartH;
    ctx.fillStyle = colors[i];
    ctx.beginPath();
    ctx.roundRect(x, baseY - h, barW, h, [4, 4, 0, 0]);
    ctx.fill();

    ctx.fillStyle = '#334155';
    ctx.textAlign = 'center';
    ctx.fillText(label, x + barW / 2, baseY + 16);
    ctx.fillStyle = '#94A3B8';
    ctx.fillText(values[i], x + barW / 2, baseY - h - 6);
  });
}

// ── Patient modal ──────────────────────────────────────────────────────────
function openPatientModal(patient = null) {
  state.editingPatientId = patient ? patient.id : null;
  const modal = document.getElementById('patientModal');
  const title = document.getElementById('modalTitle');
  title.textContent = patient ? 'Editar Paciente' : 'Novo Paciente';

  document.getElementById('pNome').value = patient?.nome || '';
  document.getElementById('pDataNasc').value = patient?.data_nasc || '';
  document.getElementById('pObs').value = patient?.observacoes || '';

  $$('.pill-opt', modal).forEach(p => {
    p.classList.toggle('selected', p.dataset.value === (patient?.sexo || ''));
  });

  modal.classList.add('open');
}

function closePatientModal() {
  document.getElementById('patientModal').classList.remove('open');
  state.editingPatientId = null;
}

async function savePatient() {
  const nome = document.getElementById('pNome').value.trim();
  if (!nome) { toast('Nome é obrigatório.', 'error'); return; }

  const sexoEl = $('.pill-opt.selected', document.getElementById('patientModal'));
  const body = {
    nome,
    data_nasc: document.getElementById('pDataNasc').value || null,
    sexo: sexoEl?.dataset.value || null,
    observacoes: document.getElementById('pObs').value || null,
  };

  try {
    const url = state.editingPatientId
      ? `/api/patients/${state.editingPatientId}`
      : '/api/patients';
    const method = state.editingPatientId ? 'PUT' : 'POST';
    const res = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error();
    toast('Paciente salvo!', 'success');
    closePatientModal();
    loadPatients();
  } catch (_) {
    toast('Erro ao salvar paciente.', 'error');
  }
}

// ── Autocomplete (patient search in upload) ────────────────────────────────
function initPatientAutocomplete() {
  const input = document.getElementById('patientSearch');
  const list = document.getElementById('patientAutocomplete');
  const hidden = document.getElementById('patientHiddenId');
  if (!input) return;

  let debounce;
  input.addEventListener('input', () => {
    clearTimeout(debounce);
    hidden.value = '';
    if (!input.value.trim()) { list.classList.remove('open'); return; }
    debounce = setTimeout(async () => {
      const res = await fetch(`/api/patients?q=${encodeURIComponent(input.value)}`);
      const patients = await res.json();
      list.innerHTML = patients.slice(0, 8).map(p =>
        `<div class="autocomplete-item" data-id="${p.id}">${escHtml(p.nome)}</div>`
      ).join('');
      list.classList.toggle('open', patients.length > 0);
    }, 300);
  });

  list.addEventListener('click', e => {
    const item = e.target.closest('.autocomplete-item');
    if (!item) return;
    input.value = item.textContent;
    hidden.value = item.dataset.id;
    list.classList.remove('open');
  });

  document.addEventListener('click', e => {
    if (!input.contains(e.target) && !list.contains(e.target))
      list.classList.remove('open');
  });
}

// ── Camera patient search ──────────────────────────────────────────────────
function initCameraPatientSearch() {
  const input = document.getElementById('cameraPatientSearch');
  const hidden = document.getElementById('cameraPatientId');
  if (!input) return;

  let deb;
  const list = document.getElementById('cameraPatientAutocomplete');
  input.addEventListener('input', () => {
    clearTimeout(deb);
    hidden.value = '';
    if (!input.value.trim()) { list.classList.remove('open'); return; }
    deb = setTimeout(async () => {
      const res = await fetch(`/api/patients?q=${encodeURIComponent(input.value)}`);
      const patients = await res.json();
      list.innerHTML = patients.slice(0, 8).map(p =>
        `<div class="autocomplete-item" data-id="${p.id}">${escHtml(p.nome)}</div>`
      ).join('');
      list.classList.toggle('open', patients.length > 0);
    }, 300);
  });

  list.addEventListener('click', e => {
    const item = e.target.closest('.autocomplete-item');
    if (!item) return;
    input.value = item.textContent;
    hidden.value = item.dataset.id;
    list.classList.remove('open');
  });
}

// ── Init ───────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initTabs();
  initUpload();
  initCameraControls();
  initCalibration();
  initPatientAutocomplete();
  initCameraPatientSearch();
  loadHistory();

  // Topbar buttons
  document.getElementById('btnPatients').addEventListener('click', showPatientsView);
  document.getElementById('btnNovaAnalise').addEventListener('click', () => {
    showMainApp();
    resetUpload();
  });

  // Reset upload
  document.getElementById('resetUploadBtn')?.addEventListener('click', resetUpload);

  // Analisar
  document.getElementById('analyzeBtn').addEventListener('click', () => {
    console.log('[LV] analyzeBtn clicado, currentFile:', state.currentFile?.name);
    if (!state.currentFile) {
      console.warn('[LV] nenhum arquivo selecionado');
      toast('Selecione uma imagem primeiro.', 'error');
      return;
    }
    const hiddenId = document.getElementById('patientHiddenId');
    const pid = hiddenId?.value ? parseInt(hiddenId.value) : null;
    runAnalysis(state.currentFile, pid);
  });

  // Patient modal
  document.getElementById('btnNewPatient').addEventListener('click', () => openPatientModal());
  document.getElementById('modalClose').addEventListener('click', closePatientModal);
  document.getElementById('modalCancel').addEventListener('click', closePatientModal);
  document.getElementById('modalSave').addEventListener('click', savePatient);
  document.getElementById('patientModal').addEventListener('click', e => {
    if (e.target === document.getElementById('patientModal')) closePatientModal();
  });

  // Pill selectors in modal
  $$('.pill-opt').forEach(opt => {
    opt.addEventListener('click', () => {
      const group = opt.closest('.pill-group');
      $$('.pill-opt', group).forEach(o => o.classList.remove('selected'));
      opt.classList.add('selected');
    });
  });

  // Patient search bar
  const searchInput = document.getElementById('patientSearchBar');
  if (searchInput) {
    let deb;
    searchInput.addEventListener('input', () => {
      clearTimeout(deb);
      deb = setTimeout(() => loadPatients(searchInput.value), 300);
    });
  }

  // Calib image input
  document.getElementById('calibFileInput')?.addEventListener('change', function () {
    if (this.files[0]) {
      state.calibImage = this.files[0];
      const img = document.getElementById('calibMaskImg');
      img.style.display = 'none';
      document.getElementById('calibDropHint').style.display = 'none';
    }
  });

  // Stop camera when switching away from camera tab
  $$('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      if (btn.dataset.tab !== 'camera') stopCamera();
    });
  });
});
