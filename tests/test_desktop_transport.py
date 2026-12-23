import gzip
from unittest import TestCase
from unittest.mock import patch
import test_owner_portal
from skynet_runtime import owner_web as web


class Desktop(TestCase):
    setUp=test_owner_portal.Portal.setUp
    def load(self,path,encoding="gzip, deflate",token="synthetic"):
        response=[]
        env=dict(HTTP_HOST=web.HOST,PATH_INFO=path,REQUEST_METHOD="GET",
                 HTTP_ACCEPT_ENCODING=encoding,HTTP_COOKIE=web.COOKIE+"="+token)
        data=self.app(env,lambda status,h:response.extend([status[:3],dict(h)]))
        return response[0],response[1],data[0]

    def test_browser_recovers_static_asset_and_preserves_every_byte(self):
        web._sessions["synthetic"]=web.time.monotonic()+120
        original=b"let x = 1;"+b" "*5000
        ok=(200,"application/javascript",original)
        with patch.object(web,"upstream",side_effect=[TimeoutError(),ok,ok]) as read:
            self.assertEqual(self.load("/ui.js",token="no")[0],"401")
            read.assert_not_called()
            status,h,body=self.load("/ui.js")
            self.assertEqual(status,"200")
            self.assertEqual(h["Content-Encoding"],"gzip")
            self.assertEqual(gzip.decompress(body),original)
            self.assertIn("no-store",h["Cache-Control"])
            self.assertEqual(self.load("/ui.js","gzip;q=0")[2],original)
            self.assertEqual(read.call_count,3)

    def test_no_retry_of_dynamic_reads_and_no_results_after_logout(self):
        web._sessions["synthetic"]=web.time.monotonic()+120
        with patch.object(web,"upstream",side_effect=TimeoutError) as read:
            self.assertEqual(self.load("/api/owner")[0],"502")
            read.assert_called_once()
        def signout(*args):
            web._sessions.clear()
            return 200,"application/javascript",b"old"
        with patch.object(web,"upstream",side_effect=signout):
            self.assertEqual(self.load("/ui.js")[0],"401")
