// Fine marks and the voice spectrum: many small plates around a circle, drawn in one go.
layout(location=0) in vec3 aP; uniform float uN, uR, uLen, uWide, uZ, uMode, uFrom, uSpan, uPhase; out float vA; out float vY;
void main() {
  float i = float(gl_InstanceID), u = i / uN, a = uFrom + uSpan * u, len = uLen, w = uWide; vA = 1.0;
  if (uMode < 0.5) { bool ten = mod(i, 10.0) < 0.5, five = mod(i, 5.0) < 0.5; len *= ten ? 1.0 : five ? 0.62 : 0.34; vA = ten ? 1.0 : 0.42; }
  else { float m = abs(fract(u * 2.0 + uPhase) * 2.0 - 1.0), b = band(m); len = uLen * (0.05 + b); vA = 0.25 + 0.95 * b; }
  vec2 d = vec2(cos(a), sin(a)), t = vec2(-d.y, d.x); vY = aP.y;
  gl_Position = uVP * uGroup * uM * vec4(d * (uR + aP.y * len) + t * aP.x * w, uZ, 1.0);
}
