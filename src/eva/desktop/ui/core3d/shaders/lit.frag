in vec3 vW, vN, vL; in vec2 vG; out vec4 o;
uniform vec3 uTint, uEmit; uniform float uRough, uAlpha, uClip, uTo, uBrush, uGlass, uDeep;
float tintless(vec3 N, vec3 V) { return pow(1.0 - max(dot(N, V), 0.0), 4.0); }
void main() {
  if (length(vL.xy) > uClip) discard;
  vec3 V = normalize(uEye - vW), N = normalize(vN); if (dot(N, V) < 0.0) N = -N;
  if (uBrush > 0.0) { float r = length(vL.xy); N = normalize(N + uBrush * vec3(vL.xy / (r + 1e-3), 0.0) * (sin(r * 420.0) + 0.6 * sin(r * 977.0)) * 0.035); }
  vec3 c = metal(vW, N, V, uTint, uRough);
  // Parts deep inside see less of the room; a fine edge of light separates one part from the next.
  c *= mix(1.0, smoothstep(-0.34, 0.05, vL.z), uDeep); c += uKey * tintless(N, V) * 0.05 * (1.0 - uLight);
  float on = vG.x <= uTo ? 1.0 : 0.045;
  c += uEmit * vG.y * on;
  if (uAlpha <= 0.0) { o = vec4(uEmit * vG.y * on, vG.y * uLight * 0.6 * step(0.01, max(uEmit.r, max(uEmit.g, uEmit.b)))); return; }  // only light
  c = min(c, vec3(2.6)); float a = uAlpha;
  if (uGlass > 0.0) { float f = pow(1.0 - max(dot(N, V), 0.0), 2.6); a = mix(uAlpha, 0.10 + 0.75 * f, uGlass); c = c * (0.35 + f) + uA * f * 0.10; o = vec4(c * (0.25 + 0.75 * f), a * 0.45); return; }
  o = vec4(c * a, a);
}
