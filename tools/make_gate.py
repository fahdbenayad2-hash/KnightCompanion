"""Render the Night Watch gate atlas. Build-time only, no desktop dependencies."""
from pathlib import Path
import math
import numpy as np
from PIL import Image,ImageDraw
from math import pi,cos,sin
BASE=Path(__file__).resolve().parents[1]
N=320
COUNT=56
def smooth(v):
    v=max(0,min(v,1))
    return v*v*(3-2*v)
def frame(i):
    t=i/32
    start=smooth(t/.47)
    end=smooth((t-1.06)/.61)
    strength=smooth(t/.15)*(1-smooth((t-1.3)/.4))
    rx=94*(.025+.975*start)*(1-.995*end)
    ry=114*(.08+.92*smooth(t/.28))*(1-.96*smooth((t-1.29)/.41))
    cx,cy=129,169
    y,x=np.mgrid[:N,:N].astype('f')+.5
    x-=cx
    y-=cy
    u,v=x/max(2,rx),y/max(4,ry)
    a=np.arctan2(v,u)
    r=np.hypot(u,v)
    # Unequal velocities create moving filaments along a single aperture.
    k=a+3.8*t
    folds=np.sin(8*k+2*np.sin(3*a-6*t))+np.cos(13*a-12*t)+.55*np.cos(23*k+4*np.sin(7*k))
    d=(r-1)*min(rx,ry)
    inside=np.clip(.5-d,0,1)
    swirl=np.sin(4*a-7*t+9*r+1.4*np.sin(3*a+4*r+t))**2
    mist=np.exp(-np.abs(r-.76)*4)*(.28+.72*swirl)
    rgb=np.zeros((N,N,3),dtype='f')
    rgb[:]=[15,5,19]
    rgb+=mist[:,:,None]*[113,9,19]
    rgb+=np.clip(r,0,1)[:,:,None]**6*[124,17,9]
    alpha=inside*.98
    def light(m,color):
        nonlocal rgb,alpha
        m=np.clip(m,0,1)
        rgb=rgb*(1-m[:,:,None])+m[:,:,None]*color
        alpha+=m*(1-alpha)
    light(np.exp(-np.abs(d)/11)*.79,[248,37,7])
    light(np.exp(-np.abs(d)/3.4),[255,119,15])
    for ang in (0,2.1,4.2):
        q=d+folds*1.45+3.4*np.sin(6*k+ang+1.3*np.cos(5*a-t*7))
        light(np.clip(1.55-np.abs(q),0,1)*(.64+.36*np.sin(ang+4*a+t*11)),[255,174,52])
    light(np.exp(-np.abs(d+folds*.68)/2.3),[255,207,98])
    light(np.clip(1.65-np.abs(d+folds*.68),0,1),[255,252,205])
    # Engraved orbital rings with four larger lozenges.
    if rx>25:
        for rad in (9,18):
            light(np.clip(1.05-np.abs((np.hypot(x/(rx+rad),y/(ry+rad))-1)*(rx+rad)),0,1)*.77,[255,158,72])
    alpha*=strength
    alpha*=np.clip((N/2-np.maximum(np.abs(x-31),np.abs(y+9)))/12,0,1)
    img=Image.fromarray(np.dstack((rgb,alpha*255)).clip(0,255).astype('uint8'))
    detail=Image.new('RGBA',(N*2,N*2))
    brush=ImageDraw.Draw(detail)
    def point(angle,offset):
        return (2*(cx+cos(angle)*(rx+offset)),2*(cy+sin(angle)*(ry+offset)))
    if rx>25:
        for j in range(48):
            angle=j*pi/24+t*.53
            c=(255,211,132,int(240*strength))
            if j%3:
                brush.line([point(angle,11),point(angle,15)],c,2)
            else:
                w=.036 if j%12 else .049
                z=4 if j%12 else 8
                pts=[point(angle,13-z),point(angle+w,13),point(angle,13+z),point(angle-w,13)]
                brush.polygon(pts,(104,15,13,int(strength*245)),c,width=2)
    rng=np.random.default_rng(402)
    for j in range(138):
        angle=rng.uniform(0,2*pi)
        life=rng.uniform(.22,.6)
        age=(t-rng.uniform(0,life))%life/life
        if t<life*age:continue
        r1=rng.uniform(-18,35)*age
        px,py=point(angle,r1)
        py-=age*age*74
        dx,dy=sin(angle)*6,-cos(angle)*6-9*age
        f=sin(age*pi)*strength*min(1,px/24,py/24,(640-px)/24,(640-py)/24)
        if f<=0:continue
        brush.line([(px,py),(px+dx,py+dy)],(255,int(rng.uniform(65,230)),69,int(f*245)),rng.integers(2,5).item())
    img.alpha_composite(detail.resize(img.size,Image.Resampling.LANCZOS))
    return img
if __name__=='__main__':
    atlas=Image.new("RGBA",(8*N,7*N))
    for i in range(COUNT):
        atlas.paste(frame(i),(i%8*N,i//8*N))
    atlas.save(BASE/"knight/assets/gate.png")
