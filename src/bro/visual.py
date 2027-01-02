"""Find a single concentric mark against a dominant surface, or abstain."""
import io
import math
import re

from PIL import Image, ImageChops


def locate(jpeg: bytes) -> tuple[int,int] | None:
    try:
        with Image.open(io.BytesIO(jpeg)) as src:
            if src.width*src.height > 16000000:
                return None
            src.thumbnail((1440,960))
            image = src.convert("RGB")
    except (ValueError,OSError,Image.DecompressionBombError):
        return None
    w,h=image.size
    # Estimate the background without assuming a specific color or polarity.
    palette=image.resize((60,40),Image.Resampling.NEAREST).getcolors(2400)
    count,bg=max(palette)
    if count < 240:
        return None
    delta=ImageChops.difference(image,Image.new("RGB",(w,h),bg))
    a,b,c=delta.split()
    contrast=ImageChops.lighter(ImageChops.lighter(a,b),c)
    strength=contrast.load()
    mask=contrast.point(lambda i: 255 if i>55 else 0)
    pixels=mask.load()
    data=mask.tobytes()
    rays=[(math.cos(i*math.pi/8),math.sin(i*math.pi/8)) for i in range(16)]
    found=[]
    # Search rows for alternating arcs, then check radial agreement.
    probes=0
    for y in range(2,h-2,2):
        row=data[y*w:(y+1)*w]
        runs=[m.span() for m in re.finditer(b'\xff+',row)]
        for i in range(len(runs)):
            # For translucent rings the outer disc is continuous. Estimate its
            # vertical center, then check circularity and radial intensity peaks.
            left,end=runs[i]
            r=(end-left)//2
            x=(left+end-1)//2
            if 13<=r<min(w,h)//4 and min(x,w-1-x)>r+2 and not (found and math.dist(found[0],(x,y))<r):
                top=bottom=y
                while top>0 and pixels[x,top-1] and y-top<2*r+1:
                    top-=1
                while bottom<h-1 and pixels[x,bottom+1] and bottom-y<2*r+1:
                    bottom+=1
                cy=(top+bottom)//2
                if abs(cy-y)<=1 and abs(bottom-top-2*r)<=3 and min(cy,h-1-cy)>r+2:
                    def value(dx,dy,t):
                        return strength[round(x+t*dx),round(cy+t*dy)]
                    if sum(value(dx,dy,r-2)>55 and value(dx,dy,r+2)<55 for dx,dy in rays)>=15:
                        profile=[sum(value(dx,dy,k) for dx,dy in rays)/len(rays) for k in range(1,r-1)]
                        peaks=[k for k in range(2,len(profile)-2) if profile[k]>max(profile[k-2],profile[k+2])+7]
                        if peaks and peaks[-1]-peaks[0]>r*.2:
                            found.append((x,cy))
                            if len(found)>1:
                                return None
            for size in (5,4,3):
                if i+size>len(runs):
                    continue
                left,right=runs[i][0],runs[i+size-1][1]-1
                r=(right-left)//2
                x=(left+right)//2
                if r<10 or r>min(w,h)//3 or min(x,y,w-1-x,h-1-y)<r+2:
                    continue
                if abs((runs[i][1]-left)-(right+1-runs[i+size-1][0]))>max(2,r*.15):
                    continue
                if found and math.dist(found[0],(x,y))<r*.6:
                    continue
                probes+=1
                if probes>1200:
                    return None
                good=0
                for j,(dx,dy) in enumerate(rays):
                    if j-good>2:
                        break
                    def sample(t):
                        return pixels[round(x+t*dx),round(y+t*dy)]
                    margin=max(2,round(r*.12))
                    if r+margin>=min(x,y,w-1-x,h-1-y) or sample(r+margin):
                        continue
                    seq=[sample(k) for k in range(0,r+margin+1,max(1,r//32))]
                    if sum(a!=b for a,b in zip(seq,seq[1:]))<3:
                        continue
                    if any(sample(k) for k in range(r-margin,r+margin)):
                        good+=1
                if good>=14:
                    found.append((x,y))
                    if len(found)>1:
                        return None
    if found:
        x,y=found[0]
        return round(x*1000/w),round(y*1000/h)
    return None
