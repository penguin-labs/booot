"""Resolution-independent vector icon set for Pillow social graphics.

No external icon fonts, Discord embeds, or remote assets required.
All geometry is normalized to a 100x100 coordinate box.
"""
import math

def draw_icon(draw,name,x,y,size=48,color="#233047",fill=False):
    k=float(size)/100
    lw=max(2,round(size*0.075))
    def p(u,v):return (round(x+u*k),round(y+v*k))
    def b(a,c,d,e):return (*p(a,c),*p(d,e))
    def stroke(points,thickness=lw):
        draw.line([p(*q) for q in points],fill=color,width=thickness,joint="curve")
    if name=="heart":
        draw.ellipse(b(10,12,60,61),fill=color if fill else None,outline=color,width=lw)
        draw.ellipse(b(40,12,90,61),fill=color if fill else None,outline=color,width=lw)
        draw.polygon([p(12,46),p(50,88),p(88,46)],fill=color if fill else None)
        stroke([(10,43),(50,88),(90,43)])
    elif name=="chat":
        draw.rounded_rectangle(b(10,14,90,77),radius=max(3,round(18*k)),outline=color,
                               fill=color if fill else None,width=lw)
        draw.polygon([p(25,75),p(26,94),p(51,76)],fill=color)
        if not fill:
            for xx in (34,50,66):draw.ellipse(b(xx-4,44,xx+4,52),fill=color)
    elif name=="bookmark":
        pts=[p(20,11),p(80,11),p(80,90),p(50,70),p(20,90)]
        draw.polygon(pts,fill=color if fill else None)
        stroke([(20,90),(20,11),(80,11),(80,90),(50,70),(20,90)])
    elif name=="globe":
        draw.ellipse(b(12,12,88,88),outline=color,width=lw)
        draw.ellipse(b(36,12,64,88),outline=color,width=max(2,lw-1))
        stroke([(13,48),(87,48)])
        draw.arc(b(18,27,82,74),start=0,end=180,fill=color,width=max(2,lw-1))
        draw.arc(b(18,27,82,74),start=180,end=360,fill=color,width=max(2,lw-1))
    elif name=="lock":
        draw.rounded_rectangle(b(20,43,80,89),radius=max(2,round(8*k)),
                               fill=color if fill else None,outline=color,width=lw)
        draw.arc(b(30,11,70,68),start=180,end=360,fill=color,width=lw)
        if not fill:draw.ellipse(b(46,59,54,67),fill=color)
    elif name=="sparkle":
        draw.polygon([p(50,4),p(61,38),p(95,50),p(61,61),p(50,96),p(39,61),
                      p(5,50),p(39,38)],fill=color)
    elif name=="camera":
        draw.rounded_rectangle(b(8,24,92,82),radius=max(2,round(12*k)),
                               outline=color,width=lw)
        draw.polygon([p(25,24),p(37,11),p(65,11),p(75,24)],fill=color)
        draw.ellipse(b(35,37,65,67),outline=color,width=lw)
        draw.ellipse(b(75,33,82,40),fill=color)
    elif name=="users":
        draw.ellipse(b(23,13,61,50),outline=color,width=lw)
        draw.arc(b(12,49,73,103),start=180,end=360,fill=color,width=lw)
        draw.arc(b(56,19,87,53),start=235,end=70,fill=color,width=lw)
        draw.arc(b(61,50,96,93),start=255,end=345,fill=color,width=lw)
    elif name=="eye":
        draw.ellipse(b(36,31,64,67),outline=color,width=lw)
        draw.arc(b(5,14,95,86),start=200,end=340,fill=color,width=lw)
        draw.arc(b(5,14,95,86),start=20,end=160,fill=color,width=lw)
    elif name=="bolt":
        draw.polygon([p(55,3),p(17,55),p(47,55),p(39,97),p(87,38),p(54,38)],fill=color)
    elif name=="play":
        draw.polygon([p(25,12),p(88,50),p(25,88)],fill=color)
    elif name=="grid":
        for a in (12,53):
            for c in (12,53):
                draw.rounded_rectangle(b(a,c,a+34,c+34),
                     radius=max(2,round(7*k)),outline=color,width=lw)
    elif name=="plus":
        draw.line([p(50,15),p(50,85)],fill=color,width=lw)
        draw.line([p(15,50),p(85,50)],fill=color,width=lw)
    else:
        draw.ellipse(b(15,15,85,85),outline=color,width=lw)
        draw.ellipse(b(45,45,55,55),fill=color)
