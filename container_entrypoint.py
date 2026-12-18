"""Initialize the mounted data directory, then irrevocably drop privileges."""
import os
import pwd
import stat
import sys


def main():
    if os.getuid() != 0:
        raise RuntimeError("Volume initializer requires root at startup.")
    account = pwd.getpwnam("skynet")
    fd = os.open("/data", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fchown(fd, account.pw_uid, account.pw_gid)
        os.fchmod(fd, 0o700)
    finally:
        os.close(fd)
    os.setgroups([])
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)
    os.umask(0o077)
    os.environ["HOME"] = account.pw_dir
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("Refusing to run application as root.")
    print("Skynet volume initialized; runtime UID:", os.getuid(), flush=True)
    os.execv(sys.executable, [sys.executable, "-m", "skynet_runtime.main"])


if __name__ == "__main__":
    main()
