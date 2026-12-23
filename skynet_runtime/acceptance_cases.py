"""Independent labelled examples. No imports from adapters or the candidate solution."""
from dataclasses import dataclass
import csv
import io


@dataclass(frozen=True)
class Layout:
    headers: tuple
    email: int
    amount: int
    delimiter: str = ";"


BASIC = Layout(("email","amount"),0,1)
WIDE = Layout(("Регион","Сумма сделки","Код","Почта"),3,1)
UNKNOWN = Layout(("Статья","Выручка","Адрес клиента"),2,1,",")
EXAMPLES = {"basic":BASIC,"wide":WIDE,"mapping":UNKNOWN}


def examples(layout):
    """Build labelled input from reference positions without using the candidate parser."""
    if (not 2<=len(layout.headers)<=32 or layout.delimiter not in (";",",","\t")
            or any(type(i) is not int or not 0<=i<len(layout.headers) for i in (layout.email,layout.amount))
            or layout.email==layout.amount):
        raise ValueError("Invalid reference")
    def make(head, pairs):
        buf=io.StringIO(newline="")
        writer=csv.writer(buf,delimiter=layout.delimiter)
        writer.writerow(head)
        for email,amount in pairs:
            row=["unused"]*len(head)
            row[layout.email],row[layout.amount]=email,amount
            writer.writerow(row)
        return buf.getvalue().encode()
    records=[("a@example.test","4,50"),("A@example.test","0"),("bad","")]
    expected="record;checks\n1;email_repeated\n2;amount_invalid|email_repeated\n3;email_format|amount_missing\n"
    yield make(layout.headers,records),expected
    yield make(layout.headers,[("b@example.test","16")]),"record;checks\n1;ok\n"
    yield make((*layout.headers,layout.headers[layout.email]),records),None
    yield make(layout.headers,records)+b"incomplete\n",None


