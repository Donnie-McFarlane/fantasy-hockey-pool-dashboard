import io
from pathlib import Path
from urllib.request import urlopen
import cairosvg
from PIL import Image, ImageDraw

teams="ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH".split()
out=Path("logo-preview")
out.mkdir(exist_ok=True)
sheet=Image.new("RGB",(800, 8*112),"white")
draw=ImageDraw.Draw(sheet)
for i,team in enumerate(teams):
    url=f"https://assets.nhle.com/logos/nhl/svg/{team}_light.svg"
    with urlopen(url,timeout=30) as response:
        svg=response.read()
    original=Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg,output_width=512,output_height=512))).convert("RGBA")
    bounds=original.getchannel("A").getbbox()
    if not bounds: raise ValueError(team)
    crop=original.crop(bounds)
    crop.thumbnail((126,126),Image.Resampling.LANCZOS)
    normalized=Image.new("RGBA",(128,128))
    normalized.paste(crop,((128-crop.width)//2,(128-crop.height)//2))
    normalized.save(out/f"{team}.png")
    x=(i%4)*200; y=(i//4)*112
    draw.text((x+8,y+4),team,fill="black")
    for j,img in enumerate((original,normalized)):
        img=img.resize((64,64),Image.Resampling.LANCZOS)
        sheet.paste(img,(x+12+j*85,y+24),img)
        draw.text((x+12+j*85,y+90),("Original","Trimmed")[j],fill="black")
    print(team,bounds)
sheet.save(out/"comparison.png")
