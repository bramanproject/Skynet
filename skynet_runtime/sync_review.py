"""Private, local analysis of paired millisecond markers. No file or model access."""
import re
from pilots.drift_detector import inspect_markers

HELP = ("Проверка синхронизации · три строки\n"
        "/sync 25\n0 100 200 300 400 500 600 700 800\n0 105 210 315 420 525 630 735 840\n"
        "В первой строке частота кадров. Ниже метки речи и движения в миллисекундах, "
        "от 9 до 200 пар по порядку. Подойдут дробные значения.")


def report(text):
    if len(text)>4096:
        return HELP
    try:
        header,a,b=text.splitlines()
        command,fps=header.split()
        if command.casefold()!="/sync":
            return HELP
        def number(s):
            if not re.fullmatch(r"[0-9]{1,8}(?:[.,][0-9]{1,8})?",s):
                raise ValueError
            return float(s.replace(",","."))
        rate=number(fps)
        speech,motion=([number(s) for s in row.split()] for row in (a,b))
        result=inspect_markers(speech,motion,rate,allow_bad_marker=True,rounded_speech=True)
    except ValueError:
        return HELP
    if result.get("needs_precision"):
        return ("Округление или склейка мешают понять, превышает ли плавный сдвиг половину кадра. Нужны более точные "
                "метки обеих дорожек или дополнительные пары между соседними метками.")
    if not result["progressive"]:
        return ("Плавный сдвиг больше половины кадра не подтверждён. "
                "Постоянное смещение и скачки при склейке возможны.")
    shift=result["drift_frames"]
    return (f"Проверено пар меток · {len(speech)}. За этот отрезок движение "
            + ("отстаёт сильнее" if shift>0 else "опережает сильнее")
            + f" на {abs(shift):.2f} кадра ({abs(shift)*1000/rate:.2f} мс). "
            "Оценка по меткам. Видео не изменялось.")
