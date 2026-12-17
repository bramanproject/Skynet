from director import evaluate
import unittest, tempfile
from pathlib import Path
root=Path(__file__).parent
class Finance(unittest.TestCase):
    def test_total(self):self.assertIn('5600.00',evaluate(root/'EXAMPLE.csv','1000'))
    def test_empty(self):self.assertIn('неизвестен',evaluate(root/'channels.csv','0'))
    def test_limits(self):
        for x in ['NaN','-1','', '1e100']:
            with self.assertRaises(ValueError):evaluate(root/'EXAMPLE.csv',x)
    def test_owner_minutes_must_be_integer(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'t.csv'
            text=(root/'EXAMPLE.csv').read_text(encoding='utf-8')
            f.write_text(text.replace(',120\n',',120.5\n'),encoding='utf-8')
            with self.assertRaises(ValueError):evaluate(f,'0')
    def test_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'t.csv'
            text=(root/'EXAMPLE.csv').read_text(encoding='utf-8')
            for t in [text.replace('site','PARTNER'),text.replace('9800,0','9800,9999'),text.replace('9800',''),text.replace('10,6','1,6')]:
                f.write_text(t,encoding='utf-8')
                with self.assertRaises(ValueError):evaluate(f,'0')
if __name__=='__main__':unittest.main()
