import React, { useEffect, useRef, useMemo } from "react";
import type { JarisState } from "../hooks/useJarisSocket";

// Vertex shader — simple fullscreen triangle
const vertex = `
  attribute vec2 position;
  void main() {
    gl_Position = vec4(position, 0.0, 1.0);
  }
`;

// Fragment shader — simplex noise energy orb
const fragment = `
  precision highp float;

  uniform float iTime;
  uniform vec2 iResolution;
  uniform float hue;
  uniform float hover;
  uniform float rot;
  uniform float hoverIntensity;
  uniform float energy;

  // Simplex 3D noise
  vec4 permute(vec4 x) { return mod(((x*34.0)+1.0)*x, 289.0); }
  vec4 taylorInvSqrt(vec4 r) { return 1.79284291400159 - 0.85373472095314 * r; }

  float snoise(vec3 v) {
    const vec2 C = vec2(1.0/6.0, 1.0/3.0);
    const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);

    vec3 i  = floor(v + dot(v, C.yyy));
    vec3 x0 = v - i + dot(i, C.xxx);

    vec3 g = step(x0.yzx, x0.xyz);
    vec3 l = 1.0 - g;
    vec3 i1 = min(g.xyz, l.zxy);
    vec3 i2 = max(g.xyz, l.zxy);

    vec3 x1 = x0 - i1 + C.xxx;
    vec3 x2 = x0 - i2 + C.yyy;
    vec3 x3 = x0 - D.yyy;

    i = mod(i, 289.0);
    vec4 p = permute(permute(permute(
              i.z + vec4(0.0, i1.z, i2.z, 1.0))
            + i.y + vec4(0.0, i1.y, i2.y, 1.0))
            + i.x + vec4(0.0, i1.x, i2.x, 1.0));

    float n_ = 1.0/7.0;
    vec3 ns = n_ * D.wyz - D.xzx;

    vec4 j = p - 49.0 * floor(p * ns.z * ns.z);

    vec4 x_ = floor(j * ns.z);
    vec4 y_ = floor(j - 7.0 * x_);

    vec4 x = x_ * ns.x + ns.yyyy;
    vec4 y = y_ * ns.x + ns.yyyy;
    vec4 h = 1.0 - abs(x) - abs(y);

    vec4 b0 = vec4(x.xy, y.xy);
    vec4 b1 = vec4(x.zw, y.zw);

    vec4 s0 = floor(b0) * 2.0 + 1.0;
    vec4 s1 = floor(b1) * 2.0 + 1.0;
    vec4 sh = -step(h, vec4(0.0));

    vec4 a0 = b0.xzyw + s0.xzyw * sh.xxyy;
    vec4 a1 = b1.xzyw + s1.xzyw * sh.zzww;

    vec3 p0 = vec3(a0.xy, h.x);
    vec3 p1 = vec3(a0.zw, h.y);
    vec3 p2 = vec3(a1.xy, h.z);
    vec3 p3 = vec3(a1.zw, h.w);

    vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));
    p0 *= norm.x;
    p1 *= norm.y;
    p2 *= norm.z;
    p3 *= norm.w;

    vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
    m = m * m;
    return 42.0 * dot(m*m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
  }

  // Rotate 2D
  vec2 rotate2D(vec2 p, float a) {
    float c = cos(a);
    float s = sin(a);
    return vec2(p.x * c - p.y * s, p.x * s + p.y * c);
  }

  void main() {
    vec2 uv = (gl_FragCoord.xy - 0.5 * iResolution.xy) / min(iResolution.x, iResolution.y);

    // Apply rotation
    uv = rotate2D(uv, rot);

    // Distance from center
    float d = length(uv);

    // Noise-based distortion
    float t = iTime * 0.5;
    vec3 noiseCoord = vec3(uv * 2.5 + hover * 0.3, t);
    float n = snoise(noiseCoord) * 0.5 + 0.5;

    // Second noise layer for detail
    float n2 = snoise(noiseCoord * 2.0 + vec3(100.0)) * 0.5 + 0.5;

    // Orb shape — soft circle with noise distortion
    float distortion = hover * 0.15 * n + hoverIntensity * 0.08 * n2;
    float orbRadius = 0.32 + distortion + energy * 0.04 * sin(iTime * 3.0);
    float orb = smoothstep(orbRadius + 0.08, orbRadius - 0.02, d);

    // Inner glow
    float innerGlow = smoothstep(0.3, 0.0, d) * 0.6;

    // Outer glow (halo)
    float outerGlow = smoothstep(0.6, 0.2, d) * 0.3;

    // Pulsing ring
    float ring = smoothstep(0.01, 0.0, abs(d - orbRadius - 0.02)) * 0.5;

    // Color palette — base purple/cyan/deep-blue
    vec3 purple = vec3(0.612, 0.263, 0.996);    // #9C43FE
    vec3 cyan   = vec3(0.298, 0.761, 0.914);    // #4CC2E9
    vec3 deep   = vec3(0.063, 0.078, 0.400);    // #101466

    // Hue shift based on state
    float hueAngle = hue * 6.283;
    vec3 hueShift = vec3(
      cos(hueAngle),
      cos(hueAngle - 2.094),
      cos(hueAngle + 2.094)
    ) * 0.15;

    // Mix colors based on noise and position
    vec3 col = mix(deep, purple, n * orb);
    col = mix(col, cyan, n2 * 0.4 * orb);
    col += hueShift * orb;

    // Add glows
    col += purple * innerGlow * (0.7 + energy * 0.3);
    col += cyan * outerGlow * (0.4 + energy * 0.2);
    col += (purple + cyan) * 0.5 * ring * (1.0 + energy);

    // Energy sparkles
    float sparkle = snoise(vec3(uv * 8.0, iTime * 2.0));
    sparkle = pow(max(sparkle, 0.0), 3.0) * energy * 0.4;
    col += vec3(0.8, 0.9, 1.0) * sparkle * orb;

    // Vignette
    float vignette = 1.0 - smoothstep(0.4, 0.75, d);

    // Final composite
    col *= vignette;

    // Ensure background is transparent-ish dark
    float alpha = max(orb * 0.95, max(outerGlow * 0.6, ring * 0.3));

    gl_FragColor = vec4(col, alpha);
  }
`;

