// Film-like response, controlled glow, a soft edge to the picture and noise against banding.
precision highp float; in vec2 vC; out vec4 o; uniform sampler2D uTex, uBloom; uniform vec3 uTintA; uniform float uGlow, uLight, uSeed;
vec3 film(vec3 x) { return clamp(x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
void main() {
  vec2 q = vC - 0.5; float ab = dot(q, q) * 0.006; vec4 s = texture(uTex, vC); s.r = texture(uTex, vC - q * ab).r; s.b = texture(uTex, vC + q * ab).b;
  vec3 b = texture(uBloom, vC).rgb * uGlow; float edge = smoothstep(0.5, 0.36, max(abs(q.x), abs(q.y))) ; edge *= smoothstep(0.52, 0.40, length(q)) * 0.6 + 0.4;
  vec3 c; float a;
  if (uLight < 0.5) { c = pow(film((s.rgb + b) * 1.05), vec3(1.0 / 2.2)); float l = max(c.r, max(c.g, c.b)); a = max(s.a, l); }
  else { vec3 m = pow(film(s.rgb * 1.25 / max(s.a, 0.02)), vec3(1.0 / 2.2)); float g = clamp(dot(b, vec3(0.5)), 0.0, 0.65) * (1.0 - s.a); c = m * s.a + uTintA * g; a = s.a + g; }
  c += (fract(sin(dot(gl_FragCoord.xy + uSeed, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0; o = vec4(max(c, 0.0), clamp(a, 0.0, 1.0)) * edge;
}
