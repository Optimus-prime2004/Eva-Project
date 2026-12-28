in vec3 vW, vN, vL; in vec2 vG; in float vB; out vec4 o; uniform vec3 uTint, uEmit; uniform float uFlow, uFlowOn, uTo, uClosed;
void main() {
  vec3 V = normalize(uEye - vW), N = normalize(vN); if (dot(N, V) < 0.0) N = -N; float nv = max(dot(N, V), 0.0), e = abs(vG.y), aa = fwidth(vG.y) * 1.5;
  vec3 film = mix(uA, uB, 0.5 + 0.5 * sin(3.6 * nv + vG.x * 5.0 + vB * 1.4));
  vec3 c = metal(vW, N, V, mix(uTint, film, 0.45), 0.28) + film * (0.035 + 0.22 * pow(1.0 - nv, 2.0));
  float rim = smoothstep(0.90 - aa, 0.965, e) * (1.0 - smoothstep(1.0 - aa * 0.5, 1.0, e)) ;
  float run = fract(vG.x * 1.0 - uFlow + vB * 0.333), pulse = exp(-pow((run - 0.5) * 7.0, 2.0)) * uFlowOn;
  float on = vG.x <= uTo ? 1.0 : 0.08; c += uEmit * on * (rim * (0.55 + 2.0 * pulse) + pulse * 0.16 * (1.0 - e));
  float tip = mix(smoothstep(0.0, 0.06, vG.x) * smoothstep(1.0, 0.94, vG.x), 1.0, uClosed); c *= 0.45 + 0.55 * smoothstep(-0.5, 0.35, vL.z); o = vec4(c * tip, tip);
}
