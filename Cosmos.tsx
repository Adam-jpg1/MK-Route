import React, { useEffect, useRef, useState } from "react";

// In scene coordinates the shadow radius is one. All rotations, lighting,
// dust and orbits are evaluated in the shader, independent of network state.
// Null geodesics in a Schwarzschild spacetime. In units of the Schwarzschild
// radius u=1/r and u''=1.5u²-u. Tabulate once for the first two disk crossings.
// The inverse radius is encoded across two channels for linear interpolation
// without relying on floating-point texture extensions.
function orbitTable() {
  const field = new Uint8Array(1024 * 512 * 2);
  const step = (2 * Math.PI) / 511;
  for (let x = 0; x < 1024; x++) {
    const impact = (((x + 0.5) * 5) / 1024) * ((3 * Math.sqrt(3)) / 2);
    let u = 0,
      v = 1 / impact;
    for (let j = 0; j < 512; j++) {
      const i = (j * 1024 + x) * 2;
      const encoded = Math.round(Math.min(u, 1) * 65535);
      field[i] = encoded >> 8;
      field[i + 1] = encoded & 255;
      v += 0.5 * step * u * (1.5 * u - 1);
      u += step * v;
      if (u <= 0) break;
      if (u >= 1) {
        field.fill(255, i, i + 2);
        for (let k = j + 1; k < 512; k++) {
          const h = (k * 1024 + x) * 2;
          field[h] = field[h + 1] = 255;
        }
        break;
      }
      v += 0.5 * step * u * (1.5 * u - 1);
    }
  }
  return field;
}
const sky = `
precision highp float;
uniform vec2 size, gaze;
uniform float time, center;
uniform sampler2D dust, orbits;
const float PI = 3.14159265;
mat2 rot(float a){float s=sin(a),c=cos(a);return mat2(c,s,-s,c);}
float hash(vec2 p){
 vec3 q=fract(p.xyx*vec3(.1031,.1030,.0973));
 q+=dot(q,q.yzx+33.33);
 return fract((q.x+q.y)*q.z);
}
float noise(vec2 p){
 vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float clouds(vec2 p){
 float v=0.,a=.51;
 for(int i=0;i<5;i++){v+=a*noise(p);p=rot(.72)*p*2.12+3.73;a*=.5;}
 return v;
}
vec3 stars(vec2 p,float scale){
 vec2 cell=floor(p*scale);
 float id=hash(cell);
 vec2 offset=fract(p*scale)-.16-.68*vec2(hash(cell+32.),hash(cell-82.));
 float r=length(offset);
 float pulse=.72+.28*sin(time*(.35+id)+id*314.);
 float b=exp(-r*r*210.)+.08*exp(-r*9.);
 return mix(vec3(.49,.73,1),vec3(1,.81,.56),hash(cell-52.))*b*pulse*pow(id,5.)*1.8;
}
vec3 quasar(vec2 v){
 vec2 p=rot(.46)*v;
 float d=length(p);
 float jet=abs(p.y);
 float width=.006+.058*jet;
 float beam=exp(-abs(p.x)/width-jet*3.3)*(.75+.25*sin(34.*jet-3.*time));
 return vec3(.45,.72,1.)*(beam+exp(-d*16.)+.022/(d+.021)*exp(-d*2.))+vec3(1.)*exp(-d*47.);
}
vec3 body(vec3 scene,vec2 p,vec2 center,float radius,vec3 tint,float rate){
 vec2 q=rot(.38)*(p-center)/radius;
 float r=length(q);
 if(r>1.38)return scene;
 vec3 light=normalize(vec3(rot(.38)*(-center),-.98));
 vec3 n=vec3(q,sqrt(max(0.,1.-r*r)));
 float sun=max(0.,dot(n,light));
 float rim=pow(1.-n.z,3.)*sun;
 if(r>1.)return scene+tint*rim*.48*exp((1.-r)*20.);
 vec2 uv=vec2(atan(n.x,n.z)+rate*time,asin(n.y));
 float haze=clouds(uv*vec2(3.,9.));
 float layer=.45+.24*sin(uv.y*30.+haze*5.)+.4*haze;
 vec3 color=vec3(.007,.009,.018)+tint*layer*sun+vec3(1.,.84,.63)*rim*.9;
 return mix(color,scene,smoothstep(.98,1.,r));
}
vec4 crossing(vec2 q,float angle){
 float b=length(q);
 vec4 e=texture2D(orbits,vec2(b*.2,(.5+511.*angle/(2.*PI))/512.));
 float inverse=dot(e.ra,vec2(256.,1.))/257.;
 float radius=1./max(inverse,.001);
 if(radius<2.9||radius>13.5||b>=4.99)return vec4(0.);
 float azimuth=atan(q.x*sin(angle)/b,cos(angle));
 float orbital=pow(3./radius,1.5);
 // Cross-fade between short-lived turbulent flows so orbital shear never
 // stretches a feature indefinitely over a long session.
 float age=mod(time,8.);
 float phase=azimuth-1.12*(age-4.)*orbital;
 float phase2=azimuth-1.12*(mod(age+4.,8.)-4.)*orbital;
 // Sheared, elongated filaments. Nearby bands have different angular speeds.
 float lane=log(radius)*16.;
 float a=clouds(vec2(lane+.65*sin(phase*3.),2.4*cos(phase)+sin(4.*phase)));
 float c=clouds(vec2(lane+.46*sin(phase2*4.),2.*sin(phase2)-cos(phase2*3.)));
 float eddy=mix(c,a,.5-.5*cos(age*PI*.25));
 float bright=.29+1.68*eddy*eddy+.47*noise(vec2(lane*2.65,eddy+.18*sin(time)));
 bright=mix(bright,1.,.52*exp(-abs(q.y)*7.));
 float alpha=smoothstep(2.93,3.24,radius)*(1.-smoothstep(6.,13.25,radius));
 float doppler=sqrt(max(.01,1.-1.5/radius))/(1.+q.x*2.598*sqrt(.5)*pow(radius,-1.5));
 float flux=bright*pow(3.36/radius,1.48)*pow(doppler,2.1);
 vec3 spectrum=vec3(1.-exp(-flux*3.8),1.-exp(-flux*1.43),1.-exp(-flux*.48));
 return vec4(spectrum*(.68+.53*flux),alpha);
}
void main(){
 vec2 uv=gl_FragCoord.xy/size;
 vec2 camera=vec2(.094*sin(time*.15),.068*cos(time*.21));
 vec2 p=(uv-vec2(center,.5))*vec2(15.3,10.2)+gaze*.095+camera;
 p*=1.+.038*sin(.24*time);
 float d=max(.001,length(p));
 vec2 space=p*(1.-.78/(d*d+.45));
 vec2 drift=space+gaze*.05+vec2(time*.009,0.);
 // Project an inclined stellar disk, shearing the dust by orbital radius.
 vec2 disk=rot(-.29)*space;
 disk.y*=1.94;
 float radius=length(disk);
 float turn=.062*time+.72/(.36+radius)+.04*sin(.47*time-radius*2.);
 vec2 dustUV=rot(turn)*disk/vec2(8.85,-5.90)+.5;
 vec3 gas=texture2D(dust,dustUV).rgb;
 float fade=1.-smoothstep(2.48,2.95,radius);
 vec2 wide=rot(-.26+time*.012)*disk/vec2(15.,-10.);
 vec3 outer=texture2D(dust,wide+.5).rgb*(1.-smoothstep(3.8,4.99,radius));
 float mist=clouds(drift*.83+vec2(.025*time,0.));
 float wisps=clouds(drift*2.2+3.*mist-time*.012);
 float band=exp(-abs(space.y-.55*space.x-1.55+mist*2.)*.85);
 vec3 color=vec3(.004,.006,.013);
 color+=mix(vec3(.13,.32,.69),vec3(.78,.21,.088),mist)
   *pow(max(0.,mist+wisps*.63-.51),2.)*(.13+band*1.5);
 color+=pow(gas,vec3(1.28))*vec3(.4,.51,.69)*fade;
 color+=pow(outer,vec3(1.55))*vec3(.34,.48,.81)*(.52+.48*wisps);
 color+=stars(drift,7.)+stars(drift+2.14,16.)*.59+stars(drift,31.)*.4;
 vec2 g=space-vec2(3.68,1.85);
 color+=quasar(g);
 vec2 spiral=rot(-.42)*(space-vec2(-3.24,1.98));
 spiral.y*=2.55;
 color+=texture2D(dust,.5+rot(-time*.08)*spiral*vec2(.62,-.93)).rgb*(1.-smoothstep(.33,.52,length(spiral)))*.73;
 float arm=sin(atan(spiral.y,spiral.x)*2.-9.*sqrt(length(spiral))+.12*time);
 color+=vec3(.72,.78,1.)*(.38+.27*arm)*exp(-length(spiral)*4.3)*(.3+noise(spiral*39.));
 color+=vec3(1.,.75,.46)*exp(-length(spiral)*17.);
 // Foreshortened orbit, with a warm scattering rim facing the disk.
 float phase=.053*time+.54;
 vec2 orbit=rot(-.14)*vec2(4.45*cos(phase),-2.08*sin(phase));
 color=body(color,p+gaze*.085,orbit,.415,vec3(.57,.83,1.2),.11);
 color=body(color,p+gaze*.065,orbit+vec2(.52*cos(time*.15),.34*sin(time*.15)),.054,vec3(.79,.67,.55),.14);
 color=body(color,p,vec2(-3.08*cos(.042*time),-1.89+.21*sin(.042*time)),.155,vec3(.98,.52,.29),-.17);
 // Bent far side of the disk and narrow photon ring.
 vec2 q=rot(-.326)*p;
 float inclination=.093+.029*sin(time*.16)+gaze.y*.044;
 float alpha=atan(inclination*d,-q.y);
 color*=smoothstep(1.01,1.67,d);
 vec4 back=crossing(q,alpha+PI);
 vec4 nearDisk=crossing(q,alpha);
 color=mix(color,back.rgb,back.a);
 color=mix(color,nearDisk.rgb,nearDisk.a);
 // Scattered light around the disk and the critical impact parameter.
 float glow=exp(-abs(d-1.22)*3.85)+.73*exp(-abs(q.y+.12)*4.5-abs(q.x)*.37);
 color+=vec3(.38,.115,.021)*glow*clamp(1.-q.x*.17,.35,1.55);
 color+=vec3(1.,.65,.32)*exp(-abs(d-1.)*135.)*.93;
 color+=vec3(1.,.42,.075)*.51*exp(-abs(q.y+.115)*18.-abs(q.x)*.65);
 gl_FragColor=vec4(color,1.);
}`;

