// The light inside: filaments drawn towards the centre (0), a plain soft light (1), a single line (2).
in vec2 vC; out vec4 o; uniform vec3 uEmit; uniform float uKind, uAlpha, uPower;
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.0), f.x), f.y); }
void main() {
  float r = length(vC); vec3 c; float a;
  if (uKind < 0.5) {
    float an = atan(vC.y, vC.x), k = 0.0, amp = 0.6; vec2 p = vec2(cos(an), sin(an)) * 2.2 + vec2(r * 2.6 - uTime * 0.35 * uPower);
    for (int i = 0; i < 3; i++) { k += amp * noise(p * (1.0 + float(i) * 1.9)); amp *= 0.5; }
    float fil = pow(max(0.0, 1.0 - abs(k * 2.0 - 1.05)), 7.0), body = pow(max(0.0, 1.0 - r), 1.6), ring = exp(-sq((r - 0.86) * 26.0));
    c = mix(uB, uA, (1.0 - smoothstep(0.1, 1.0, r))) * (fil * 0.9 * (1.0 - smoothstep(0.72, 1.0, r)) * smoothstep(0.05, 0.5, r) + body * 0.55 + ring * 0.5) + vec3(1.0) * exp(-r * r * 16.0) * 0.7; c *= uPower * (1.0 + uLevel * 0.7); a = (1.0 - smoothstep(0.94, 1.0, r)) * 0.92;
  } else if (uKind < 1.5) { float g = pow(max(0.0, 1.0 - r), 2.6); c = uEmit * g; a = g * uLight * 0.4; }
  else { float g = exp(-sq(vC.y * 26.0)) * pow(max(0.0, 1.0 - abs(vC.x)), 0.7) + 0.16 * exp(-sq(vC.y * 5.0)) * sq(max(0.0, 1.0 - abs(vC.x))); c = uEmit * g; a = g * uLight; }
  o = vec4(c, a) * uAlpha;  // written as one product: Intel's driver returns black for c * uAlpha here
}
