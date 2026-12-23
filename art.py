"""Instagram-like visual renderer, photo-first and text-first with six visual themes."""
import io
import math
import random
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont,ImageOps,ImageFilter,ImageEnhance,UnidentifiedImageError
from icons import draw_icon

W,H=960,1240
NAVY="#101628"
PALE="#f7f7fa"
ACCENTS=("#ff655b","#7562ef","#05a8aa","#f2a421","#e05eaf","#4f9d62")
FONTS=("DejaVuSans-Bold.ttf","DejaVuSans.ttf")

@lru_cache(maxsize=80)
def font(sz,bold=True):
    try:
        return ImageFont.truetype(FONTS[0 if bold else 1],size=sz)
    except OSError:
        return ImageFont.load_default()

def para(d,text,rect,max_size,color,lines=3,bold=True):
    x,y,width,height=rect
    text=" ".join(str(text).split())[:850]
    # Always test at least one font size, including tiny badges and empty strings.
    rows=[""]
    for s in range(max(16,int(max_size)),13,-2):
        f=font(s,bold)
        words=text.split()
        rows=[""]
        for w in words:
            candidate=(rows[-1]+" "+w).strip()
            if rows[-1] and d.textlength(candidate,font=f)>width:
                rows.append(w)
            else:rows[-1]=candidate
        if len(rows)<=lines and len(rows)*s*1.42<=height and all(d.textlength(t,font=f)<=width for t in rows):
            break
    if len(rows)>lines:
        rows=rows[:lines]
        rows[-1]=rows[-1].rstrip()+"..."
    for k,line in enumerate(rows):
        while line and d.textlength(line,font=f)>width:
            line=line[:-2]+"…"
        d.text((x,y+k*int(s*1.37)),line,font=f,fill=color)
        
def round_image(image,size,radius=40):
    im=ImageOps.fit(image,(size,size),Image.Resampling.LANCZOS)
    mask=Image.new("L",(size,size),0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,size-1,size-1),radius=radius,fill=255)
    return im,mask

def avatar(data,name):
    if data:
        try:
            with Image.open(io.BytesIO(data)) as img:
                im=ImageOps.fit(ImageOps.exif_transpose(img).convert("RGB"),(130,130))
                return im
        except (OSError,UnidentifiedImageError,ValueError,Image.DecompressionBombError):
            pass
    img=Image.new("RGB",(130,130),"#7362da")
    draw=ImageDraw.Draw(img)
    draw.ellipse((10,10,120,120),fill="#f8d4a5")
    para(draw,name[:1].upper(),(42,34,60,65),60,NAVY,1)
    return img

def _photo(data):
    if not data:return None
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.width*img.height>16_000_000:return None
            return ImageOps.exif_transpose(img).convert("RGB")
    except (OSError,UnidentifiedImageError,ValueError,Image.DecompressionBombError):
        return None

def image_backdrop(style,seed):
    rng=random.Random(seed)
    color=ACCENTS[style%len(ACCENTS)]
    img=Image.new("RGB",(W,770),("#17152c","#faf1ea","#112b43","#fff3a1","#1b212c","#f9e9ed")[style])
    d=ImageDraw.Draw(img)
    if style==0: # Neon orbital
        for r in range(120,520,25):
            d.ellipse((480-r,395-r,480+r,395+r),outline=["#ff655b","#8e85ff"][r%2],width=3)
        for _ in range(28):
            x,y=rng.randint(0,W),rng.randint(0,770)
            d.ellipse((x,y,x+3,y+3),fill="#c5eff4")
    elif style==1: # Paper cutouts
        for k in range(9):
            x,y=rng.randint(-100,650),rng.randint(-80,650)
            d.rounded_rectangle((x,y,x+340,y+240),radius=48,outline=["#ef9d83","#b99ef7","#91dacd"][k%3],width=10)
    elif style==2: # Underwater dots
        for x in range(30,W,62):
            for y in range(35,770,62):
                r=(x+y)%18+3
                d.ellipse((x-r,y-r,x+r,y+r),fill="#185e7e")
    elif style==3: # retro sun
        d.ellipse((250,90,760,600),fill="#f29a4c")
        for y in range(400,740,32):d.line((0,y,W,y),fill="#cc5474",width=9)
        d.polygon([(0,770),(0,650),(240,530),(520,690),(720,510),(W,650),(W,770)],fill="#48335f")
    elif style==4: # Brutalist
        d.polygon([(0,0),(960,0),(960,220),(500,470)],fill="#e663c5")
        for y in range(30,770,50):d.line((20,y,940,y),fill="#2d3547",width=7)
        for k in range(14):d.rectangle((k*70,640,k*70+33,675),fill="#ece86e")
    else: # Bloom
        for a,b in ((200,170),(700,350),(450,620)):
            for k in range(12):
                rad=k*math.pi/6
                x,y=a+math.cos(rad)*100,b+math.sin(rad)*100
                d.ellipse((x-80,y-80,x+80,y+80),fill="#e6afd1")
            d.ellipse((a-70,b-70,a+70,b+70),fill="#fff1a1")
    return img

