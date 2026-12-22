"""Private, local analysis of paired millisecond markers. No file or model access."""
from math import ceil, floor, isfinite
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
    limits=result.get("drift_range")
    if not limits or not all(isfinite(x) for x in limits) or limits[0]*limits[1]<=0:
        return "Нужны более точные метки обеих дорожек для оценки величины сдвига."
    low,high=sorted(abs(x) for x in limits)
    def interval(scale):
        # Round outwards, never trim the feasible interval to a point.
        a=floor(low*scale*100)/100
        b=ceil(high*scale*100)/100
        return f"{a:.2f}–{b:.2f}".replace(".",",")
    direction="увеличилась" if limits[0]>0 else "уменьшилась"
    return (f"Проверено пар меток · {len(speech)}. За отрезок разность «время движения минус время речи» "
            f"{direction} больше чем на полкадра. "
            f"Величина изменения · {interval(1)} кадра ({interval(1000/rate)} мс). "
            "Это изменение за отрезок. По нему нельзя определить, какая дорожка впереди в конце. "
            "Расчёт допускает одну ошибочную метку. Видео не изменялось.")
