import json
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import app.__main__ as server
from app.analytics import seed

class HTTPTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=Path(tmp.name)/"test.sqlite3"
        seed(db)
        patcher=patch.multiple(server,DB=db,SCOPE="moscow",MODEL=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.http=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        t=threading.Thread(target=self.http.serve_forever,daemon=True)
        t.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(t.join,3)
        self.addCleanup(self.http.shutdown)
        self.url="http://127.0.0.1:"+str(self.http.server_port)

    def call(self,path,data=None,headers=None):
        request=urllib.request.Request(self.url+path,
            data=None if data is None else json.dumps(data).encode(),
            headers=headers or {"Content-Type":"application/json"})
        try:
            r=urllib.request.urlopen(request,timeout=3)
        except urllib.error.HTTPError as e:
            r=e
        with r:
            return r.status,r.read(),r.headers

    def test_ui_and_catalog(self):
        code,body,headers=self.call("/")
        self.assertEqual(code,200)
        self.assertIn("1Сила.BI",body.decode())
        self.assertEqual(headers["X-Content-Type-Options"],"nosniff")
        code,body,_=self.call("/api/catalog")
        self.assertEqual(code,200)
        catalog=json.loads(body)
        self.assertEqual(catalog["scope"],"moscow")
        self.assertEqual(catalog["regions"],["Москва"])
        self.assertEqual(len(catalog["metrics"]),3)

    def test_scope_and_confirm(self):
        code,body,_=self.call("/api/ask",{"question":"Выручка за 2026 год по Уралу","scope":"director"})
        self.assertEqual(code,403)
        self.assertIn("denied",json.loads(body))
        code,body,_=self.call("/api/confirm",{"intent":{"metric":"revenue","period":"2026","group":"region","region":None}})
        self.assertEqual(code,200)
        self.assertEqual([r["label"] for r in json.loads(body)["rows"]],["Москва"])

    def test_input_validation(self):
        self.assertEqual(self.call("/api/ask",{"question":1})[0],400)
        self.assertEqual(self.call("/api/confirm",{"intent":{"metric":"invalid"}})[0],400)
        self.assertEqual(self.call("/api/ask",{"question":"x"},{"Content-Type":"text/plain"})[0],415)
        self.assertEqual(self.call("/api/ask",{"question":"x"},{"Content-Type":"application/json","Origin":"https://example.org"})[0],403)

if __name__=="__main__":
    unittest.main()
