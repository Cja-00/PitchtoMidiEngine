import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';

export const sha = data => createHash('sha256').update(data).digest('hex');
export const readJSON = path => JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/, ''));
export const samples = (rate, ms) => Math.round(rate * ms / 1000);
export const hz = key => 440 * 2 ** ((key - 69) / 12);

export function encodeWav(audio, rate) {
  const b = Buffer.alloc(44 + 3 * audio.length);
  b.write('RIFF');
  b.writeUInt32LE(b.length - 8, 4);
  b.write('WAVEfmt ', 8);
  b.writeUInt32LE(16, 16);
  b.writeUInt16LE(1, 20);
  b.writeUInt16LE(1, 22);
  b.writeUInt32LE(rate, 24);
  b.writeUInt32LE(rate * 3, 28);
  b.writeUInt16LE(3, 32);
  b.writeUInt16LE(24, 34);
  b.write('data', 36);
  b.writeUInt32LE(audio.length * 3, 40);
  for (let i = 0; i < audio.length; ++i) {
    assert(Number.isFinite(audio[i]) && Math.abs(audio[i]) < 1, 'Invalid or clipping sample');
    b.writeIntLE(Math.round(audio[i] * 8388607), 44 + 3 * i, 3);
  }
  if (!(b.length % 2)) return b;
  b.writeUInt32LE(b.length - 7, 4);
  return Buffer.concat([b, Buffer.alloc(1)]);
}

export function decodeWav(b) {
  const tag = i => b.toString('ascii', i, i + 4);
  assert(tag(0) === 'RIFF' && tag(8) === 'WAVE', 'Expected RIFF WAV');
  const end = b.readUInt32LE(4) + 8;
  assert(end <= b.length, 'Truncated WAV');
  let data, fmt;
  for (let p = 12; p + 8 <= end;) {
    const len = b.readUInt32LE(p + 4);
    assert(p + 8 + len <= end, 'Truncated chunk');
    const chunk = b.subarray(p + 8, p + 8 + len);
    if (tag(p) === 'fmt ') fmt = chunk;
    if (tag(p) === 'data') {
      assert(!data, 'Multiple data chunks');
      data = chunk;
    }
    p += 8 + len + (len % 2);
  }
  assert(fmt?.length >= 16 && data?.length, 'Missing audio or format');
  let format = fmt.readUInt16LE();
  if (format === 65534) format = fmt.readUInt16LE(24);
  assert.equal(fmt.readUInt16LE(2), 1, 'Only mono DI accepted');
  const rate = fmt.readUInt32LE(4), bits = fmt.readUInt16LE(14), bytes = bits / 8;
  assert([44100, 48000].includes(rate), 'Expected 44.1 or 48 kHz');
  assert((format === 1 && [16, 24, 32].includes(bits)) || (format === 3 && bits === 32),
    'Expected PCM16/24/32 or float32');
  assert(fmt.readUInt16LE(12) === bytes && data.length % bytes === 0, 'Bad frame alignment');
  const audio = new Float64Array(data.length / bytes);
  let peak = 0, energy = 0, rails = 0;
  for (let i = 0; i < audio.length; i++) {
    const x = format === 3 ? data.readFloatLE(i * bytes) : data.readIntLE(i * bytes, bytes) / 2 ** (bits - 1);
    assert(Number.isFinite(x), 'Invalid sample');
    audio[i] = x;
    peak = Math.max(peak, Math.abs(x));
    energy += x * x;
    if (x <= -1 || x >= (format === 3 ? 1 : 1 - 2 ** (1 - bits))) rails++;
  }
  return {audio, rate, bits, format, frames: audio.length, peak, rails, rms: Math.sqrt(energy / audio.length), sha256: sha(b)};
}

export function random(seed) {
  let x = seed >>> 0;
  return () => {
    x = (Math.imul(1664525, x) + 1013904223) >>> 0;
    return x / 4294967296;
  };
}
