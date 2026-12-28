// Three long bands wound round one axis. The axis itself can bend from a straight line into a ring.
layout(location=0) in vec3 aP; out vec3 vW, vN, vL; out vec2 vG; out float vB;
uniform float uN, uBend, uTwist, uRad, uWide, uLenR, uAmp, uShift, uTaper, uFold;
vec3 axisAt(float s, out vec3 T, out vec3 N) { float k = max(uBend, 0.001) * 6.28318, a = k * s; T = vec3(cos(a), sin(a), 0.0); N = vec3(-sin(a), cos(a), 0.0); float r = uLenR / k; return vec3(sin(a), 1.0 - cos(a), 0.0) * r - vec3(0.0, r * uBend, 0.0); }
vec3 at(float u, float v, float id) {
  float s = u - 0.5; vec3 T, N; vec3 c = axisAt(s, T, N); vec3 B = vec3(0.0, 0.0, 1.0);
  float end = mix(pow(max(sin(3.14159 * u), 0.0), 0.62), 1.0, smoothstep(0.75, 1.0, uBend) * uTaper), b = band(abs(s) * 1.7);
  float ph = 6.28318 * (uTwist * u + id / uN) + uShift, rad = uRad * end * (1.0 + uFold * 0.55 * sin(ph * 2.0 + uTime * 0.7)) * (1.0 + uAmp * b * 0.85);
  vec3 d = N * cos(ph) + B * sin(ph), t = -N * sin(ph) + B * cos(ph);
  return c + d * rad + normalize(t * 0.88 + T * 0.30) * v * uWide * mix(0.25, 1.0, end) * (1.0 + uAmp * b * 0.5);
}
void main() {
  float id = float(gl_InstanceID), u = aP.y, v = aP.x; vec3 p = at(u, v, id), du = at(u + 0.002, v, id) - p, dv = at(u, v + 0.05, id) - p;
  vec4 w = uGroup * uM * vec4(p, 1.0); vW = w.xyz; vL = p; vN = mat3(uGroup) * mat3(uM) * normalize(cross(du, dv)); vG = vec2(u, v); vB = id; gl_Position = uVP * w;
}
