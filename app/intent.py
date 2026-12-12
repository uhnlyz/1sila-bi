"""Untrusted model output is only a candidate, never SQL or authorization."""
import json
import os
import re
import urllib.request
from .analytics import METRICS, GROUPS

REGIONS = {"moscow": "Москва", "northwest": "Северо-Запад", "ural": "Урал"}
SCOPES = {"director": tuple(REGIONS), "moscow": ("moscow",)}
PERIODS = {"2026": ("2026-01-01","2027-01-01","2026, фактическое покрытие: январь–ноябрь"),
           "q1": ("2026-01-01","2026-04-01","I квартал 2026"),
           "q2": ("2026-04-01","2026-07-01","II квартал 2026"),
           "q3": ("2026-07-01","2026-10-01","III квартал 2026"),
           "q4": ("2026-10-01","2027-01-01","IV квартал 2026, данные по ноябрь")}
FIELDS = {"metric", "period", "group", "region"}

def validate(candidate):
    if not isinstance(candidate,dict) or set(candidate)!=FIELDS:
        raise ValueError("Некорректная структура намерения")
    for key, allowed in (("metric",METRICS),("period",PERIODS),("group",GROUPS),("region",REGIONS)):
        value=candidate[key]
        if key=="region" and value is None:
            continue
        if not isinstance(value,str) or value not in allowed:
            raise ValueError("Недопустимый параметр: "+key)
    return dict(candidate)

def parse(question, previous=None):
    """Recognize only explicit supported words; reject unknown constraints."""
    q=question.lower().replace("ё","е").strip()
    hits=[k for k,s in METRICS.items() if re.search(s[4],q)]
    if not hits and "прибыл" in q:
        return {"clarify":"Уточните вид прибыли: в демо доступна валовая прибыль."}
    if len(hits)>1:
        return {"clarify":"Выберите одну метрику."}
    groups=[k for k,p in (("month","по месяцам"),("region","по регионам"),("total","итого")) if p in q]
    if len(groups)>1:
        return {"clarify":"Выберите одну группировку."}
    years=re.findall(r"\b20\d{2}\b",q)
    if any(y!="2026" for y in years):
        return {"clarify":"Доступны только данные 2026 года."}
    quarters=re.findall(r"\b([1-4])\s*(?:-й\s*)?квартал\w*",q)
    if len(set(quarters))>1:
        return {"clarify":"Выберите один квартал."}
    region_patterns={"moscow":r"(?:по\s+)?москв\w*","northwest":r"(?:по\s+)?северо[- ]запад\w*","ural":r"(?:по\s+)?урал\w*"}
    regs=[k for k,p in region_patterns.items() if re.search(p,q)]
    if len(regs)>1:
        return {"clarify":"Выберите один регион."}
    remaining=q
    for k in hits:
        remaining=re.sub(METRICS[k][4]," ",remaining)
    for k in regs:
        remaining=re.sub(region_patterns[k]," ",remaining)
    remaining=re.sub(r"\b[1-4]\s*(?:-й\s*)?квартал\w*"," ",remaining)
    remaining=re.sub(r"\b(?:покажи|покажите|показать|какая|какой|какое|каков|какова|какие|у\s+нас|за|в|2026|год\w*|по\s+месяцам|по\s+регионам|всего|итого|а|теперь|давай|сумма|все\s+регионы|без\s+фильтра)\b"," ",remaining)
    if re.sub(r"[\s?!.,]+","",remaining):
        return {"clarify":"Не удалось однозначно определить запрос. Проверьте метрику, период и фильтры."}
    try:
        prev=validate(previous) if previous is not None else {}
    except ValueError:
        prev={}
    metric=hits[0] if hits else prev.get("metric")
    period="q"+quarters[0] if quarters else "2026" if years else prev.get("period")
    followup=bool(re.match(r"^(?:а|теперь)\b",q)) or not hits
    group=groups[0] if groups else (prev.get("group","total") if followup else "total")
    region=regs[0] if regs else (None if "все регионы" in q or "без фильтра" in q or not followup else prev.get("region"))
    if not (hits or groups or years or quarters or regs or "все регионы" in q or "без фильтра" in q):
        return {"clarify":"Уточните, какой параметр запроса нужно изменить."}
    if not metric or not period:
        return {"clarify":"Укажите метрику (выручка, валовая прибыль, количество заказов) и период 2026 года."}
    return validate({"metric":metric,"period":period,"group":group,"region":region})

def model_suggestion(question, previous=None):
    """Optional local Ollama. A candidate always needs explicit human confirmation."""
    model=os.getenv("OLLAMA_MODEL")
    if not model:
        return None
    schema={"type":"object","properties":{
        "metric":{"enum":list(METRICS)}, "period":{"enum":list(PERIODS)},
        "group":{"enum":list(GROUPS)}, "region":{"enum":[None,*REGIONS]}
    },"required":sorted(FIELDS),"additionalProperties":False}
    payload={"model":model,"stream":False,"format":schema,"options":{"temperature":0},
        "messages":[{"role":"system","content":"Предложи параметры запроса только из схемы. Не пиши SQL. При неоднозначности не угадывай: результат будет показан пользователю для подтверждения."},
        {"role":"user","content":json.dumps({"question":question,"previous":previous},ensure_ascii=False)}]}
    request=urllib.request.Request("http://127.0.0.1:11434/api/chat",json.dumps(payload).encode(),{"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(request,timeout=12) as response:
            result=json.loads(response.read(65536))
        return validate(json.loads(result["message"]["content"]))
    except (OSError,ValueError,KeyError,TypeError):
        return None
