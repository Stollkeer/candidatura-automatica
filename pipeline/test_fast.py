"""Offline tests for fast.py (duplicate checks and batch parsing). Run: python -m unittest test_fast -v"""
import json
import os
import tempfile
import unittest

import fast

LOG = """| Date | Company, role | Route | CV | Notes | Status |
|---|---|---|---|---|---|
| 2026-11-16 | SFERA Multifranquias, Analista de Dados - Centro (RJ), LinkedIn 4473531936 | Pandapé | PT | x | CONFIRMED |
| 2026-11-22 | Grein RH, Analista de Supply Chain - Gestão de Materiais (remoto), score 60 | empregos.com.br vaga 12042920 | p | x | CONFIRMED |
| 2026-11-22 | Veluplast, Analista de Automação e Inteligência Artificial (Rio) | empregos.com.br vaga 12043658 | p | x | CONFIRMED |
"""


class TestFast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.log = os.path.join(cls.d, "APPLICATIONS.md")
        open(cls.log, "w", encoding="utf-8").write(LOG)
        cls.q = os.path.join(cls.d, "queue.jsonl")
        with open(cls.q, "w", encoding="utf-8") as f:
            f.write(json.dumps({"company": "Wilson Sons", "title": "Analista de Suprimentos Sênior", "status": "applied"}) + "\n")
            f.write(json.dumps({"company": "Acme", "title": "Comprador", "status": "asked"}) + "\n")

    def test_company_title_match_ignores_case_accents_suffixes(self):
        h = fast.dupe_local("Sfera Multifranquias", "Analista de Dados - Centro (RJ)", [self.log], None)
        self.assertEqual(len(h), 1)
        h = fast.dupe_local("VELUPLAST LTDA", "Analista De Automacao E Inteligencia Artificial", [self.log], None)
        self.assertEqual(len(h), 1)

    def test_same_company_other_role_is_new(self):
        self.assertEqual(fast.dupe_local("Sfera Multifranquias", "Analista de Planejamento Hering e Levi's", [self.log], None), [])

    def test_unknown_company_is_new(self):
        self.assertEqual(fast.dupe_local("Globex", "Comprador", [self.log], self.q), [])

    def test_queue_applied_counts_asked_does_not(self):
        self.assertEqual(len(fast.dupe_local("Wilson Sons", "Analista de Suprimentos Sr", [], self.q)), 1)
        self.assertEqual(fast.dupe_local("Acme", "Comprador", [], self.q), [])

    def test_dupe_by_url_id(self):
        u = "https://www.empregos.com.br/vaga/12042920/analista-de-supply-chain-gestao-de-materiais-em-araucaria-pr"
        self.assertEqual(fast.url_ids(u), ["12042920"])
        self.assertEqual(len(fast.dupe_url(u, [self.log])), 1)
        self.assertEqual(fast.dupe_url("https://x.gupy.io/jobs/999999999", [self.log]), [])

    def test_batch_lines(self):
        p = os.path.join(self.d, "b.txt")
        open(p, "w", encoding="utf-8").write("# c\n\nhttps://a/1 | Acme | Comprador\nhttps://b/2\n")
        self.assertEqual(fast.batch_lines(p), [{"url": "https://a/1", "company": "Acme", "title": "Comprador"},
                                               {"url": "https://b/2", "company": "", "title": ""}])


if __name__ == "__main__":
    unittest.main()
