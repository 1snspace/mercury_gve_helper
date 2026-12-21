// Скрытая страница расширения: проигрывает сигнал «готово» или «ошибка».
function wav(notes) {
  const sr = 22050;
  const parts = notes.map(n => {
    const len = Math.floor(sr * n.d), out = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const t = i / sr, ph = 2 * Math.PI * n.f * t;
      let v = n.sq ? (Math.sin(ph) >= 0 ? 1 : -1) * 0.6 : Math.sin(ph);
      const fade = Math.min(1, i / (sr * 0.01), (len - i) / (sr * 0.03));
      out[i] = v * fade * (n.v || 0.6);
    }
    return out;
  }).concat([]);
  let total = 0;
  const seq = [];
  notes.forEach((n, i) => { seq.push(parts[i]); total += parts[i].length; const gap = Math.floor(sr * (n.gap || 0)); if (gap) { seq.push(new Float32Array(gap)); total += gap; } });
  const buf = new ArrayBuffer(44 + total * 2), dv = new DataView(buf);
  const w = (o, s) => [...s].forEach((c, i) => dv.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); dv.setUint32(4, 36 + total * 2, true); w(8, "WAVE"); w(12, "fmt ");
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, sr, true); dv.setUint32(28, sr * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
  w(36, "data"); dv.setUint32(40, total * 2, true);
  let pos = 44;
  seq.forEach(a => a.forEach(x => { dv.setInt16(pos, Math.max(-1, Math.min(1, x)) * 32767, true); pos += 2; }));
  return new Blob([buf], {type: "audio/wav"});
}
const SOUNDS = {
  done: [{f: 523.25, d: 0.12}, {f: 659.25, d: 0.12}, {f: 783.99, d: 0.12}, {f: 1046.5, d: 0.35}],
  error: [{f: 220, d: 0.28, sq: true, gap: 0.12}, {f: 220, d: 0.28, sq: true, gap: 0.12}, {f: 165, d: 0.5, sq: true}]
};
// Свои звуки: extension/sounds/done.(mp3|wav|ogg) и error.(mp3|wav|ogg). Нет файла - играет встроенный сигнал.
const EXTS = ["mp3", "wav", "ogg"];
const custom = {};
async function loadCustom(kind, fetchFn) {
  if (kind in custom) return custom[kind];
  custom[kind] = null;
  for (const ext of EXTS) {
    try {
      const r = await fetchFn(`sounds/${kind}.${ext}`);
      if (r && r.ok) { custom[kind] = await r.blob(); break; }
    } catch (e) {}
  }
  return custom[kind];
}
function playBlob(blob, stopAfterMs) {
  const a = new Audio(URL.createObjectURL(blob));
  a.volume = 0.8;
  const t = setTimeout(() => a.pause(), stopAfterMs || 8000);
  a.addEventListener("ended", () => clearTimeout(t));
  return a.play();
}
async function play(kind) {
  const own = await loadCustom(kind, fetch);
  if (own) {
    try { await playBlob(own); return; } catch (e) { custom[kind] = null; }   // файл не воспроизводится: играем встроенный
  }
  playBlob(wav(SOUNDS[kind]), 4000).catch(() => {});
}
if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.onMessage) {
  chrome.runtime.onMessage.addListener(m => {
    if (!m || m.target !== "offscreen" || !SOUNDS[m.kind]) return;
    play(m.kind);
  });
}
if (typeof module !== "undefined") module.exports = {wav, SOUNDS, loadCustom, custom};
