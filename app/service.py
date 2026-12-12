"""Read-only query compiler. Demo scope is set at server startup."""
import sqlite3
from pathlib import Path
from .analytics import METRICS, GROUPS, UPDATED
from .intent import validate, parse, model_suggestion, REGIONS, SCOPES, PERIODS

def execute(path, intent, scope="director"):
    i=validate(intent)
    allowed=SCOPES[scope]
    if i["region"] is not None and i["region"] not in allowed:
        return {"denied":"Запрошенный регион недоступен для текущей демонстрационной роли."}
    regions=[REGIONS[k] for k in ([i["region"]] if i["region"] else allowed)]
    title, expr, formula, unit, _=METRICS[i["metric"]]
    group=GROUPS[i["group"]]
    start,end,period=PERIODS[i["period"]]
    marks=",".join("?" for _ in regions)
    sql=f"SELECT {group} AS label, {expr} AS value FROM sales WHERE status=? AND sale_date>=? AND sale_date<? AND region IN ({marks}) GROUP BY {group} ORDER BY label"
    params=["completed",start,end,*regions]
    con=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        rows=[{"label":k,"value":v} for k,v in con.execute(sql,params)]
    finally:
        con.close()
    return {"metric":title,"metric_version":1,"unit":unit,"formula":formula,"period":period,
        "filters":"status = completed; регионы: "+", ".join(regions),
        "source":"demo.sqlite3 / sales","updated":UPDATED,"group":i["group"],
        "total":sum(r["value"] for r in rows),"rows":rows,"sql":sql,"params":params,
        "intent":i,"scope":scope,"empty":not rows}

def ask(path, question, previous=None, scope="director", use_model=False):
    i=parse(question,previous)
    if "clarify" in i:
        if use_model:
            candidate=model_suggestion(question,previous)
            if candidate:
                if candidate["region"] is not None and candidate["region"] not in SCOPES[scope]:
                    return {"denied":"Регион недоступен для текущей роли."}
                return {"clarify":i["clarify"],"candidate":candidate}
        return i
    return execute(path,i,scope)
