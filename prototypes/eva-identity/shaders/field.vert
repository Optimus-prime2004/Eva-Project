// Field lines of a magnet, r = R sin2(theta), each a thin ribbon that always faces the camera.
layout(location=0) in vec3 aP; uniform float uN, uR, uWide, uAmp; out float vA; out float vY;
vec3 at(float s, float i) {
  float layer = mod(i, 2.0), th = mix(0.10, 3.0416, s), az = 6.28318 * i / uN + layer * 0.12, R = uR * (0.72 + 0.28 * layer);
  float r = R * pow(sin(th), 2.0) * (1.0 + uAmp * band(abs(s * 2.0 - 1.0)) * 0.34 * sin(s * 12.566 - uTime * 3.0 + i));
  return vec3(r * sin(th) * cos(az), r * cos(th) * 1.25, r * sin(th) * sin(az));
}
void main() {
  float i = float(gl_InstanceID); mat4 m = uVP * uGroup * uM; vec4 p = m * vec4(at(aP.y, i), 1.0), q = m * vec4(at(aP.y + 0.004, i), 1.0);
  vec2 d = normalize(q.xy / q.w - p.xy / p.w + 1e-6); p.xy += vec2(-d.y, d.x) * aP.x * uWide * p.w * 0.16; gl_Position = p;
  float run = fract(aP.y - uTime * 0.16 + i * 0.37); vA = 0.10 + 1.5 * exp(-pow((run - 0.5) * 9.0, 2.0)); vA *= smoothstep(0.0, 0.12, aP.y) * smoothstep(1.0, 0.88, aP.y); vY = aP.y;
}
