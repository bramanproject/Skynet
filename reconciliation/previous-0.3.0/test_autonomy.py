import tempfile, unittest
from pathlib import Path
from autonomy.store import Store
from autonomy.tools import ToolRunner
from autonomy.llm import ModelRouter
from autonomy.telegram import TelegramBot

class AutonomyTests(unittest.TestCase):
 def test_queue_lifecycle(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(str(Path(d)/'db.sqlite')); i=s.enqueue('x','do x'); t=s.claim()
   self.assertEqual(t['id'],i); s.finish(i,'ok'); self.assertEqual(s.list_tasks()[0]['status'],'done')
 def test_path_escape_denied(self):
  with tempfile.TemporaryDirectory() as d:
   t=ToolRunner(d)
   with self.assertRaises(ValueError): t('read_file',{'path':'../outside'})
 def test_secrets_denied(self):
  with tempfile.TemporaryDirectory() as d:
   t=ToolRunner(d)
   with self.assertRaises(ValueError): t('read_file',{'path':'.env'})
 def test_zero_budget_blocks_before_network_call(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(str(Path(d)/'db.sqlite')); r=ModelRouter(); r.store=s; r.primary_key='dummy'; r.max_monthly_spend=0
   with self.assertRaisesRegex(RuntimeError,'Monthly model budget cap'):
    r._request(r.primary_base,r.primary_key,r.primary_model,[{'role':'user','content':'hello'}])
 def test_web_search_respects_zero_budget(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(str(Path(d)/'db.sqlite')); t=ToolRunner(d,store=s); t.deepseek_key='dummy'; t.monthly_cap=0
   with self.assertRaisesRegex(RuntimeError,'Monthly spend cap'):
    t('web_search',{'query':'official API documentation'})
 def test_web_fetch_rejects_non_http_url(self):
  with tempfile.TemporaryDirectory() as d:
   t=ToolRunner(d)
   with self.assertRaises(ValueError): t('web_fetch',{'url':'file:///etc/passwd'})
 def test_telegram_requires_pairing_code(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(str(Path(d)/'db.sqlite')); bot=TelegramBot(s); bot.token='dummy'; bot.pairing='secret-code'; calls=[]
   def fake_call(method,payload):
    calls.append((method,payload))
    if method=='getUpdates': return {'result':[{'update_id':5,'message':{'chat':{'id':123},'text':'/start wrong'}}]}
    return {'ok':True}
   bot._call=fake_call; bot.poll(); self.assertIsNone(s.get_setting('owner_chat_id'))
 def test_telegram_pairing_binds_owner(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(str(Path(d)/'db.sqlite')); bot=TelegramBot(s); bot.token='dummy'; bot.pairing='secret-code'
   def fake_call(method,payload):
    if method=='getUpdates': return {'result':[{'update_id':6,'message':{'chat':{'id':456},'text':'/start secret-code'}}]}
    return {'ok':True}
   bot._call=fake_call; bot.poll(); self.assertEqual(s.get_setting('owner_chat_id'),'456')
 def test_shell_is_not_exposed(self):
  with tempfile.TemporaryDirectory() as d:
   t=ToolRunner(d)
   with self.assertRaises(ValueError): t('shell',{'command':'whoami'})

if __name__=='__main__': unittest.main()
