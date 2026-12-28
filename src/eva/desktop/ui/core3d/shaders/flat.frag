in float vA, vY; out vec4 o; uniform vec3 uEmit; uniform float uAlpha;
void main() { float a = vA * uAlpha; o = vec4(uEmit * a, a * mix(0.0, 0.9, uLight)); }
