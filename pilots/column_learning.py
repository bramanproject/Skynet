"""Offline function synthesis by example. No generated source or persistence of samples."""
from dataclasses import dataclass
import io
import csv


def names(headers):
    result=tuple(v.strip().casefold() for v in headers)
    if not 2<=len(result)<=32 or not all(result) or len(set(result))!=len(result):
        raise ValueError("Invalid column set")
    return result


@dataclass(frozen=True)
class Projection:
    columns: frozenset
    selected: tuple

    def __call__(self, raw):
        if not raw or len(raw)>16384 or b"\0" in raw:
            raise ValueError("Invalid sample")
        text=raw.decode("utf-8-sig")
        delimiter,=[d for d in (";",",","\t") if d in text.partition("\n")[0]]
        data=csv.reader(io.StringIO(text,newline=""),delimiter=delimiter,strict=True)
        headers=names(next(data,[]))
        if set(headers)!=self.columns:
            raise ValueError("Changed schema")
        indices=[headers.index(label) for label in self.selected]
        output=io.StringIO(newline="")
        writer=csv.writer(output,delimiter=";")
        writer.writerow(["email","amount"])
        count=0
        for count,row in enumerate(data,1):
            if count>500 or len(row)!=len(headers):
                raise ValueError("Incomplete record")
            writer.writerow([row[i] for i in indices])
        if not count:
            raise ValueError("No data")
        return output.getvalue().encode()


def infer(headers, rows, expected):
    """Infer a unique pair of projections from at least two distinct approved examples."""
    labels=names(headers)
    if (not 2<=len(rows)<=64 or len(rows)!=len(expected) or
            any(len(row)!=len(labels) for row in rows) or any(len(pair)!=2 for pair in expected)):
        raise ValueError("Invalid training set")
    selected=[]
    for position in range(2):
        target=[pair[position] for pair in expected]
        if len(set(target))<2 or not all(isinstance(v,str) and v.strip() for v in target):
            raise ValueError("Not enough variation")
        options=[label for i,label in enumerate(labels) if [row[i] for row in rows]==target]
        if len(options)!=1:
            raise ValueError("Ambiguous example")
        selected.append(options[0])
    if len(set(selected))!=2:
        raise ValueError("Duplicate output")
    return Projection(frozenset(labels),tuple(selected))
