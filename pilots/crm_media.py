"""Offline CSV to private narrated report. Optional media dependencies stay outside runtime."""
import argparse
import base64
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

from .crm_audit import audit, MAX_BYTES

FPS = 24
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


def russian_summary(counts):
    total, clean, repeats, email, amount = counts
    action = ("Сверьте отмеченные строки перед импортом." if total != clean else
              "Замечаний нет. Сначала проверьте импорт на копии базы.")
    return (f"Проверка завершена. Всего строк — {total}. Требуют внимания — {total-clean}. "
            f"Строк с повторяющейся почтой — {repeats}. "
            f"Ошибок в адресах — {email}. В суммах — {amount}. " + action)


def player(folder, counts):
    template = Path(__file__).with_name("crm_player.html.in").read_text(encoding="utf-8")
    clip = base64.b64encode((folder/"Linevia-CRM.mp4").read_bytes()).decode("ascii")
    page = template.replace("__TEXT__", russian_summary(counts)).replace("__CLIP__", clip)
    (folder/"Linevia-Video.html").write_text(page, encoding="utf-8")


def render(counts, folder, demo=False):
    from .crm_motion import frame
    scenes = script(counts)
    ends = narrate(scenes, folder)
    with subprocess.Popen(["ffmpeg","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
                           "-s","720x1280","-framerate",str(FPS),"-i","pipe:0","-an",
                           "-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast",
                           "-movflags","+faststart","Linevia-CRM.mp4"],
                          stdin=subprocess.PIPE, cwd=folder) as encoder:
        try:
            start = 0
            for i,end in enumerate(ends):
                for n in range(start,end):
                    image = frame(counts, scenes[i], i, n/FPS, (n-start)/(end-start), demo)
                    if n == FPS:
                        image.save(folder/"Linevia-CRM.png")
                    encoder.stdin.write(image.tobytes())
                start = end
            encoder.stdin.close()
            if encoder.wait(timeout=60):
                raise RuntimeError("Video encoding failed")
        finally:
            if encoder.poll() is None:
                encoder.kill()
    player(folder, counts)
    run("-i","voice.wav","-c:a","libopus","Linevia-CRM-en.ogg",cwd=folder)
    for name in ("Linevia-CRM.mp4","Linevia-CRM-en.ogg"):
        run("-xerror","-i",name,"-f","null","-",cwd=folder)


def export(raw, destination, demo=False):
    report = audit(raw)
    counts = summary(report)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        folder = Path(tmp)
        (folder/"Linevia-CRM.csv").write_text(report, encoding="utf-8")
        render(counts, folder, demo)
        destination.mkdir(mode=0o700)
        for file in folder.glob("Linevia-*"):
            file.rename(destination/file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    data = (Path(__file__).with_name("crm_example.csv").read_bytes() if args.demo
            else sys.stdin.buffer.read(MAX_BYTES+1))
    export(data, args.destination, args.demo)
