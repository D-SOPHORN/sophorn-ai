// Sound of the game: one relaxed music loop (music.mp3, own code) and soft low effects made here. Nothing bright, nothing loud.
let ac, out, bus, rainG, muted = 0, wantRain = 0, streak = 0, lastCoin = 0; const LOOP = 83.47825396825397, PRE = .5; // the file holds half a second of the loop on both sides
try { muted = +localStorage.tukmute ? 1 : 0; } catch { }
const vol = (n, v, t = .15) => { n.gain.cancelScheduledValues(ac.currentTime); n.gain.setTargetAtTime(v, ac.currentTime, t); };
const noise = s => { const b = ac.createBuffer(1, ac.sampleRate * s, ac.sampleRate), d = b.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; return b; }; let hiss;
export const unlock = () => { // browsers allow sound only after a tap
  if (ac) { if (ac.state !== 'running' && !document.hidden) ac.resume(); return; }
  const C = window.AudioContext || window.webkitAudioContext; if (!C) return; ac = new C(); out = ac.createGain(); out.gain.value = muted ? 0 : 1; const lim = ac.createDynamicsCompressor(); out.connect(lim).connect(ac.destination); bus = ac.createGain(); bus.gain.value = 0; bus.connect(out); hiss = noise(2);
  const r = ac.createBufferSource(), f = ac.createBiquadFilter(); r.buffer = hiss; r.loop = true; f.type = 'lowpass'; f.frequency.value = 1100; rainG = ac.createGain(); rainG.gain.value = 0; r.connect(f).connect(rainG).connect(out); r.start(); if (wantRain) vol(rainG, .05, .8);
  fetch('music.mp3').then(r => r.arrayBuffer()).then(b => new Promise((ok, no) => ac.decodeAudioData(b, ok, no))).then(b => { const s = ac.createBufferSource(); s.buffer = b; s.loop = true; s.loopStart = PRE; s.loopEnd = PRE + LOOP; s.connect(bus); s.start(0, PRE); vol(bus, .32, .6); }).catch(() => { });
};
const go = f => (...a) => { if (ac && ac.state === 'running' && !muted) f(ac.currentTime, ...a); };
const tone = (t, f0, f1, len, g, type = 'sine', to = out) => { const o = ac.createOscillator(), v = ac.createGain(); o.type = type; o.frequency.setValueAtTime(f0, t); o.frequency.exponentialRampToValueAtTime(f1, t + len * .6); v.gain.setValueAtTime(.0001, t); v.gain.exponentialRampToValueAtTime(g, t + .006); v.gain.exponentialRampToValueAtTime(.0001, t + len); o.connect(v).connect(to); o.start(t); o.stop(t + len + .02); };
const air = (t, a, b, len, g, pan = 0) => { const s = ac.createBufferSource(), f = ac.createBiquadFilter(), v = ac.createGain(), p = ac.createStereoPanner ? ac.createStereoPanner() : ac.createGain(); s.buffer = hiss; f.type = 'lowpass'; f.Q.value = .8; f.frequency.setValueAtTime(a, t); f.frequency.exponentialRampToValueAtTime(b, t + len * .45); f.frequency.exponentialRampToValueAtTime(a * .6, t + len); v.gain.setValueAtTime(.0001, t); v.gain.exponentialRampToValueAtTime(g, t + len * .35); v.gain.exponentialRampToValueAtTime(.0001, t + len); if (p.pan) { p.pan.setValueAtTime(pan * .4, t); p.pan.linearRampToValueAtTime(pan * .95, t + len); } s.connect(f).connect(v).connect(p).connect(out); s.start(t, Math.random()); s.stop(t + len + .02); };
const wood = (t, f, g = .16) => { tone(t, f, f, .32, g); tone(t, f * 3.9, f * 3.9, .05, g * .14); }, N = [261.6, 293.7, 329.6, 392, 440, 523.3];
export const lane = go((t, dir) => { air(t, 260, 1250, .28, .85, dir); tone(t, 150, 95, .14, .3); });                       // left or right: soft swoosh to that side + a small tyre bump
export const coin = go(t => { streak = t - lastCoin < 1.2 ? Math.min(streak + 1, 5) : 0; lastCoin = t; wood(t, N[streak], .17); });    // climbs a step with every coin in a row
export const hop = go(t => { wood(t, N[0]); wood(t + .11, N[3]); tone(t + .02, 120, 60, .16, .22); });                          // passenger gets in
export const paid = go(t => { [0, 2, 3, 5].forEach((n, i) => wood(t + i * .1, N[n], .17)); });
export const miss = go(t => { wood(t, N[2], .12); wood(t + .15, N[0], .12); });
export const crash = go(t => { tone(t, 125, 38, .5, .6); air(t, 900, 420, .45, .5); vol(bus, .12, .05); setTimeout(() => ac && vol(bus, .32, .9), 1100); });
export const tap = go(t => tone(t, 240, 170, .09, .2));
export const rain = on => { wantRain = on; if (rainG) vol(rainG, on ? .05 : 0, .8); };
export const isMuted = () => muted; export const mute = m => { muted = m ? 1 : 0; try { localStorage.tukmute = muted; } catch { } if (ac) vol(out, muted ? 0 : 1, .05); };
document.addEventListener('visibilitychange', () => { if (ac) document.hidden ? ac.suspend() : ac.resume(); });
export const tap4rec = () => ({ ac, out, bus }); // used by rec.mjs only
