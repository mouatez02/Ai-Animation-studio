import math
import shutil
import subprocess
import uuid
from PIL import Image, ImageDraw, ImageFont
from app.core.config import get_settings
from app.models.schemas import AnimationSpec

def font(size):
    try: return ImageFont.truetype('DejaVuSans-Bold.ttf', size)
    except OSError: return ImageFont.load_default()

def draw_frame(spec, index, local, count):
    scene=spec.scenes[index]; im=Image.new('RGB',(spec.width,spec.height),scene.background); d=ImageDraw.Draw(im); w,h=im.size; floor=int(h*.79)
    d.rectangle((0,floor,w,h),fill='#CBB69A'); d.line((0,floor,w,floor),fill='#927D65',width=4)
    cx=int(w*scene.character.x); bob=int(9*abs(math.sin(local/max(count,1)*math.tau))); hy=int(h*.42)-bob; radius=int(w*.105); top=hy+radius; bottom=int(h*.68)-bob
    d.ellipse((cx-90,floor-12,cx+90,floor+10),fill='#A9947C')
    d.line((cx-20,bottom-4,cx-48,floor-8),fill='#303B4A',width=13); d.line((cx+20,bottom-4,cx+48,floor-8),fill='#303B4A',width=13)
    d.rounded_rectangle((cx-48,top,cx+48,bottom),radius=24,fill=scene.character.shirt_color)
    d.line((cx-40,top+25,cx-92,top+95),fill='#303B4A',width=10); d.line((cx+40,top+25,cx+92,top+95),fill='#303B4A',width=10)
    d.ellipse((cx-radius,hy-radius,cx+radius,hy+radius),fill='#FFFDF8',outline='#303B4A',width=5)
    d.ellipse((cx-27,hy-5,cx-17,hy+8),fill='#202833'); d.ellipse((cx+17,hy-5,cx+27,hy+8),fill='#202833')
    if scene.character.emotion=='surprised': d.ellipse((cx-9,hy+22,cx+9,hy+44),outline='#202833',width=4)
    else: d.arc((cx-20,hy+12,cx+20,hy+45),5,175,fill='#202833',width=4)
    if scene.caption:
        f=font(max(20,w//26)); box=d.textbbox((0,0),scene.caption,font=f); tw=box[2]-box[0]; x=max(12,(w-tw)//2); y=int(h*.11)
        d.rounded_rectangle((x-15,y-12,min(w-12,x+tw+15),y+55),radius=15,fill='white'); d.text((x,y),scene.caption,font=f,fill='#243447')
    return im

def render_video(spec: AnimationSpec):
    cfg=get_settings(); cfg.media_dir.mkdir(parents=True,exist_ok=True); ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg: raise RuntimeError('FFmpeg is missing. Install it and add it to PATH.')
    job=uuid.uuid4().hex[:10]; folder=cfg.media_dir/f'.frames-{job}'; folder.mkdir(); output=cfg.media_dir/f'{job}.mp4'; total=spec.duration_seconds*spec.fps
    try:
        done=0
        for i in range(len(spec.scenes)):
            n=total//len(spec.scenes) if i<len(spec.scenes)-1 else total-done
            for j in range(n): draw_frame(spec,i,j,n).save(folder/f'frame-{done:06d}.png'); done+=1
        subprocess.run([ffmpeg,'-y','-loglevel','error','-framerate',str(spec.fps),'-i',str(folder/'frame-%06d.png'),'-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(output)],check=True,capture_output=True,text=True,timeout=300)
    except subprocess.CalledProcessError as exc: raise RuntimeError(f'FFmpeg failed: {exc.stderr[-1000:]}') from exc
    finally: shutil.rmtree(folder,ignore_errors=True)
    return output
