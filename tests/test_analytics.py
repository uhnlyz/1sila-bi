import sqlite3
import tempfile
import unittest
from pathlib import Path
from app.analytics import seed, answer, interpret

class AnalyticsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"test.sqlite3"
        seed(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_revenue(self):
        result = answer(self.path, "Выручка по месяцам за 2026 год")
        with sqlite3.connect(self.path) as con:
            expected=con.execute("SELECT SUM(amount) FROM sales WHERE status='completed'").fetchone()[0]
        self.assertEqual(result["total"], expected)
        self.assertEqual(len(result["rows"]),11)
        for key in ("formula","period","filters","source","updated","metric_version"):
            self.assertTrue(result[key])

    def test_profit(self):
        result=answer(self.path,"Валовая прибыль по регионам за 2026 год")
        with sqlite3.connect(self.path) as con:
            expected=con.execute("SELECT SUM(amount-cost) FROM sales WHERE status='completed'").fetchone()[0]
        self.assertEqual(result["total"],expected)
        self.assertEqual(len(result["rows"]),3)

    def test_orders(self):
        self.assertEqual(answer(self.path,"Количество заказов за 2026 год")["total"],363)

    def test_clarify(self):
        for question in ("Какая прибыль?","Выручка","Выручка за 2025 год","Выручка за 2026 год по Москве","Выручка по месяцам по регионам за 2026 год","Выручка за 2026 год; DROP TABLE sales"):
            self.assertIn("clarify",interpret(question))

    def test_no_database_write(self):
        before=self.path.read_bytes()
        answer(self.path,"Выручка за 2026 год")
        self.assertEqual(before,self.path.read_bytes())

if __name__ == "__main__":
    unittest.main()
