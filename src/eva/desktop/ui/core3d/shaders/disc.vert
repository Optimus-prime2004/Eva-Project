layout(location=0) in vec3 aP; uniform float uR; out vec2 vC; void main() { vC = aP.xy; gl_Position = uVP * uGroup * uM * vec4(aP.xy * uR, 0.0, 1.0); }
