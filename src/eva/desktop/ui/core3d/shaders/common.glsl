// Shared by every solid: the camera, the theme, the voice and a small photographic studio.

uniform mat4 uVP, uGroup, uM;
uniform vec3 uEye, uA, uB, uKey;
uniform float uTime, uLevel, uCore, uLight, uBands[32];
float sq(float x) { return x * x; }  // pow() of a negative number is undefined
float band(float x) { x = clamp(x, 0.0, 0.999) * 31.0; int i = int(x); return mix(uBands[i], uBands[min(i + 1, 31)], smoothstep(0.0, 1.0, fract(x))); }
// What polished metal sees: a large soft light above, a narrow strip left, a coloured strip right.
vec3 studio(vec3 d, float rough) {
  float s = mix(0.05, 0.55, rough);
  vec3 c = mix(uB * 0.010, uKey * 0.045, smoothstep(-0.9, 0.9, d.y)) + uLight * 0.10;
  float box = smoothstep(0.50 - s, 0.50 + s, d.y) * smoothstep(-0.55 - s, 0.15 + s, d.z) * (1.0 - smoothstep(0.55 - s, 0.62 + s, abs(d.x + 0.12)));
  float left = exp(-sq((d.x + 0.80) / (0.07 + s * 0.45))) * smoothstep(-0.75, 0.35, d.y);
  float right = exp(-sq((d.x - 0.84) / (0.06 + s * 0.45))) * (1.0 - smoothstep(-0.4, 0.8, d.y));
  float low = exp(-sq((d.y + 0.72) / (0.05 + s * 0.35))) * smoothstep(-0.2, 0.6, d.z);
  float front = smoothstep(0.62, 1.0, d.z) * smoothstep(-0.7, 0.55, d.y + d.x * 0.35) * 0.20;
  return c + (uKey * (front + box * 1.15 + left * 0.85) + uA * right * 0.75 + uB * low * 0.35) * mix(1.0, 0.62, rough);
}
vec3 metal(vec3 P, vec3 N, vec3 V, vec3 tint, float rough) {
  vec3 R = reflect(-V, N); float nv = max(dot(N, V), 0.0);
  vec3 F = tint + (1.0 - tint) * pow(1.0 - nv, 5.0) * (1.0 - rough * 0.6);
  vec3 c = studio(R, rough) * F, L = -P; float d2 = dot(L, L); L /= sqrt(d2 + 1e-4);
  float nl = max(dot(N, L), 0.0), sp = pow(max(dot(R, L), 0.0), mix(60.0, 7.0, rough));
  return c + uA * uCore * (nl * 0.20 * tint + sp * 0.75 * F) / (0.22 + d2);
}
