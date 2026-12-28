layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; layout(location=2) in vec2 aG;
out vec3 vW, vN, vL; out vec2 vG;
void main() { vec4 l = uM * vec4(aP, 1.0), w = uGroup * l; vL = l.xyz; vW = w.xyz; vN = mat3(uGroup) * mat3(uM) * aN; vG = aG; gl_Position = uVP * w; }