def post_card(post,photo=None,avatar_bytes=None,liked=False,saved=False,following=False,index=0,total=0):
    im=Image.new("RGB",(W,H),PALE)
    d=ImageDraw.Draw(im)
    shade=ACCENTS[post["id"]%len(ACCENTS)]
    # Offset frame shadow gives the card depth without Discord's default embed.
    d.rounded_rectangle((31,38,941,1222),radius=35,fill="#d6d9e5")
    d.rounded_rectangle((20,20,934,1208),radius=35,fill="#ffffff")
    d.rounded_rectangle((22,20,934,29),radius=3,fill=shade)
    a=avatar(avatar_bytes,post["author_name"]).resize((90,90))
    im.paste(a,(55,51))
    d.ellipse((54,50,146,142),outline=shade,width=5)
    para(d,post["author_name"],(167,61,650,50),32,NAVY,1)
    para(d,f"#{post['tag']}" if post["tag"] else "social / feed",(168,107,560,30),21,"#737c91",1,False)
    d.rounded_rectangle((763,61,902,119),18,fill="#e9effa" if post["public"] else "#f2e8ee")
    draw_icon(d,"globe" if post["public"] else "lock",777,73,34,"#4b4c81")
    para(d,"GLOBAL" if post["public"] else "LOCAL",(819,78,80,36),17,"#55516d",1)
    hero=_photo(photo)
    if hero is not None:
        # Lossless crop geometry, bounded high-quality blur and portrait-safe framing.
        hero=ImageEnhance.Contrast(hero).enhance(1.035)
        background=ImageOps.fit(hero,(880,760),Image.Resampling.LANCZOS)
        background=background.filter(ImageFilter.GaussianBlur(27))
        mask=Image.new("L",(880,760),0)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,879,759),radius=29,fill=255)
        im.paste(background,(40,164),mask)
        foreground=ImageOps.contain(hero,(842,720),Image.Resampling.LANCZOS)
        x=40+(880-foreground.width)//2
        y=164+(760-foreground.height)//2
        d=ImageDraw.Draw(im)
        d.rounded_rectangle((x-7,y-7,x+foreground.width+7,y+foreground.height+7),
                            radius=13,fill="#fffdfd",outline=shade,width=2)
        im.paste(foreground,(x,y))
        d=ImageDraw.Draw(im)
        d.rounded_rectangle((64,843,205,902),radius=19,fill="#131829")
        draw_icon(d,"camera",79,854,38,"#a0fff0")
        para(d,"PHOTO",(126,859,71,28),19,"#ffffff",1)
    else:
        bg=image_backdrop(post["id"]%6,post["id"])
        im.paste(bg.resize((880,760)),(40,164))
        d=ImageDraw.Draw(im)
        variant=post["id"]%6
        styles=[
            ("#241e3f","#fff5fa",36),
            ("#fff9ed","#38302b",12),
            ("#103c54","#e7fcff",82),
            ("#fff0d6","#4f2856",22),
            ("#1c1c28","#fff16b",5),
            ("#fff4f5","#583e72",94),
        ]
        back,front,radius=styles[variant]
        if variant==1:
            d.polygon([(78,298),(836,248),(870,806),(118,827)],fill="#f5ac8b")
            d.rounded_rectangle((108,281,851,803),radius=radius,fill=back,outline="#564437",width=5)
        elif variant==4:
            d.rectangle((81,292,871,828),fill="#f4f255")
            d.rectangle((110,268,861,794),fill=back)
            d.polygon([(735,268),(861,268),(861,394)],fill="#ed6f91")
        elif variant==2:
            d.ellipse((105,228,846,856),fill="#22a1b6")
            d.rounded_rectangle((125,271,844,799),radius=radius,fill=back,outline="#dbfafd",width=5)
            for yy in range(305,790,65):
                d.ellipse((92,yy,110,yy+18),fill="#9aeff5")
        elif variant==3:
            d.rounded_rectangle((90,249,864,827),radius=radius,fill=back,outline="#d65c65",width=7)
            d.ellipse((720,281,826,387),fill="#f5bc53")
        elif variant==5:
            d.rounded_rectangle((100,249,854,821),radius=radius,fill=back,outline="#b96ab0",width=7)
            for yy in (315,406,496,593,698):
                d.ellipse((112,yy,137,yy+25),fill="#e5a3c5")
        else:
            d.rounded_rectangle((91,266,857,816),radius=radius,fill=back,outline="#fb62c7",width=6)
            d.arc((590,279,843,528),30,280,fill="#67f9e1",width=16)
        # A graphic quote motif makes the six text templates feel like real prints.
        draw_icon(d,"sparkle",742,313,57,shade)
        para(d,post["caption"],(160,359,655,370),68,front,6)
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((40,936,920,1190),radius=28,fill="#f4f5fa")
    draw_icon(d,"heart",75,970,61,shade if liked else "#62708f",fill=liked)
    draw_icon(d,"chat",215,975,49,"#62708f")
    draw_icon(d,"bookmark",345,973,53,shade if saved else "#62708f",fill=saved)
    para(d,f"{post['likes']} likes · {post['comments']} comments",(430,980,290,42),23,NAVY,1)
    d.rounded_rectangle((745,970,882,1024),15,fill=shade)
    para(d,f"{index+1} / {total}",(780,982,99,36),22,"#ffffff",1)
    d.line((67,1047,884,1047),fill="#e0e1e9",width=2)
    if hero is not None:
        para(d,post["caption"] or "(photo post)",(70,1061,810,112),26,NAVY,3,False)
    else:
        para(d,"Text story · Like, bookmark or leave a comment below",(70,1070,810,75),23,"#6b6b7e",2,False)
    return im

