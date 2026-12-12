import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .analytics import seed, answer

BASE = Path(__file__).resolve().parent
DB = BASE.parent / "demo.sqlite3"

class Handler(BaseHTTPRequestHandler):
    def send(self, code, payload, mime):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def json(self, code, data):
        self.send(code, json.dumps(data,ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        if self.path == "/":
            self.send(200,(BASE/"index.html").read_bytes(),"text/html; charset=utf-8")
        else:
            self.json(404,{"error":"Не найдено"})

    def do_POST(self):
        if self.path != "/api/ask":
            return self.json(404,{"error":"Не найдено"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=8192:
                return self.json(400,{"error":"Неверный размер запроса"})
            data=json.loads(self.rfile.read(n))
            q=data.get("question") if isinstance(data,dict) else None
            if not isinstance(q,str) or not 1<=len(q.strip())<=500:
                return self.json(400,{"error":"Введите вопрос до 500 символов"})
            self.json(200,answer(DB,q))
        except (ValueError,UnicodeError):
            self.json(400,{"error":"Некорректный запрос"})
        except Exception:
            self.json(500,{"error":"Ошибка расчёта"})

if __name__ == "__main__":
    seed(DB)
    print("1Сила.BI: http://127.0.0.1:8000")
    ThreadingHTTPServer(("127.0.0.1",8000),Handler).serve_forever()
