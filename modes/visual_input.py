# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Acquire a single consented visual input and return PNG data."""
import base64
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def file_image(path):
    path=Path(path).expanduser().resolve()
    if path.suffix.lower() not in {".png",".jpg",".jpeg",".pdf",".heic"} or not path.is_file():
        raise ValueError("Choose a PNG, JPEG, HEIC or PDF file.")
    if path.stat().st_size>32*1024*1024:
        raise ValueError("Choose a file under 32 MB.")
    with TemporaryDirectory() as temp:
        out=Path(temp)/"frame.png"
        subprocess.run(["/usr/bin/sips","-s","format","png","-Z","1800",str(path),"--out",str(out)],
                       capture_output=True,check=True,timeout=30)
        data=out.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("No readable image was rendered.")
        return base64.b64encode(data).decode()


def camera_image():
    from playwright.sync_api import sync_playwright, Error
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=False)
            page=browser.new_page()
            page.route("http://localhost/",lambda route: route.fulfill(content_type="text/html",body=
                       "<title>Jarvis camera</title><p>Allow the camera to capture one frame for your request.</p><video autoplay muted></video>"))
            page.goto("http://localhost/")
            return page.evaluate("""async () => {
              const frame = async () => {
                const stream=await navigator.mediaDevices.getUserMedia({video:true,audio:false});
                try {
                  const video=document.querySelector('video');video.srcObject=stream;await video.play();
                  await new Promise(r=>video.requestVideoFrameCallback(r));
                  const c=document.createElement('canvas');c.width=video.videoWidth;c.height=video.videoHeight;
                  c.getContext('2d').drawImage(video,0,0);return c.toDataURL('image/png').split(',')[1];
                } finally {stream.getTracks().forEach(t=>t.stop());}
              };
              return Promise.race([frame(),new Promise((_,reject)=>setTimeout(()=>reject(Error('Camera prompt timed out')),45000))]);
            }""")
    except Error as exc:
        raise RuntimeError("Camera capture unavailable. Check browser camera permission.") from exc
