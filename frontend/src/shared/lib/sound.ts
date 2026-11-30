import { usePreferences } from "./preferences";

let ctx: AudioContext | null = null;

/** Browsers allow sound only after a click: call this from one. */
export function unlockSound() {
  try {
    ctx ??= new AudioContext();
    void ctx.resume();
  } catch {
    ctx = null;
  }
}

function tone(freq: number, at: number, length: number, volume: number, type: OscillatorType) {
  if (!ctx || ctx.state !== "running" || !usePreferences.getState().sound) return;
  const t = ctx.currentTime + at;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.value = freq;
  gain.gain.setValueAtTime(0, t);
  gain.gain.linearRampToValueAtTime(volume, t + 0.008);
  gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
  osc.connect(gain).connect(ctx.destination);
  osc.start(t);
  osc.stop(t + length + 0.02);
}

/** A book passes under the ribbon. */
export const tick = () => tone(190 + Math.random() * 40, 0, 0.06, 0.12, "triangle");
/** The ribbon drops on the chosen book. */
export const thud = () => tone(82, 0, 0.35, 0.3, "sine");
/** The book opens. */
export const fanfare = () => [392, 523.25, 659.25, 783.99, 1046.5].forEach((f, i) => tone(f, i * 0.11, i === 4 ? 1.6 : 0.7, 0.13, "triangle"));
