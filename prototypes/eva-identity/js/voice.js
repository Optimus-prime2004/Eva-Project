// A made-up voice: loudness and tone for the animations. Nothing here listens to anything.
'use strict';
// Syllables come and go, words are separated by short gaps, and three moving tone peaks stand in for vowels.
function speechAt(t, out, gate = 1) {
  const syll = Math.pow(Math.abs(Math.sin(t * 8.2 + .8 * Math.sin(t * 1.7))), .7), word = smooth(-.72, -.35, Math.sin(t * 2.35 + Math.sin(t * .71))), l = clamp((.22 + .78 * syll) * word * (.75 + .25 * Math.sin(t * 1.3)) * gate);
  const f1 = 4 + 3 * Math.sin(t * 3.1), f2 = 12 + 5 * Math.sin(t * 2.3 + 1), f3 = 22 + 4 * Math.sin(t * 1.9 + 2);
  for (let i = 0; i < 32; i++) { const g = (c, w, a) => a * Math.exp(-Math.pow((i - c) / w, 2)), x = l * Math.min(1, g(f1, 3.6, 1) + g(f2, 4.2, .72) + g(f3, 5, .42) + .10 * (1 + Math.sin(i * 1.9 + t * 9)) * .5); out[i] += (x - out[i]) * (x > out[i] ? .55 : .22); }
  return l;
}
