// One surface, many shapes. The exponent takes it from octahedron (1) through sphere (2) to cube (8).
layout(location=0) in vec3 aP; out vec3 vW, vN, vL; out vec2 vG;
uniform float uP, uTwist, uWave, uSlice, uFlat, uDish, uFluid, uBreak;
vec3 shape(vec3 d) {
  float y = d.y; 
  float tw = uTwist * y * 1.5; d.xz = mat2(cos(tw), -sin(tw), sin(tw), cos(tw)) * d.xz;
  vec3 q = pow(abs(d) + 1e-4, vec3(uP)); float r = pow(q.x + q.y + q.z, -1.0 / uP); r = mix(r, 1.0, smoothstep(2.0, 1.0, uP) * 0.0);
  vec3 p = d * r * mix(1.0, 0.80, smoothstep(2.0, 8.0, uP)) * mix(1.0, 1.16, smoothstep(2.0, 1.1, uP));
  float lat = acos(clamp(d.y, -1.0, 1.0)) / 3.14159, w = band((lat * 2.0 - 1.0) * (lat * 2.0 - 1.0));
  float a = uWave * (w * 0.11 * sin(lat * 15.0 - uTime * 3.2) + 0.09 * band(0.5 + 0.5 * d.x) * sin(d.x * 5.0 + uTime * 2.1) * smoothstep(1.0, 0.6, abs(d.y)) + uLevel * 0.06);
  a += uFluid * 0.10 * (sin(d.x * 3.1 + uTime * 0.9) * cos(d.y * 3.7 - uTime * 0.7) + sin(d.z * 4.3 + uTime * 1.1 + d.x * 2.0));
  a -= uDish * 0.42 * smoothstep(0.52, 1.0, d.z) * (1.0 - 0.25 * uLevel);
  a += uBreak * 0.085 * (smoothstep(-0.07, 0.07, d.x + d.y * 0.6 - 0.15) - 0.5);
  float gap = uSlice * 0.13 * smoothstep(0.62, 1.0, abs(fract((y * 0.62 + 0.5) * 5.0) * 2.0 - 1.0));
  p *= 1.0 + a - gap; p.y *= mix(1.0, 0.16, uFlat); p.xz *= mix(1.0, 1.12, uFlat); return p * 0.80;
}
void main() {
  vec3 d = normalize(aP), t = normalize(cross(d, abs(d.y) < 0.9 ? vec3(0, 1, 0) : vec3(1, 0, 0))), b = cross(d, t); float e = 0.012;
  vec3 p = shape(d), n = normalize(cross(shape(normalize(d + t * e)) - p, shape(normalize(d + b * e)) - p)); if (dot(n, p) < 0.0) n = -n;
  vec4 w = uGroup * uM * vec4(p, 1.0); vW = w.xyz; vL = d; vN = mat3(uGroup) * mat3(uM) * n; vG = vec2(d.y * 0.5 + 0.5, 0.0); gl_Position = uVP * w;
}