def profile_card(name,stats,post_rows,avatar_bytes=None):
    img=Image.new("RGB",(960,780),"#fcfaf8")
    d=ImageDraw.Draw(img)
    d.rectangle((0,0,960,234),fill="#26294a")
    a=avatar(avatar_bytes,name).resize((160,160))
    mask=Image.new("L",(160,160),0)
    ImageDraw.Draw(mask).ellipse((0,0,159,159),fill=255)
    img.paste(a,(59,57),mask)
    d.ellipse((54,52,225,223),outline="#fdbf78",width=7)
    para(d,name,(263,78,630,72),49,"#ffffff",1)
    para(d,"SOCIAL / PROFILE",(267,155,500,50),22,"#c0b8d8",1)
    for index,(key,value) in enumerate((("POSTS",stats["posts"]),("LOVES",stats["likes"]),("FOLLOWERS",stats["followers"]))):
        x=53+index*305
        d.rounded_rectangle((x,257,x+280,359),20,fill=("#f5e5ed","#e4eafb","#e6f3e6")[index])
        para(d,str(value),(x+20,274,100,50),38,NAVY,1)
        para(d,key,(x+137,291,126,38),19,NAVY,1)
    para(d,"LATEST POSTS",(56,399,700,46),27,NAVY,1)
    for j,post in enumerate(post_rows[:3]):
        x=55+j*305
        y=458
        cover=_photo(post.get("photo"))
        if cover is not None:
            thumb=ImageOps.fit(cover,(280,215),Image.Resampling.LANCZOS)
        else:
            thumb=image_backdrop(post["id"]%6,post["id"]).resize((280,215))
        img.paste(thumb,(x,y))
        d=ImageDraw.Draw(img)
        d.rounded_rectangle((x,y,x+279,y+214),radius=16,outline="#3d3752",width=4)
        para(d,(post.get("caption") or "Photo")[:38],(x+7,691,265,55),20,NAVY,2,False)
    return img

def to_png(im):
    buf=io.BytesIO()
    im.save(buf,format="PNG",optimize=True)
    buf.seek(0)
    return buf

def help_card():
    """Friendly Pillow quick-start guide with clear public audience labels."""
    img=Image.new("RGB",(960,1000),"#121b32")
    d=ImageDraw.Draw(img)
    for y in range(1000):
        tint=y/1000
        d.line((0,y,959,y),fill=(int(18+18*tint),int(27+13*tint),int(50+38*tint)))
    for r in range(60,370,24):
        d.arc((630-r,110-r,630+r,110+r),10,210,fill=("#ff758c" if r%2 else "#82fff5"),width=4)
    d.rounded_rectangle((28,34,931,963),radius=43,outline="#a7b3e9",width=3)
    para(d,"SOCIALCANVAS",(64,62,780,100),62,"#f3eeff",1)
    para(d,"Your Discord social feed",(68,149,795,62),32,"#adfff4",1,False)
    blocks=[
        (247,"01 · BROWSE","/feed · For You, Trending, Explore, Following, Saved", "#292f59"),
        (381,"02 · CREATE","/post · Photo or text, with optional topic", "#3c2d59"),
        (515,"03 · INTERACT","Like, comment, bookmark, follow, mute or skip", "#234956"),
        (649,"04 · IDENTITY","/profile · Your posts and follower stats", "#3a3352"),
    ]
    for y,title,desc,fill in blocks:
        d.rounded_rectangle((60,y,901,y+113),radius=24,fill=fill)
        para(d,title,(84,y+12,740,42),31,"#ffffff",1)
        para(d,desc,(85,y+61,770,43),21,"#dedaf5",1,False)
    d.rounded_rectangle((62,813,900,927),radius=22,fill="#fff0d8")
    draw_icon(d,"globe",82,839,48,"#685c93")
    para(d,"Global by default · /post public:false for server-only",(151,838,712,60),22,"#29213f",2,False)
    return img
