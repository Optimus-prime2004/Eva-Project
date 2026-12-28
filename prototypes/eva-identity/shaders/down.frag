precision highp float; in vec2 vC; out vec4 o; uniform sampler2D uTex; uniform vec2 uPx; uniform float uFirst;
vec3 t(vec2 d) { vec3 c = min(texture(uTex, vC + d * uPx).rgb, vec3(12.0)); return uFirst > 0.5 ? c / (1.0 + 0.25 * max(c.r, max(c.g, c.b))) : c; }
void main() { vec3 c = t(vec2(0)) * 0.25 + (t(vec2(-1, -1)) + t(vec2(1, -1)) + t(vec2(-1, 1)) + t(vec2(1, 1))) * 0.125 + (t(vec2(-2, 0)) + t(vec2(2, 0)) + t(vec2(0, 2)) + t(vec2(0, -2))) * 0.0625;
  if (uFirst > 0.5) { float l = max(c.r, max(c.g, c.b)); c *= smoothstep(0.30, 1.10, l); } o = vec4(c, 1.0); }
