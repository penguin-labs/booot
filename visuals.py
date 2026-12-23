"""Twelve materially different Pillow art directions, plus curated digests."""
from __future__ import annotations
import io
import math
import random

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, UnidentifiedImageError

W,H = 1100,620
SCHEMES = {
  "neon":("#101023","#00f4e4","#ff5dc9"),
  "paper":("#f8f0dd","#272622","#b94e3a"),
  "cosmic":("#11113d","#ffe18c","#a28aff"),
  "pixel":("#101e38","#99f97f","#ffca55"),
  "bento":("#f6e8ff","#261445","#ff6f83"),
  "terminal":("#071d19","#bdffbc","#4cb8a1"),
  "sunset":("#fcb486","#401b50","#ffe56b"),
  "glass":("#1d3279","#ffffff","#86ddff"),
  "ink":("#f8f6ef","#151515","#ee554b"),
  "bloom":("#fff1f1","#5b385c","#b9548e"),
  "brutal":("#f4f255","#191919","#ef4f49"),
  "retro":("#e6b981","#442d35","#f16d36"),
}
def font(sz,bold=True):
    name="DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try: return ImageFont.truetype(name,sz)
    except OSError: return ImageFont.load_default()

def write(d, xy, value, max_width, size=48, color="white", lines=2, bold=True):
    value=" ".join(str(value).split())[:350]
    for s in range(size,13,-2):
        f=font(s,bold)
        rows=[""]
        for word in value.split():
            trial=(rows[-1]+" "+word).strip()
            if rows[-1] and d.textlength(trial,font=f)>max_width:
                rows.append(word)
            else: rows[-1]=trial
        if len(rows)<=lines and all(d.textlength(v,font=f)<=max_width for v in rows):
            break
    rows=rows[:lines]
    if rows and d.textlength(rows[-1],font=f)>max_width:
        while rows[-1] and d.textlength(rows[-1]+"…",font=f)>max_width:
            rows[-1]=rows[-1][:-1]
        rows[-1]+="…"
    for i,line in enumerate(rows):
        d.text((xy[0],xy[1]+i*(s+9)),line,font=f,fill=color)

def gradient(top,bottom):
    im=Image.new("RGB",(W,H))
    d=ImageDraw.Draw(im)
    a=tuple(bytes.fromhex(top.lstrip("#")))
    b=tuple(bytes.fromhex(bottom.lstrip("#")))
    for y in range(H):
        p=y/(H-1)
        d.line((0,y,W,y),fill=tuple(round(x*(1-p)+z*p) for x,z in zip(a,b)))
    return im

def icon_image(data):
    if data:
        try:
            with Image.open(io.BytesIO(data)) as img:
                if img.width*img.height<=4_000_000:
                    return ImageOps.fit(img.convert("RGB"),(250,250))
        except (OSError,UnidentifiedImageError,ValueError,Image.DecompressionBombError):
            pass
    img=Image.new("RGB",(250,250),"#7054db")
    d=ImageDraw.Draw(img)
    d.ellipse((32,30,218,216),fill="#fcdf8c")
    d.text((70,84),"O",font=font(95),fill="#282542")
    return img

def paste_icon(im, data, x,y, s=240, rounded=True):
    ico=icon_image(data).resize((s,s))
    if rounded:
        m=Image.new("L",(s,s))
        ImageDraw.Draw(m).rounded_rectangle((0,0,s-1,s-1),radius=40,fill=255)
        im.paste(ico,(x,y),m)
    else:
        im.paste(ico,(x,y))

