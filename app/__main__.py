import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .analytics import seed, METRICS
from .intent import SCOPES, REGIONS, validate
from .service import ask, execute

BASE = Path(__file__).resolve().parent
DB = BASE.parent / "demo.sqlite3"
SCOPE = os.getenv("BI_SCOPE", "director")
MODEL = bool(os.getenv("OLLAMA_MODEL"))

class Handler(BaseHTTPRequestHandler):
    def send(self, code, payload, mime):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(payload)

    def json(self, code, data):
        self.send(code,json.dumps(data,ensure_ascii=False).encode(),"application/json; charset=utf-8")

    def do_GET(self):
        if self.path == "/":
            self.send(200,(BASE/"index.html").read_bytes(),"text/html; charset=utf-8")
        elif self.path == "/api/catalog":
            self.json(200,{"scope":SCOPE,"regions":[REGIONS[k] for k in SCOPES[SCOPE]],"model_enabled":MODEL,
                "metrics":[{"id":k,"name":s[0],"formula":s[2],"unit":s[3],"version":1,"source":"sales"} for k,s in METRICS.items()]})
        else:
            self.json(404,{"error":"Не найдено"})

    def do_POST(self):
        if self.path not in ("/api/ask","/api/confirm"):
            return self.json(404,{"error":"Не найдено"})
        # Reject cross-origin browser requests; local demonstration only.
        if self.headers.get("Origin") not in (None,"http://127.0.0.1:8000","http://localhost:8000"):
            return self.json(403,{"error":"Недопустимый источник запроса"})
        if self.headers.get_content_type()!="application/json":
            return self.json(415,{"error":"Требуется JSON"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=8192:
                return self.json(400,{"error":"Неверный размер запроса"})
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):
                return self.json(400,{"error":"Ожидается объект JSON"})
            if self.path=="/api/confirm":
                result=execute(DB,validate(data.get("intent")),SCOPE)
            else:
                q=data.get("question")
                if not isinstance(q,str) or not 1<=len(q.strip())<=500:
                    return self.json(400,{"error":"Введите вопрос до 500 символов"})
                result=ask(DB,q,data.get("previous"),SCOPE,MODEL)
            self.json(403 if "denied" in result else 200,result)
        except (ValueError,UnicodeError):
            self.json(400,{"error":"Некорректный запрос"})
        except Exception:
            self.log_error("Ошибка расчёта")
            self.json(500,{"error":"Ошибка расчёта"})

if __name__ == "__main__":
    if SCOPE not in SCOPES:
        raise SystemExit("BI_SCOPE должен быть director или moscow")
    seed(DB)
    print("1Сила.BI: http://127.0.0.1:8000 | scope:",SCOPE)
    ThreadingHTTPServer(("127.0.0.1",8000),Handler).serve_forever()
