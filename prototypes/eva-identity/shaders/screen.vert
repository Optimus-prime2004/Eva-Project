out vec2 vC; void main() { vC = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(vC * 2.0 - 1.0, 0.0, 1.0); }
