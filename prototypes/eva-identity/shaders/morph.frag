in vec3 vW, vN, vL; in vec2 vG; out vec4 o; uniform vec3 uTint, uEmit; uniform float uTo, uLines, uFlow;
void main() {
  vec3 V = normalize(uEye - vW), N = normalize(vN); if (dot(N, V) < 0.0) N = -N; float nv = max(dot(N, V), 0.0);
  vec3 c = metal(vW * 0.0 + vec3(0.0, 0.0, 9.0), N, V, uTint, 0.10); float fr = pow(1.0 - nv, 3.2); c += mix(uA, uB, 0.5 + 0.5 * vL.y) * fr * 0.34;
  // energy runs along the level lines of a slowly turning field
  vec3 d = vL; float f = sin(d.x * 2.3 + uFlow * 0.31) + sin(d.y * 2.9 - uFlow * 0.23) + sin(d.z * 2.6 + uFlow * 0.19) + 0.7 * sin((d.x + d.y) * 3.7);
  float g = f * 1.9, l = abs(fract(g) - 0.5) / (fwidth(g) + 1e-4), line = 1.0 - smoothstep(0.35, 1.25, l), soft = exp(-pow((fract(g) - 0.5) * 5.0, 2.0));
  float run = 0.5 + 0.5 * sin(f * 3.0 + d.y * 4.0 - uFlow * 2.0), on = vG.x <= uTo ? 1.0 : 0.05;
  c += uEmit * on * uLines * (line * (0.10 + 1.5 * run * run * run) + soft * 0.05 * run * run) * (0.35 + 0.65 * nv); o = vec4(c, 1.0);
}
