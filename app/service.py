import sqlite3
from pathlib import Path

from .analytics import METRICS, GROUPS, UPDATED
from .intent import validate, parse, model_suggestion, REGIONS, SCOPES, PERIODS


def execute(path, intent, scope="director"):
    intent = validate(intent)
    allowed = SCOPES[scope]
    region = intent["region"]

    if region is not None and region not in allowed:
        return {"denied": "Запрошенный регион недоступен для текущей роли."}

    regions = [REGIONS[code] for code in ([region] if region else allowed)]
    title, expr, formula, unit, _ = METRICS[intent["metric"]]
    group = GROUPS[intent["group"]]
    start, end, period = PERIODS[intent["period"]]
    marks = ",".join("?" for _ in regions)
    sql = (
        f"SELECT {group} AS label, {expr} AS value FROM sales "
        f"WHERE status=? AND sale_date>=? AND sale_date<? AND region IN ({marks}) "
        f"GROUP BY {group} ORDER BY label"
    )
    params = ["completed", start, end, *regions]

    # Соединение для аналитики открываем только на чтение.
    con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        rows = [{"label": label, "value": value}
                for label, value in con.execute(sql, params)]
    finally:
        con.close()

    return {
        "metric": title,
        "metric_version": 1,
        "unit": unit,
        "formula": formula,
        "period": period,
        "filters": "status = completed; регионы: " + ", ".join(regions),
        "source": "demo.sqlite3 / sales",
        "updated": UPDATED,
        "group": intent["group"],
        "total": sum(row["value"] for row in rows),
        "rows": rows,
        "sql": sql,
        "params": params,
        "intent": intent,
        "scope": scope,
        "empty": not rows,
    }


def ask(path, question, previous=None, scope="director", use_model=False):
    intent = parse(question, previous)
    if "clarify" not in intent:
        return execute(path, intent, scope)

    if not use_model:
        return intent

    candidate = model_suggestion(question, previous)
    if not candidate:
        return intent

    region = candidate["region"]
    if region is not None and region not in SCOPES[scope]:
        return {"denied": "Регион недоступен для текущей роли."}

    return {"clarify": intent["clarify"], "candidate": candidate}
