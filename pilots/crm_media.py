"""Offline CSV to private narrated report. Optional media dependencies stay outside runtime."""
import argparse
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

from .crm_audit import audit, MAX_BYTES

FPS = 20
SIZE = (720, 1280)


def summary(report):
    rows = [set(line.split(";")[1].split("|")) for line in report.splitlines()[1:]]
    return (len(rows), sum(r == {"ok"} for r in rows),
            sum("email_repeated" in r for r in rows),
            sum(bool(r & {"email_format", "email_missing"}) for r in rows),
            sum(bool(r & {"amount_missing", "amount_invalid"}) for r in rows))


def script(counts):
    total, clean, repeats, email, amount = counts
    action = ("Сверьте отмеченные строки", "Не удаляйте повторы без сверки.",
              "Review flagged rows before import. Never merge by email alone.") if clean < total else (
              "Проверьте пробный импорт", "Сначала на копии базы.",
              "No issues found in these checks. Test the import on a copy.")
    return [
        ("Проверка CRM", f"Проверено строк — {total}",
         f"I checked {total} records. Records that need review, {total-clean}."),
        ("Повторы адресов", "Проверьте, разные ли это сделки.",
         f"Rows sharing an email address, {repeats}. These may be separate deals."),
        ("Качество полей", "Ошибки могут совпадать",
         f"Email issues, {email}. Amount issues, {amount}. A row can have both."),
        action,
    ]


def run(*args, **kwargs):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", *args],
                   check=True, timeout=60, **kwargs)


def narrate(scenes, folder):
    ends = []
    rate = 16000
    with wave.open(str(folder/"voice.wav"), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        for _, _, text in scenes:
            # Only fixed English templates and aggregate integers reach Flite.
            (folder/"line.txt").write_text(text, encoding="ascii")
            run("-y", "-f", "lavfi", "-i", "flite=textfile=line.txt:voice=slt",
                "-ar", str(rate), "-ac", "1", "-c:a", "pcm_s16le", "line.wav", cwd=folder)
            with wave.open(str(folder/"line.wav"), "rb") as src:
                out.writeframes(src.readframes(src.getnframes()))
            out.writeframes(bytes(rate))
            ends.append(math.ceil(out.getnframes()*FPS/rate))
    return ends


def render(counts, folder, demo=False):
    from PIL import Image, ImageDraw, ImageFont
    scenes = script(counts)
    ends = narrate(scenes, folder)
    total, clean, repeats, email, amount = counts
    mint, coral, white, muted = "#65f2cd", "#ff9476", "#f4f6ff", "#adbad0"
    fonts = {n: ImageFont.truetype("DejaVuSans"+("-Bold" if n >= 36 else "")+".ttf", n)
             for n in (22, 27, 36, 124)}
    labels = [("Без замечаний", clean), ("Повтор адреса", repeats),
              ("Ошибка адреса", email), ("Ошибка суммы", amount)]
    base = Image.new("RGB", SIZE, "#10182b")
    draw = ImageDraw.Draw(base)
    draw.text((48,68), "SKYNET   /   CRM", mint, font=fonts[27])
    draw.text((671,72), "УЧЕБНЫЕ ДАННЫЕ" if demo else "ЛОКАЛЬНЫЙ ОТЧЁТ",
              muted, font=fonts[22], anchor="ra")
    draw.text((48,1135), "Проверка адресов и сумм перед импортом", muted, font=fonts[22])
    for i, (title, subtitle, _) in enumerate(scenes):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        draw.text((48,190), title, white, font=fonts[36])
        draw.text((48,267), [str(total-clean),str(repeats),str(email+amount),str(clean)][i],
                  mint if i == 3 or total == clean else coral, font=fonts[124])
        draw.text((48,449), ["Требуют проверки","Строки с общим адресом",
                  "Ошибки в полях","Без замечаний"][i], white, font=fonts[27])
        draw.text((48,510), subtitle, muted, font=fonts[27])
        for j, (name, value) in enumerate(labels):
            y = 635 + 112*j
            color = mint if j == 0 else coral
            focus = j in ((0,1,2,3),(1,),(2,3),(0,))[i]
            draw.text((48,y), name, white if focus else muted, font=fonts[27])
            draw.text((670,y), str(value), white, font=fonts[27], anchor="ra")
            draw.rounded_rectangle((48,y+53,670,y+65),6,"#2a3851")
            if value:
                draw.rounded_rectangle((48,y+53,48+max(2,round(622*value/total)),y+65),6,
                                       color if focus else "#687995")
        frame.save(folder/f"scene{i}.png")
        if not i:
            frame.save(folder/"Skynet-CRM.png")
    # Match each slide to actual speech duration, with a continuous progress bar.
    inputs = []
    for i, end in enumerate(ends):
        frames = end - (ends[i-1] if i else 0)
        inputs.extend(["-loop","1","-framerate",str(FPS),"-t",str(frames/FPS),"-i",f"scene{i}.png"])
    graph = ("[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0[slides];"
             f"color=c=0x65f2cd:s=720x8:r={FPS}[bar];"
             f"[slides][bar]overlay=x='-720+720*t/{ends[-1]/FPS}':y=1220:shortest=1[v]")
    run(*inputs, "-i","voice.wav","-filter_complex",graph,"-map","[v]","-map","4:a",
        "-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-movflags","+faststart",
        "-c:a","aac","-ar","48000","Skynet-CRM.mp4",cwd=folder)
    run("-i","voice.wav","-c:a","libopus","Skynet-CRM.ogg",cwd=folder)
    for name in ("Skynet-CRM.mp4","Skynet-CRM.ogg"):
        run("-xerror","-i",name,"-f","null","-",cwd=folder)


def export(raw, destination, demo=False):
    report = audit(raw)
    counts = summary(report)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        folder = Path(tmp)
        (folder/"Skynet-CRM.csv").write_text(report, encoding="utf-8")
        render(counts, folder, demo)
        destination.mkdir(mode=0o700)
        for file in folder.glob("Skynet-CRM.*"):
            file.rename(destination/file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    data = (Path(__file__).with_name("crm_example.csv").read_bytes() if args.demo
            else sys.stdin.buffer.read(MAX_BYTES+1))
    export(data, args.destination, args.demo)
