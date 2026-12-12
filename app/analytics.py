"""Deterministic demo analytics; no LLM or user-provided SQL."""
import re
import sqlite3
from pathlib import Path

METRICS = {
    "revenue": ("Выручка", "COALESCE(SUM(amount),0)", "Сумма продаж со статусом completed, без отмен и возвратов", "₽", r"выручк\w*"),
    "profit": ("Валовая прибыль", "COALESCE(SUM(amount-cost),0)", "Сумма (выручка − себестоимость) завершённых продаж", "₽", r"валов\w*\s+прибыл\w*"),
    "orders": ("Количество заказов", "COUNT(*)", "Количество завершённых заказов", "шт.", r"количество\s+заказ\w*|сколько\s+заказ\w*"),
}
GROUPS = {"total": "'Итого'", "month": "substr(sale_date,1,7)", "region": "region"}
START, END = "2026-01-01", "2027-01-01"
UPDATED = "2026-12-01 (синтетический срез)"

def seed(path):
    path = Path(path)
    if path.exists():
        return
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE sales(id INTEGER PRIMARY KEY, sale_date TEXT, region TEXT, amount INTEGER, cost INTEGER, status TEXT)")
        rows = []
        for m in range(1, 12):
            for i, region in enumerate(("Москва", "Северо-Запад", "Урал")):
                for j in range(1, 13):
                    amount = 10000 + m*700 + i*1300 + j*200
                    rows.append((f"2026-{m:02d}-{j:02d}", region, amount, amount*65//100, "refunded" if j==12 else "completed"))
        con.executemany("INSERT INTO sales(sale_date,region,amount,cost,status) VALUES (?,?,?,?,?)", rows)

def interpret(question):
    q = question.lower().replace("ё", "е").strip()
    hits = [key for key, spec in METRICS.items() if re.search(spec[4], q)]
    if not hits and "прибыл" in q:
        return {"clarify": "В демо доступна валовая прибыль. Уточните: показать валовую прибыль за 2026 год?"}
    if len(hits)!=1:
        return {"clarify": "Укажите одну метрику: выручка, валовая прибыль или количество заказов."}
    group = "month" if "по месяцам" in q else "region" if "по регионам" in q else "total"
    if "по месяцам" in q and "по регионам" in q:
        return {"clarify": "Выберите одну группировку: по месяцам или по регионам."}
    remaining = re.sub(METRICS[hits[0]][4], "", q)
    remaining = re.sub(r"\b(?:покажи|покажите|показать|какая|какой|какое|каков|какова|какие|у\s+нас|за\s+2026\s*(?:год|года)?|в\s+2026\s*(?:году|год)?|по\s+месяцам|по\s+регионам|всего|итого)\b", "", remaining)
    if re.sub(r"[\s?!.,]+","",remaining):
        return {"clarify": "Этот фильтр или период пока не поддерживается. Доступен 2026 год, итог, по месяцам или по регионам."}
    if not re.search(r"\b2026\b",q):
        return {"clarify": "Уточните период: в демо доступны данные за январь–ноябрь 2026 года. Добавьте «за 2026 год»."}
    return {"metric": hits[0], "group": group}

def answer(path, question):
    intent = interpret(question)
    if "clarify" in intent:
        return intent
    title, expr, formula, unit, _ = METRICS[intent["metric"]]
    group = GROUPS[intent["group"]]
    sql = f"SELECT {group} AS label, {expr} AS value FROM sales WHERE status = ? AND sale_date >= ? AND sale_date < ? GROUP BY {group} ORDER BY label"
    params = ("completed", START, END)
    con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        rows = [{"label": label, "value": val} for label,val in con.execute(sql,params)]
    finally:
        con.close()
    return {"metric":title,"metric_version":1,"unit":unit,"formula":formula,"period":"2026 (данные по ноябрь включительно)","filters":"status = completed; другие фильтры не заданы","source":"demo.sqlite3 / sales","updated":UPDATED,"group":intent["group"],"total":sum(row["value"] for row in rows),"rows":rows,"sql":sql,"params":params}
