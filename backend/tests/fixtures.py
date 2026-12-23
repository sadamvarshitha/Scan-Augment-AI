import cv2, numpy as np, random
from PIL import Image, ImageDraw, ImageFont
TEXT = """IN THE COURT OF THE DISTRICT JUDGE
PROPERTY AGREEMENT
This agreement is made between the first party and the
second party on the fifteenth day of March. The seller
agrees to transfer the property described below free of
all encumbrances. The buyer shall pay the full amount
within thirty days of signing this document."""
def _font(size):
    import os
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "C:/Windows/Fonts/times.ttf", "C:/Windows/Fonts/georgia.ttf",
              "/Library/Fonts/Times New Roman.ttf", "/System/Library/Fonts/Supplemental/Times New Roman.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def render(w=1240, size=30, bg=255, fg=20):
    f = _font(size)
    h = int(size*1.5*(TEXT.count("\n")+1)+size*3)
    im = Image.new("L",(w,h),bg); d=ImageDraw.Draw(im); y=size
    for ln in TEXT.split("\n"):
        d.text((size*1.5,y),ln,font=f,fill=fg); y+=int(size*1.5)
    return cv2.cvtColor(np.array(im),cv2.COLOR_GRAY2BGR)
def jpeg(img,q):
    ok,b=cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,q]); return cv2.imdecode(b,1)
def photo(img):
    h,w=img.shape[:2]; canvas=np.full((h+300,w+300,3),(60,70,80),np.uint8)
    canvas[150:150+h,150:150+w]=img
    src=np.float32([[0,0],[w+300,0],[w+300,h+300],[0,h+300]])
    dst=np.float32([[40,20],[w+240,70],[w+300,h+260],[10,h+300]])
    M=cv2.getPerspectiveTransform(src,dst); o=cv2.warpPerspective(canvas,M,(w+300,h+300),borderValue=(40,40,40))
    g=np.tile(np.linspace(0.65,1.05,o.shape[1])[None,:,None],(o.shape[0],1,3)); o=np.clip(o*g,0,255).astype(np.uint8)
    return jpeg(cv2.GaussianBlur(o,(3,3),0),60)
def make():
    clean=render()
    return {
     "clean_large": clean,
     "small_screenshot": cv2.resize(render(w=620,size=15),None,fx=1,fy=1),
     "tiny_lowres": render(w=420,size=10),
     "jpeg_q30": jpeg(clean,30),
     "phone_photo": photo(clean),
     "dark_bg_light_text": render(bg=25,fg=235),
     "rot90": cv2.rotate(clean,cv2.ROTATE_90_CLOCKWISE),
     "rot180": cv2.rotate(clean,cv2.ROTATE_180),
     "slight_skew": cv2.warpAffine(clean,cv2.getRotationMatrix2D((620,150),4,1),(1240,clean.shape[0]),borderValue=(255,255,255)),
    }