def card(ad, data=None, theme=None, hook=""):
    theme=theme if theme in SCHEMES else ad.get("theme","neon")
    if theme not in SCHEMES: theme="neon"
    bg,ink,accent=SCHEMES[theme]
    rand=random.Random(int(ad.get("gid",0))+sum(map(ord,theme)))
    im=gradient(bg,"#302b6d") if theme in ("neon","cosmic","glass") else Image.new("RGB",(W,H),bg)
    d=ImageDraw.Draw(im)
    if theme=="neon":
        for i in range(19):
            y=40+i*34
            d.line((0,y,1100,y-80),fill="#273657",width=1)
        for radius in (175,210,246,280):
            d.ellipse((760-radius,305-radius,760+radius,305+radius),outline=accent if radius%2 else ink,width=3)
        d.rounded_rectangle((32,32,1067,588),34,outline=ink,width=4)
    elif theme=="paper":
        for x in range(0,W,36):
            d.line((x,0,x-150,H),fill="#eadac4",width=2)
        d.rectangle((30,30,1070,590),outline=ink,width=5)
        d.line((370,74,370,555),fill=accent,width=6)
        for y in range(66,565,29): d.ellipse((14,y,47,y+24),fill="#d4c7b7")
    elif theme=="cosmic":
        for _ in range(170):
            x,y=rand.randrange(W),rand.randrange(H)
            d.ellipse((x,y,x+2,y+2),fill="#f9e6dd")
        for rad in (190,255,312):
            d.ellipse((777-rad,301-rad,777+rad,301+rad),outline=accent,width=3)
        d.ellipse((725,45,1035,355),fill="#d890a6",outline=ink,width=8)
    elif theme=="pixel":
        for x in range(0,W,32):
            for y in range(0,H,32):
                if (x//32+y//32)%3==0:
                    d.rectangle((x,y,x+30,y+30),fill="#1f3750")
        d.rectangle((32,32,1067,586),outline=ink,width=12)
        for x in range(600,1050,50):d.rectangle((x,520,x+22,542),fill=accent)
    elif theme=="bento":
        d.rounded_rectangle((25,25,1068,586),28,fill="#eac7ef")
        d.rounded_rectangle((46,45,723,566),26,fill="#fff6fb")
        d.rounded_rectangle((747,45,1044,311),26,fill="#fa86a4")
        d.rounded_rectangle((747,330,1044,566),26,fill="#8b70ca")
        for r in range(60,180,21):
            d.arc((824-r,435-r,824+r,435+r),15,165,fill="#ead3fa",width=5)
    elif theme=="terminal":
        for x in range(40,W,28):
            for y in range(80,H,28):
                if rand.random()<0.3:d.text((x,y),".",font=font(13),fill="#285e4f")
        d.rounded_rectangle((20,20,1080,600),25,outline=ink,width=4)
        d.rectangle((24,27,1076,92),fill="#153d34")
        for n,color in enumerate(("#fd7777","#ffdc7c","#86e5af")):d.ellipse((55+n*34,47,73+n*34,65),fill=color)
        d.text((185,46),"orbit@discovery:~",font=font(26),fill=ink)
    elif theme=="sunset":
        for y in range(H):
            pct=y/H
            d.line((0,y,W,y),fill=(250,int(176-82*pct),int(143+40*pct)))
        d.ellipse((720,50,1080,410),fill="#ffea9a")
        for n in range(11):
            y=385+n*16
            d.line((620,y,1100,y),fill="#8f436e",width=7)
        d.polygon([(0,525),(212,402),(460,530),(690,417),(1100,560),(1100,620),(0,620)],fill="#563160")
    elif theme=="glass":
        for n in range(8):
            x=rand.randrange(W);y=rand.randrange(H)
            d.ellipse((x-110,y-110,x+110,y+110),fill=["#2266a3","#633a93","#2659aa"][n%3])
        im=im.filter(ImageFilter.GaussianBlur(35));d=ImageDraw.Draw(im)
        d.rounded_rectangle((31,34,1068,580),33,fill="#243c83",outline="#8bdef0",width=3)
        d.rounded_rectangle((550,105,1027,538),28,outline="#a6f1f3",width=2)
    elif theme=="ink":
        for n in range(30):
            x=rand.randrange(W);y=rand.randrange(H)
            d.line((x,y,x+rand.randrange(60,160),y+8),fill="#ddd8cf",width=5)
        d.rectangle((22,22,1078,598),outline="#151515",width=9)
        d.polygon([(740,22),(1080,22),(1080,155),(780,136)],fill=accent)
        d.line((28,555,1068,555),fill=ink,width=5)
    elif theme=="bloom":
        for x,y in [(784,180),(955,340),(850,505),(510,35)]:
            for angle in range(0,360,45):
                cx=x+math.cos(math.radians(angle))*78
                cy=y+math.sin(math.radians(angle))*78
                d.ellipse((cx-49,cy-49,cx+49,cy+49),fill="#f6bbd9")
            d.ellipse((x-40,y-40,x+40,y+40),fill="#fbe593")
        d.rounded_rectangle((22,22,1078,598),45,outline=ink,width=4)
    elif theme=="brutal":
        d.rectangle((0,0,1100,135),fill="#191919")
        d.polygon([(550,140),(1100,140),(1100,620),(740,620)],fill=accent)
        d.rectangle((38,157,730,569),outline="#191919",width=10)
        for y in range(182,557,32):d.line((780,y,1060,y),fill="#191919",width=5)
    elif theme=="retro":
        d.ellipse((710,24,1290,605),fill="#c35c44")
        for r in range(45,270,20):
            d.ellipse((995-r,310-r,995+r,310+r),outline="#ffcd8a",width=6)
        d.rectangle((26,26,1075,592),outline=ink,width=7)
        for i in range(12):
            d.line((i*25,0,i*48,H),fill="#e9c895",width=3)
    left= theme in ("paper","bento","ink","retro")
    ico_x,ico_y=(73,203) if left else (794,190)
    paste_icon(im,data,ico_x,ico_y,230,rounded=theme not in ("pixel","brutal"))
    if theme in ("paper","ink","retro"):
        d.rectangle((ico_x-10,ico_y-10,ico_x+240,ico_y+240),outline=ink,width=7)
    if theme=="pixel":
        d.rectangle((ico_x-6,ico_y-6,ico_x+235,ico_y+235),outline=ink,width=9)
    if theme=="brutal":
        d.rectangle((ico_x-8,ico_y-8,ico_x+237,ico_y+237),outline=ink,width=11)
    text_x,text_w=(410,620) if left else (67,675)
    fg=ink
    if theme in ("neon","cosmic","terminal","glass","pixel"):
        fg="#fdfcff"
    if theme=="sunset":fg="#401b50"
    if theme=="brutal":fg="#191919"
    if theme=="terminal":fg="#c8ffd2"
    d.rounded_rectangle((text_x,156,text_x+min(text_w-24,300),200),10,fill=accent if theme!="neon" else "#1b6e72")
    write(d,(text_x+16,162),ad.get("category","community").upper()+"  /  ORBIT",268,22,"#15151e",1)
    write(d,(text_x,236),ad.get("name","New community"),text_w,58,fg,2)
    desc=hook or ad.get("summary","Discover something new together.")
    write(d,(text_x,389),desc,text_w-15,29,fg,3,bold=False)
    tag_line=ad.get("tags","").replace(",", "   •   ")
    write(d,(text_x,538),tag_line or "Join the conversation",text_w,21,fg,1,False)
    return im

def collage(items):
    out=Image.new("RGB",(1200,900),"#0f1530")
    d=ImageDraw.Draw(out)
    write(d,(47,24),"ORBIT • COMMUNITY PICKS",1080,44,"#e1faff",1)
    for idx,(ad,data) in enumerate(items[:3]):
        x,y=45,115+idx*245
        thumb=card(ad,data).resize((400,225),Image.Resampling.LANCZOS)
        out.paste(thumb,(x,y))
        d.rounded_rectangle((462,y,1157,y+225),22,fill="#1e2c54")
        write(d,(488,y+27),ad["name"],632,37,"#e9fcff",2)
        write(d,(490,y+119),ad["summary"],630,25,"#b9d5e8",2,False)
    write(d,(44,857),"DISCOVER / Use the /discover command to explore and request invites",1130,18,"#a1b0e3",1)
    return out

def metrics(ad):
    im=Image.new("RGB",(1100,530),"#0a182d")
    d=ImageDraw.Draw(im)
    write(d,(55,32),"CAMPAIGN / SIGNAL",900,31,"#7cfff1",1)
    write(d,(52,102),ad["name"],980,56,"#ffffff",2)
    vals=[("CARDS SHOWN",ad["shown"]),("INVITES REQUESTED",ad["opened"]),("SPOTLIGHTS","Every 6h")]
    for i,(title,val) in enumerate(vals):
        x=49+i*352
        d.rounded_rectangle((x,247,x+333,445),24,fill=["#233452","#29334b","#273a53"][i])
        write(d,(x+25,283),str(val),280,53,"#f3eeff",1)
        write(d,(x+25,391),title,280,18,"#9cdcef",1)
    return im

def guide():
    im=Image.new("RGB",(1100,620),"#17142a")
    d=ImageDraw.Draw(im)
    for i in range(14):
        d.ellipse((670-i*16,90+i*12,1130-i*9,530+i*7),outline=["#7b68f9","#50dfdc"][i%2],width=3)
    write(d,(55,37),"ORBIT",880,85,"#edffb8",1)
    write(d,(58,147),"Discovery without the bump spam",650,34,"#ffffff",2)
    commands=[
      ("CAMPAIGN","/campaign create   /campaign preview"),
      ("EXPLORE","/discover   /network"),
      ("COLLAB","/partner propose   /partner inbox"),
      ("PUBLISH","/feed enable   /feed preview"),
      ("CREATE","/campaign ideas   /campaign studio"),
    ]
    for i,(title,cmd) in enumerate(commands):
        y=253+i*62
        d.rounded_rectangle((49,y,720,y+53),14,fill="#302b50")
        write(d,(64,y+10),title,158,19,"#a1fcde",1)
        write(d,(233,y+11),cmd,468,19,"#fff8f4",1)
    return im

def file(im,name="orbit.png"):
    output=io.BytesIO()
    im.save(output,"PNG",optimize=True)
    output.seek(0)
    return output
