import sqlite3,unittest
from queue_demo import EVENTS, ingest, route
class TestQueue(unittest.TestCase):
    def test_replay(self):
        db=sqlite3.connect(':memory:')
        self.assertEqual(ingest(db,EVENTS),7)
        self.assertEqual(ingest(db,EVENTS),0)
        with self.assertRaises(ValueError):ingest(db,[('id_21','mix','',0),('id_01','mix','',0)])
        self.assertEqual(db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0],7)
        db.close()
    def test_price(self):
        self.assertIn('9500',route('song','yes',3)[1])
        self.assertIn('4000',route('hour','yes',2)[1])
        self.assertEqual(route('song','yes',4)[0],'clarify')
        self.assertNotIn('₽',route('song','unknown',1)[1])
    def test_routing(self):
        for k,answer in [('human','administrator'),('refund','owner_review'),('other','administrator')]:
            self.assertEqual(route(k,'',0)[0],answer)
if __name__=='__main__':unittest.main()