export default function Cosmos() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [paused, pause] = useState(() => {
    try {
      const s = localStorage.getItem("sky-paused");
      if (s !== null) return s === "true";
    } catch {}
    return matchMedia("(prefers-reduced-motion: reduce)").matches;
  });
  const [fallback, failed] = useState(false);
  const frozen = useRef(paused);
  const paint = useRef(() => {});
  useEffect(() => {
    frozen.current = paused;
    paint.current();
  }, [paused]);
  useEffect(() => {
    const el = canvas.current!;
    const gl = el.getContext("webgl", {
      alpha: false,
      antialias: false,
      powerPreference: "low-power",
    });
    if (!gl) {
      failed(true);
      return;
    }
    const prog = gl.createProgram()!;
    function shader(kind: number, src: string) {
      const s = gl!.createShader(kind)!;
      gl!.shaderSource(s, src);
      gl!.compileShader(s);
      gl!.attachShader(prog, s);
      gl!.deleteShader(s);
    }
    shader(
      gl.VERTEX_SHADER,
      "attribute vec2 pt; void main(){gl_Position=vec4(pt,0.,1.);}",
    );
    shader(gl.FRAGMENT_SHADER, sky);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      console.error(gl.getProgramInfoLog(prog));
      gl.deleteProgram(prog);
      failed(true);
      return;
    }
    gl.useProgram(prog);
    const lens = gl.createTexture();
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, lens);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,
      gl.LUMINANCE_ALPHA,
      1024,
      512,
      0,
      gl.LUMINANCE_ALPHA,
      gl.UNSIGNED_BYTE,
      orbitTable(),
    );
    gl.uniform1i(gl.getUniformLocation(prog, "orbits"), 1);
    gl.activeTexture(gl.TEXTURE0);
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,
      gl.RGBA,
      1,
      1,
      0,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      new Uint8Array([0, 0, 0, 255]),
    );
    const atlas = new Image();
    atlas.onload = () => {
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texImage2D(
        gl.TEXTURE_2D,
        0,
        gl.RGBA,
        gl.RGBA,
        gl.UNSIGNED_BYTE,
        atlas,
      );
      restart();
    };
    atlas.src = new URL("./spiral.png", import.meta.url).href;
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 3, -1, -1, 3]),
      gl.STATIC_DRAW,
    );
    const pos = gl.getAttribLocation(prog, "pt");
    gl.enableVertexAttribArray(pos);
    gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);
    gl.uniform1f(
      gl.getUniformLocation(prog, "center"),
      el.closest(".sky-window") ? 0.5 : 0.635,
    );
    const size = gl.getUniformLocation(prog, "size"),
      time = gl.getUniformLocation(prog, "time"),
      gaze = gl.getUniformLocation(prog, "gaze");
    let frame = 0,
      seconds = 0,
      last = 0,
      x = 0,
      y = 0,
      tx = 0,
      ty = 0,
      visible = true;
    function render(now: number) {
      if (document.hidden || !visible || gl!.isContextLost()) return;
      if (
        !last ||
        now - last >= 1000 / (document.body.dataset.routing ? 10 : 24)
      ) {
        if (last && !frozen.current)
          seconds += Math.min(0.1, (now - last) / 1000);
        last = now;
        x += (tx - x) * 0.09;
        y += (ty - y) * 0.09;
        gl!.uniform1f(time, seconds);
        gl!.uniform2f(gaze, x, y);
        gl!.drawArrays(gl!.TRIANGLES, 0, 3);
      }
      if (!frozen.current) frame = requestAnimationFrame(render);
    }
    function restart() {
      cancelAnimationFrame(frame);
      last = 0;
      render(performance.now());
    }
    function resize() {
      el.width = Math.min(1440, Math.round(el.clientWidth * devicePixelRatio));
      el.height = Math.round((el.width * 2) / 3);
      gl!.viewport(0, 0, el.width, el.height);
      gl!.uniform2f(size, el.width, el.height);
      restart();
    }
    function move(e: PointerEvent) {
      tx = e.clientX / innerWidth - 0.5;
      ty = 0.5 - e.clientY / innerHeight;
    }
    function lost() {
      visible = false;
      failed(true);
      cancelAnimationFrame(frame);
    }
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      restart();
    });
    io.observe(el);
    paint.current = restart;
    const dimensions = new ResizeObserver(resize);
    dimensions.observe(el);
    resize();
    el.addEventListener("webglcontextlost", lost);
    window.addEventListener("pointermove", move);
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", restart);
    return () => {
      dimensions.disconnect();
      io.disconnect();
      cancelAnimationFrame(frame);
      atlas.onload = null;
      gl.deleteTexture(texture);
      gl.deleteTexture(lens);
      gl.deleteBuffer(buffer);
      gl.deleteProgram(prog);
      el.removeEventListener("webglcontextlost", lost);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", restart);
    };
  }, []);
  return (
    <>
      <div
        className={fallback ? "universe fallback" : "universe"}
        aria-hidden="true"
        data-paused={paused}
      >
        {!fallback && <canvas ref={canvas} />}
      </div>
      <button
        className="motion"
        title={paused ? "Resume galaxy motion" : "Pause galaxy motion"}
        aria-label={paused ? "Resume galaxy motion" : "Pause galaxy motion"}
        onClick={() => {
          pause(!paused);
          try {
            localStorage.setItem("sky-paused", String(!paused));
          } catch {}
        }}
      >
        <i className={paused ? "play" : "pause"} />
      </button>
    </>
  );
}
