import moderngl as gl, numpy as np
from PIL import Image

def stream(path,W,H,frames,fps):
    data=np.load(path,allow_pickle=False)
    if len(data['vp'])!=frames or abs(float(data['fps'])-fps)>.001:raise ValueError('cache timing mismatch')
    g=gl.create_standalone_context()
    p=g.program(vertex_shader="""#version 330
    in vec3 v,n;uniform mat4 M,P;out vec3 pos,N;
    void main(){vec4 w=M*vec4(v,1);pos=w.xyz;N=mat3(M)*n;gl_Position=P*w;}""",fragment_shader="""#version 330
    in vec3 pos,N;out vec4 frag;
    uniform vec3 eye,C;uniform float metal;uniform vec4 L[5];uniform vec3 tint[5];
    void main(){vec3 n=normalize(N),e=normalize(eye-pos);if(dot(n,e)<0)n=-n;
    vec3 col=C*0.046;
    for(int i=0;i<5;i++){
    vec3 d=L[i].xyz-pos;vec3 l=normalize(d);float v=max(0.,dot(l,n));
    float h=max(0.,dot(normalize(l+e),n));
    vec3 spec=mix(vec3(.035),C,metal);
    col+=tint[i]*L[i].w/(dot(d,d)+180.)*(v*C*(1.-.68*metal)*.047+spec*(pow(h,26.)*.28+pow(h,115.)*.52));}
    col+=mix(vec3(.07),C,metal)*pow(1.-max(dot(n,e),0.),3.)*.6;
    vec3 mapped=pow(col/(1.+.65*col),vec3(.465));
    if(C.b>.995 && C.r>.97 && C.g>.98) {
     float top=smoothstep(.65,.99,n.z);
     mapped=mix(mapped,vec3(.921,.933,.943)+.058*clamp(mapped,0.,1.),.72*top+.18);
    }
    frag=vec4(mapped,1.);}""")

    colors=data['colors']
    vao=[g.vertex_array(p,[(g.buffer(data[str(i)].tobytes()),'3f 3f','v','n')]) for i in range(len(colors))]
    fb=g.simple_framebuffer((W,H),components=4,samples=4);res=g.simple_framebuffer((W,H),components=4)
    g.enable(gl.DEPTH_TEST)
    for vp,eye,ms,lights in zip(data['vp'],data['eyes'],data['mats'],data['lights']):
        fb.use();fb.clear(0,0,0,0);p['P'].write(vp.T.tobytes());p['eye'].value=tuple(eye)
        p['L'].write(lights[:,:4].tobytes());p['tint'].write(lights[:,4:].tobytes())
        for color,va,M in zip(colors,vao,ms):
            if np.abs(M[0,:3]).sum()<.0001:continue
            p['C'].value=tuple(color[:3]);p['metal'].value=float(color[3]);p['M'].write(M.T.tobytes());va.render()
        g.copy_framebuffer(res,fb)
        yield Image.frombytes('RGBA',(W,H),res.read(components=4)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
