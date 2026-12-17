"""Run API and worker in one Railway service so one persistent volume is enough."""
import os, signal, subprocess, sys, time
children=[]
def stop(*_):
    for p in children:
        if p.poll() is None: p.terminate()
    for p in children:
        try: p.wait(timeout=10)
        except Exception: p.kill()
    raise SystemExit(0)
signal.signal(signal.SIGTERM,stop); signal.signal(signal.SIGINT,stop)
children.append(subprocess.Popen([sys.executable,'-m','autonomy.api']))
children.append(subprocess.Popen([sys.executable,'-m','autonomy.worker']))
while True:
    dead=[p for p in children if p.poll() is not None]
    if dead:
        for p in children:
            if p.poll() is None: p.terminate()
        raise SystemExit(1)
    time.sleep(2)
