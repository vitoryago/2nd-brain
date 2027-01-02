import io
import pytest
from PIL import Image, ImageDraw
from bro.visual import locate
from bro.fastpath import is_explicit_repeat

@pytest.mark.parametrize("w,h,r,fg,bg,quality", [
    (960,540,19,"black","white",60),
    (1280,720,42,"#fbdf44","#2758aa",75),
    (720,480,31,"#4080d0","#222222",87),
    (1024,610,24,"white","#2379bd",55),
])
def test_variations(w,h,r,fg,bg,quality):
    im=Image.new("RGB",(w,h),bg)
    draw=ImageDraw.Draw(im)
    draw.rectangle((0,h-80,w,h),"white")
    draw.rectangle((20,20,90,54),fg)
    draw.text((120,32),"Status 19 / 22",fill=fg)
    x,y=w*7//10,h*3//7
    for i in range(5):
        a=round(r*(5-i)/5)
        draw.ellipse((x-a,y-a,x+a,y+a),fill=fg if i%2==0 else bg)
    out=io.BytesIO()
    im.save(out,format="JPEG",quality=quality)
    pos=locate(out.getvalue())
    assert pos and abs(pos[0]*w/1000-x)<r/3 and abs(pos[1]*h/1000-y)<r/3

def test_unrelated_controls():
    im=Image.new("RGB",(768,512),"gray")
    draw=ImageDraw.Draw(im)
    draw.ellipse((100,120,180,200),fill="white")
    draw.rectangle((300,100,500,200),fill="black")
    out=io.BytesIO()
    im.save(out,format="JPEG")
    assert locate(out.getvalue()) is None
    assert locate(b'bad') is None

def test_negations():
    for t in ("Não clique repetidamente nos alvos", "Clique repetidamente nos alvos e confirme a compra", "Se puder clique continuamente nos alvos"):
        assert not is_explicit_repeat(t)
