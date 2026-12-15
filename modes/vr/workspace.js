// Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import * as T from 'three';
import {GLTFLoader} from './vendor/GLTFLoader.js';
const status = document.querySelector('#status');
async function start() {
  const renderer = new T.WebGLRenderer({antialias:true});
  document.body.appendChild(renderer.domElement);
  renderer.xr.enabled = true;
  const scene = new T.Scene();
  scene.background = new T.Color(0x101923);
  const camera = new T.PerspectiveCamera(55,1,.01,50);
  camera.position.set(0,1.5,1.8);
  const root = new T.Group();
  scene.add(root, new T.HemisphereLight(0xffffff,0x808d9a,2.4));
  const sun = new T.DirectionalLight(0xffffff,2);
  sun.position.set(2,4,3);
  scene.add(sun,new T.GridHelper(12,24,0x63959a,0x263643));
  const cube = new T.Mesh(new T.BoxGeometry(.45,.45,.45),new T.MeshStandardMaterial({color:0x48c7a6}));
  root.add(cube);
  const reset=()=>{scene.attach(root);root.position.set(0,1.45,-.8);root.rotation.set(0,0,0);root.scale.setScalar(1);};
  reset();
  document.querySelector('#reset').onclick=reset;
  const size=()=>{renderer.setSize(innerWidth,innerHeight);camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();};
  size();window.addEventListener('resize',size);
  const canvas=renderer.domElement;
  canvas.onpointerdown=e=>canvas.setPointerCapture(e.pointerId);
  canvas.onpointermove=e=>{if(canvas.hasPointerCapture(e.pointerId)){root.rotation.y+=e.movementX*.012;root.rotation.x+=e.movementY*.012;}};
  canvas.onwheel=e=>{e.preventDefault();root.scale.setScalar(T.MathUtils.clamp(root.scale.x*Math.exp(-e.deltaY*.001),.15,4));};
  for(let i=0;i<2;i++){
    const control=renderer.xr.getController(i);
    const ray=new T.Raycaster();
    const direction=new T.Vector3();
    control.add(new T.Line(new T.BufferGeometry().setFromPoints([new T.Vector3(),new T.Vector3(0,0,-2)]),new T.LineBasicMaterial({color:0x75d3c1})));
    scene.add(control);
    control.addEventListener('selectstart',()=>{
      control.getWorldPosition(ray.ray.origin);
      control.getWorldDirection(direction);ray.ray.direction.copy(direction).negate();
      if(root.parent===scene && ray.intersectObject(root,true).length)control.attach(root);
    });
    control.addEventListener('selectend',()=>{if(root.parent===control)scene.attach(root);});
  }
  renderer.xr.addEventListener('sessionend',()=>scene.attach(root));
  const picker=document.querySelector('#file');
  picker.onchange=async()=>{
    const f=picker.files[0];if(!f)return;
    picker.disabled=true;
    try{
      if(f.size>32*1024*1024)throw Error('Choose a file under 32 MB.');
      let object;
      if(/\.glb$/i.test(f.name)){
        const manager=new T.LoadingManager();
        manager.setURLModifier(url=>{if(/^(blob:|data:)/.test(url))return url;throw Error('Embed textures inside the GLB.');});
        object=(await new GLTFLoader(manager).parseAsync(await f.arrayBuffer(),'')).scene;
        const bounds=new T.Box3().setFromObject(object);
        const extent=bounds.getSize(new T.Vector3());
        const scale=.8/Math.max(extent.x,extent.y,extent.z,.001);
        const centered=new T.Group();centered.add(object);
        object.position.sub(bounds.getCenter(new T.Vector3()));centered.scale.setScalar(scale);object=centered;
      }else if(/\.json$/i.test(f.name)){
        if(f.size>1024*1024)throw Error('Project JSON must be under 1 MB.');
        const project=JSON.parse(await f.text());
        if(typeof project.project!=='string'||!Array.isArray(project.records))throw Error('Choose a Jarvis /export project JSON.');
        const sheet=document.createElement('canvas');sheet.width=1024;sheet.height=720;
        const ctx=sheet.getContext('2d');ctx.fillStyle='#152632';ctx.fillRect(0,0,1024,720);
        ctx.fillStyle='#86e3ca';ctx.font='bold 42px system-ui';ctx.fillText(project.project,40,72,940);
        ctx.fillStyle='white';ctx.font='30px system-ui';
        const tasks=project.records.filter(x=>x.category==='task'&&typeof x.text==='string');
        tasks.slice(0,9).forEach((task,i)=>ctx.fillText((task.done?'✓ ':'○ ')+task.text,40,150+i*58,940));
        const map=new T.CanvasTexture(sheet);map.colorSpace=T.SRGBColorSpace;
        object=new T.Mesh(new T.PlaneGeometry(1,.7),new T.MeshBasicMaterial({map,side:T.DoubleSide}));
      }else if(['image/png','image/jpeg'].includes(f.type)){
        const bitmap=await createImageBitmap(f);
        const texture=new T.CanvasTexture(bitmap);texture.colorSpace=T.SRGBColorSpace;
        object=new T.Mesh(new T.PlaneGeometry(.8,.8*bitmap.height/bitmap.width),new T.MeshBasicMaterial({map:texture,side:T.DoubleSide}));
      }else throw Error('Choose a GLB, project JSON, PNG or JPEG.');
      root.traverse(node=>{node.geometry?.dispose();for(const mat of [].concat(node.material||[])){mat.map?.image?.close?.();mat.map?.dispose();mat.dispose();}});
      root.clear();root.add(object);reset();status.textContent='Loaded '+f.name;
    }catch(err){status.textContent=err.message;}finally{picker.disabled=false;picker.value='';}
  };
  const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(Recognition){
    const voice=document.querySelector('#voice');voice.hidden=false;
    voice.onclick=()=>{
      if(!confirm('Send one microphone command through your browser speech service? Say reset view, rotate left or rotate right.'))return;
      const recognizer=new Recognition();recognizer.lang='en-US';recognizer.continuous=false;
      voice.disabled=true;
      recognizer.onresult=e=>{
        const cmd=e.results[0][0].transcript.toLowerCase().trim().replace(/[.!?]$/,'');
        if(cmd==='reset view')reset();
        else if(cmd==='rotate left')root.rotation.y-=Math.PI/6;
        else if(cmd==='rotate right')root.rotation.y+=Math.PI/6;
        else {status.textContent='Unrecognized view command.';return;}
        status.textContent='Applied: '+cmd;
      };
      recognizer.onerror=()=>{status.textContent='Voice command unavailable.';voice.disabled=false;};
      recognizer.onend=()=>{voice.disabled=false;};
      try{recognizer.start();}catch(err){voice.disabled=false;status.textContent=err.message;}
    };
  }
  renderer.setAnimationLoop(()=>renderer.render(scene,camera));
  status.textContent='Drag to rotate. Scroll to resize. In VR, point and hold the trigger to move an object.';
  const enter=document.querySelector('#enter');
  if(await navigator.xr?.isSessionSupported('immersive-vr')){
    enter.disabled=false;enter.onclick=async()=>{try{await renderer.xr.setSession(await navigator.xr.requestSession('immersive-vr',{optionalFeatures:['local-floor']}));}catch(err){status.textContent=err.message;}};
  }else status.textContent+=' Desktop preview · no compatible headset detected.';
}
start().catch(err=>status.textContent='Workspace unavailable: '+err.message);
