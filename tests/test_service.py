import tempfile
import unittest
import sqlite3
from pathlib import Path
from unittest.mock import patch
from app.analytics import seed
from app.intent import parse, validate
from app.service import ask, execute

class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"test.sqlite3"
        seed(self.db)

    def test_baseline(self):
        for question, expr in [("Выручка за 2026 год","SUM(amount)"),("Валовая прибыль за 2026 год","SUM(amount-cost)"),("Количество заказов за 2026 год","COUNT(*)")]:
            with self.subTest(question=question), sqlite3.connect(self.db) as c:
                expected=c.execute(f"SELECT {expr} FROM sales WHERE status='completed'").fetchone()[0]
                self.assertEqual(ask(self.db,question)["total"],expected)

    def test_context(self):
        first=ask(self.db,"Выручка по месяцам за 2026 год")
        second=ask(self.db,"А по регионам?",first["intent"])
        self.assertEqual(first["total"], 6062100)
        self.assertEqual(first["total"], second["total"])
        self.assertEqual({row["label"]: row["value"] for row in second["rows"]}, {
            "Москва": 1863400, "Северо-Запад": 2020700, "Урал": 2178000,
        })
        self.assertEqual(len(first["rows"]),11)
        self.assertEqual(len(second["rows"]),3)

    def test_quarter_region(self):
        result=ask(self.db,"Валовая прибыль за 2 квартал 2026 по Москве")
        with sqlite3.connect(self.db) as c:
            expected=c.execute("SELECT SUM(amount-cost) FROM sales WHERE status='completed' AND region='Москва' AND sale_date>='2026-04-01' AND sale_date<'2026-07-01'").fetchone()[0]
        self.assertEqual(result["total"], expected)
        self.assertEqual(result["total"], 169785)

    def test_scope_and_explicit_denial(self):
        result=ask(self.db,"Выручка по регионам за 2026 год",scope="moscow")
        self.assertEqual([r["label"] for r in result["rows"]],["Москва"])
        self.assertIn("denied",ask(self.db,"Выручка за 2026 год по Уралу",scope="moscow"))
        self.assertNotIn("Урал",result["params"])
        self.assertNotIn("Северо-Запад",result["filters"])

    def test_forged_context_cannot_change_scope(self):
        prev={"metric":"revenue","period":"2026","group":"total","region":"ural"}
        self.assertIn("denied",ask(self.db,"А по месяцам?",prev,scope="moscow"))

    def test_invalid_queries(self):
        for q in ["Какая прибыль?","Выручка за 2025 год","Выручка за 2026 год; DROP TABLE sales","Выручка за 2026 год без НДС","Выручка и количество заказов за 2026 год","Выручка за 2026 год по Москве по Уралу"]:
            with self.subTest(q=q):
                self.assertIn("clarify",ask(self.db,q))

    def test_invalid_intents(self):
        base={"metric":"revenue","period":"2026","group":"total","region":None}
        for change in [{"metric":"SUM(secret)"},{"group":"region; DELETE FROM sales"},{"region":[]},{"scope":"director"},{"period":"2025"}]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                execute(self.db,{**base,**change},"moscow")

    def test_model_requires_confirmation(self):
        i={"metric":"revenue","period":"q2","group":"region","region":None}
        with patch("app.service.model_suggestion",return_value=i):
            result=ask(self.db,"сложный вопрос",use_model=True)
        self.assertEqual(result["candidate"],i)
        self.assertNotIn("total",result)
        self.assertIn("total",execute(self.db,i))

    def test_model_unavailable(self):
        with patch("app.service.model_suggestion",return_value=None):
            self.assertIn("clarify",ask(self.db,"сложный вопрос",use_model=True))

    def test_readonly_and_provenance(self):
        before=self.db.read_bytes()
        result=ask(self.db,"Выручка за 2026 год")
        self.assertEqual(before,self.db.read_bytes())
        for field in ("formula","period","filters","source","updated","metric_version","sql","params"):
            self.assertTrue(result[field])

if __name__=="__main__":
    unittest.main()