// State-based animation targets
const STATE_CONFIGS: Record<
  JarisState,
  { hue: number; hover: number; rotSpeed: number; hoverIntensity: number; energy: number }
> = {
  idle: { hue: 0.0, hover: 0.0, rotSpeed: 0.1, hoverIntensity: 0.0, energy: 0.0 },
  listening: { hue: 0.05, hover: 0.5, rotSpeed: 0.2, hoverIntensity: 0.4, energy: 0.3 },
  processing: { hue: 0.15, hover: 0.3, rotSpeed: 0.8, hoverIntensity: 0.6, energy: 0.5 },
  speaking: { hue: 0.08, hover: 0.7, rotSpeed: 0.3, hoverIntensity: 0.8, energy: 0.8 },
};

interface Props {
  state: JarisState;
}

// Lerp helper
function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export default function VoicePoweredOrb({ state }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const glRef = useRef<WebGLRenderingContext | null>(null);
  const programRef = useRef<WebGLProgram | null>(null);
  const uniformsRef = useRef<Record<string, WebGLUniformLocation | null>>({});
  const animRef = useRef<number>(0);
  const startTimeRef = useRef<number>(Date.now());
  const currentRef = useRef({
    hue: 0,
    hover: 0,
    rot: 0,
    rotSpeed: 0.1,
    hoverIntensity: 0,
    energy: 0,
  });

  const target = useMemo(() => STATE_CONFIGS[state], [state]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const gl = canvas.getContext("webgl", {
      alpha: true,
      premultipliedAlpha: false,
      antialias: true,
    });
    if (!gl) return;
    glRef.current = gl;

    // Compile shaders
    const vs = gl.createShader(gl.VERTEX_SHADER)!;
    gl.shaderSource(vs, vertex);
    gl.compileShader(vs);

    const fs = gl.createShader(gl.FRAGMENT_SHADER)!;
    gl.shaderSource(fs, fragment);
    gl.compileShader(fs);

    if (!gl.getShaderParameter(fs, gl.COMPILE_STATUS)) {
      console.error("Fragment shader error:", gl.getShaderInfoLog(fs));
    }

    const program = gl.createProgram()!;
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);
    programRef.current = program;

    // Fullscreen triangle
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 3, -1, -1, 3]),
      gl.STATIC_DRAW
    );

    const posAttr = gl.getAttribLocation(program, "position");
    gl.enableVertexAttribArray(posAttr);
    gl.vertexAttribPointer(posAttr, 2, gl.FLOAT, false, 0, 0);

    // Get uniform locations
    gl.useProgram(program);
    uniformsRef.current = {
      iTime: gl.getUniformLocation(program, "iTime"),
      iResolution: gl.getUniformLocation(program, "iResolution"),
      hue: gl.getUniformLocation(program, "hue"),
      hover: gl.getUniformLocation(program, "hover"),
      rot: gl.getUniformLocation(program, "rot"),
      hoverIntensity: gl.getUniformLocation(program, "hoverIntensity"),
      energy: gl.getUniformLocation(program, "energy"),
    };

    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    return () => {
      gl.deleteProgram(program);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
    };
  }, []);

  // Resize handler
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const resizeObserver = new ResizeObserver(() => {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      canvas.width = rect.width * dpr;
      canvas.height = rect.height * dpr;
    });

    resizeObserver.observe(canvas);
    return () => resizeObserver.disconnect();
  }, []);

  // Animation loop
  useEffect(() => {
    const animate = () => {
      const gl = glRef.current;
      const program = programRef.current;
      const u = uniformsRef.current;
      const canvas = canvasRef.current;

      if (!gl || !program || !canvas) {
        animRef.current = requestAnimationFrame(animate);
        return;
      }

      const cur = currentRef.current;
      const lerpSpeed = 0.03;

      // Smoothly interpolate toward target
      cur.hue = lerp(cur.hue, target.hue, lerpSpeed);
      cur.hover = lerp(cur.hover, target.hover, lerpSpeed);
      cur.rotSpeed = lerp(cur.rotSpeed, target.rotSpeed, lerpSpeed);
      cur.hoverIntensity = lerp(cur.hoverIntensity, target.hoverIntensity, lerpSpeed);
      cur.energy = lerp(cur.energy, target.energy, lerpSpeed);
      cur.rot += cur.rotSpeed * 0.016; // ~60fps dt

      const t = (Date.now() - startTimeRef.current) / 1000;

      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0.039, 0.039, 0.059, 0.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      gl.useProgram(program);
      gl.uniform1f(u.iTime, t);
      gl.uniform2f(u.iResolution, canvas.width, canvas.height);
      gl.uniform1f(u.hue, cur.hue);
      gl.uniform1f(u.hover, cur.hover);
      gl.uniform1f(u.rot, cur.rot);
      gl.uniform1f(u.hoverIntensity, cur.hoverIntensity);
      gl.uniform1f(u.energy, cur.energy);

      gl.drawArrays(gl.TRIANGLES, 0, 3);

      animRef.current = requestAnimationFrame(animate);
    };

    animRef.current = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(animRef.current);
  }, [target]);

  return (
    <div className="relative w-full h-full flex items-center justify-center">
      <canvas
        ref={canvasRef}
        className="w-full h-full"
        style={{ display: "block" }}
      />
      {/* Ambient glow behind the orb using CSS */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            state === "speaking"
              ? "radial-gradient(circle at center, rgba(76, 194, 233, 0.08) 0%, transparent 60%)"
              : state === "listening"
              ? "radial-gradient(circle at center, rgba(156, 67, 254, 0.06) 0%, transparent 60%)"
              : state === "processing"
              ? "radial-gradient(circle at center, rgba(156, 67, 254, 0.04) 0%, transparent 60%)"
              : "radial-gradient(circle at center, rgba(16, 20, 102, 0.03) 0%, transparent 60%)",
          transition: "background 1s ease",
        }}
      />
    </div>
  );
}
