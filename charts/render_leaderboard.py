import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
rows = sorted(json.loads((ROOT.parent / "results" / "engineering_results.json").read_text("utf-8")),
              key=lambda row: -row["score"])
names = {"factoryai":"FactoryAI","pi.dev":"Pi.dev","antigravity":"Antigravity",
         "codex":"Codex","capy":"Capy","opencode":"OpenCode","grokbuild":"Grok Build",
         "t3code":"T3 Code","claudecode":"Claude Code"}
ink, muted, teal, gray = "#192b30", "#51656b", "#08796e", "#839296"

def render(square):
    w,h = (1080,1080) if square else (1600,900)
    scale = 4 if square else 2.4
    im = Image.new("RGB",(round(w*scale),round(h*scale)),"white")
    d = ImageDraw.Draw(im)
    def pt(x,y): return (round(x*scale),round(y*scale))
    def label(x,y,s,size,color=ink,anchor="lm",face="segoeui"):
        font = ImageFont.truetype("C:/Windows/Fonts/"+face+".ttf",round(scale*size))
        d.text(pt(x,y),s,font=font,fill=color,anchor=anchor)
    def line(a,b,color,width=1): d.line([pt(*a),pt(*b)],fill=color,width=round(width*scale))
    def dot(x,y,r,fill,outline=None):
        d.ellipse([pt(x-r,y-r),pt(x+r,y+r)],fill=fill,outline=outline,width=round(2*scale))
    margin = 54 if square else 80
    left,right = (300,798) if square else (360,1180)
    title = "Harness v2: Engineering scores"
    label(margin,72,title,51 if square else 57,face="georgia")
    label(margin,130,"Nine coding harnesses, ranked on their finished submissions.",25,muted)
    dot(margin+7,192,7,teal)
    label(margin+25,192,"Engineering score",22)
    dot(margin+259,192,7,"white",gray)
    label(margin+277,192,"Original compliance score",22)
    top,step = (315,65) if square else (288,53)
    end = top+8*step
    x = lambda v:left+(v-85)*(right-left)/15
    label(margin,top-41,"HARNESS",16,muted,face="seguisb")
    label(w-margin,top-41,"SCORE / 100",16,muted,"rm","seguisb")
    for v in (85,90,95,100):
        label(x(v),top-41,str(v),18,muted,"mm")
        line((x(v),top-17),(x(v),end+17),"#e3e9e8")
    for i,row in enumerate(rows):
        y = top+i*step
        label(margin,y,f"{i+1:02}",17,muted)
        label(margin+43,y,names[row["agent"]],24,face="seguisb")
        a,b = x(row["score"]),x(row["baseline"]["score"])
        line((a,y),(b,y),"#b6c9c7",3)
        dot(b,y,7,"white",gray)
        dot(a,y,8,teal)
        label(w-margin,y,f'{row["score"]:.2f}',28,teal,"rm","seguisb")
    line((margin,end+46),(w-margin,end+46),"#cdd8d6")
    label(margin,end+79,"FactoryAI and Pi.dev were 0.33 points apart. Only runtime separated them.",
          22 if square else 25,face="georgia")
    label(margin,end+121,"Weights: correctness 40  ·  robustness 20  ·  efficiency 20  ·  tests 15  ·  reporting 5",
          19 if square else 21,muted)
    tag = "1x1" if square else "16x9"
    im.save(ROOT/f"engineering_leaderboard_{tag}.png")

if __name__ == "__main__":
    render(False)
    render(True)
