"""Orthographic 3D data sculpture, built only from integer audit totals."""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageFilter

INK = "#f3f6ff"
MINT = "#68ffda"
PEACH = "#ff966e"
SUB = "#adbad7"


@lru_cache(maxsize=12)
def font(size, bold=False):
    return ImageFont.truetype("DejaVuSans"+("-Bold" if bold else "")+".ttf", size)


@lru_cache(maxsize=1)
def backdrop():
    image = Image.new("RGB",(720,1280),"#080c19")
    draw = ImageDraw.Draw(image)
    draw.ellipse((45,260,650,800),"#183c68")
    draw.ellipse((295,385,655,740),"#333362")
    image = image.filter(ImageFilter.GaussianBlur(105))
    draw = ImageDraw.Draw(image)
    for x in range(24,720,32):
        for y in range(240,850,32):
            draw.point((x,y),"#58708b")
    return image


def sculpture(draw, t, ratio, color):
    # Each prism has four vertical edges. Sort back to front along the view axis.
    angle = t*.48 + .25*math.sin(1.7*t)
    tilt = .54 + .22*math.sin(t*.8)
    ca, sa = math.cos(angle), math.sin(angle)
    ct, st = math.cos(tilt), math.sin(tilt)
    def project(x,y,z):
        return (360 + x*ca-y*sa, 526+(x*sa+y*ca)*st-z*ct)
    blocks = []
    for i in range(24):
        a = i*math.pi/12
        radius = 207+14*math.cos(3*a-t*1.6)
        height = 60 + 28*math.sin(a*2+t*2) + 32*math.cos(a-t)
        active = i < round(24*ratio)
        if active:
            height += 54
        base = -58 + 22*math.cos(3*a-t*2)
        points = [(r*math.cos(b),r*math.sin(b)) for r,b in
                  [(radius-46,a-.112),(radius+46,a-.112),
                   (radius+46,a+.112),(radius-46,a+.112)]]
        bottom = [project(x,y,base) for x,y in points]
        top = [project(x,y,base+height) for x,y in points]
        blocks.append((math.sin(a+angle),i,top,bottom,active))
    for _,i,top,bottom,active in sorted(blocks):
        sides = ("#157975","#195452") if color==MINT else ("#a64f43","#763b46")
        for j in range(4):
            k = (j+1)%4
            if top[k][0] > top[j][0]:
                continue
            draw.polygon([top[j],top[k],bottom[k],bottom[j]],
                         sides[j%2] if active else "#202e50",outline="#50668d")
        draw.polygon(top, color if active else "#475e89", outline=INK if active else "#7e9bc6")


def frame(counts, scene, i, t, progress, demo):
    total,clean,repeats,email,amount = counts
    image = backdrop().copy()
    draw = ImageDraw.Draw(image)
    value = (total-clean,repeats,email+amount,clean)[i]
    color = MINT if i==3 or not value else PEACH
    draw.text((42,53),"LINEVIA   /   CRM",INK,font=font(26,True))
    draw.text((678,57),"УЧЕБНЫЙ ПРИМЕР" if demo else "АУДИТ",SUB,font=font(20),anchor="ra")
    draw.line((42,115,678,115),"#374364",2)
    draw.text((42,155),f"0{i+1}   /   04",color,font=font(21,True))
    draw.text((678,155),f"ВСЕГО СТРОК   {total}",INK,font=font(21),anchor="ra")
    sculpture(draw,t,value/(total*(2 if i==2 else 1)),color)
    y = 817+round(40*(1-min(1,progress*6))**3)
    draw.text((42,y),str(value),color,font=font(104,True))
    draw.text((44,y+144),("Требуют проверки","Строки с общим адресом",
              "Ошибки в полях","Без замечаний")[i],INK,font=font(42,True))
    caption = (f"Адреса — {email}    /    Суммы — {amount}" if i==2 else scene[1])
    draw.text((45,y+220),caption,SUB,font=font(29))
    for j in range(4):
        x = 44+160*j
        draw.line((x,1193,x+146,1193),"#354361",5)
        if j<=i:
            draw.line((x,1193,x+146*(1 if j<i else progress),1193),color,5)
    return image
