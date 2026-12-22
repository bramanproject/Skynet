"""Audit 27. Identity check for a single synthetic report, not a general upload gate."""
NAME = "demo-checks.csv"
SAMPLE = "record;checks\n1;email_repeated\n2;email_repeated\n3;ok\n".encode("ascii")


def verify(name, mime, size, data):
    """Count verified records after a local round trip. Never return file contents."""
    if (name != NAME or mime != "text/csv" or type(size) is not int
            or size != len(SAMPLE) or type(data) is not bytes or data != SAMPLE):
        raise ValueError("Unexpected demo file")
    return len(data.splitlines()) - 1
