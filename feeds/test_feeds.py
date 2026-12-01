"""Offline tests: normalization (fixtures saved from real responses), filters, dedupe. Run: python -m unittest test_feeds -v"""
import datetime as dt
import json
import re
import tempfile
import unittest
from pathlib import Path

import alerts
import poll

FIX = Path(__file__).parent / "fixtures"
TODAY = dt.date(2026, 11, 19)


def jf(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def page(name):
    return (FIX / name).read_text(encoding="utf-8")


class FakeHttp:
    """Serves fixtures by URL substring; records requests."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def _find(self, url):
        self.calls.append(url)
        for k, v in self.routes.items():
            if k in url:
                return v
        return None

    get_json = post_json = lambda self, url, *a, **k: self._find(url)
    get_text = lambda self, url, **k: self._find(url)


KEYS = {"company", "title", "location", "remote", "url", "apply_url", "posted", "description_text", "ats", "id"}


def check_shape(tc, jobs):
    tc.assertTrue(jobs)
    for j in jobs:
        tc.assertEqual(set(j), KEYS)
        tc.assertTrue(j["title"] and j["company"] and j["url"] and j["id"])


class TestNormalization(unittest.TestCase):
    def test_greenhouse(self):
        jobs = poll.fetch_greenhouse({"name": "Labelbox", "slug": "labelbox"}, FakeHttp({"greenhouse": jf("greenhouse.json")}))
        check_shape(self, jobs)
        self.assertEqual(jobs[0]["ats"], "greenhouse")
        self.assertRegex(jobs[0]["posted"], r"^\d{4}-\d\d-\d\d$")
        self.assertNotIn("&lt;", jobs[0]["description_text"])  # double-escaped HTML decoded
        self.assertNotIn("<div", jobs[0]["description_text"])

    def test_lever(self):
        jobs = poll.fetch_lever({"name": "Appen", "slug": "appen-2"}, FakeHttp({"lever": jf("lever.json")}))
        check_shape(self, jobs)
        self.assertTrue(jobs[0]["url"].startswith("https://jobs.lever.co/"))

    def test_ashby(self):
        jobs = poll.fetch_ashby({"name": "Kraken", "slug": "kraken.com"}, FakeHttp({"ashbyhq": jf("ashby.json")}))
        check_shape(self, jobs)
        self.assertTrue(jobs[0]["apply_url"].endswith("/application"))

    def test_workable(self):
        jobs = poll.fetch_workable({"name": "Pearl", "slug": "pearltalent"}, FakeHttp({"workable": jf("workable.json")}))
        check_shape(self, jobs)
        self.assertTrue(any(j["remote"] for j in jobs))

    def test_smartrecruiters(self):
        h = FakeHttp({"/postings/744000157667009": {"jobAd": {"sections": {"jobDescription": {"text": "<p>Teach kids</p>"}}},
                                                    "postingUrl": "https://jobs.smartrecruiters.com/X/1", "applyUrl": "https://jobs.smartrecruiters.com/X/1?a"},
                      "postings?": jf("smartrecruiters_list.json")})
        jobs = poll.fetch_smartrecruiters({"name": "Platinum", "slug": "X"}, h)
        check_shape(self, jobs)
        self.assertIn("Teach kids", jobs[0]["description_text"])

    def test_workday_detail_only_for_wanted(self):
        lst, det = jf("workday_list.json"), jf("workday_detail.json")
        h = FakeHttp({"/jobs": lst, "/job/": det})
        jobs = poll.fetch_workday({"name": "Baker Hughes", "tenant": "bakerhughes", "wd": "wd5", "site": "BakerHughes", "search": ["Rio"]},
                                  h, want=lambda j: False)
        self.assertEqual(len(jobs), 0)
        self.assertEqual(jobs.listed, len(lst["jobPostings"]))
        self.assertFalse(any("/job/" in c for c in h.calls))  # no detail calls when nothing wanted
        jobs = poll.fetch_workday({"name": "Baker Hughes", "tenant": "bakerhughes", "wd": "wd5", "site": "BakerHughes", "search": ["Rio"]}, h)
        check_shape(self, jobs)
        self.assertTrue(jobs[0]["description_text"])

    def test_workday_posted_relative(self):
        self.assertEqual(poll.workday_posted("Posted Today", TODAY), "2026-11-19")
        self.assertEqual(poll.workday_posted("Posted Yesterday", TODAY), "2026-11-18")
        self.assertEqual(poll.workday_posted("Posted 13 Days Ago", TODAY), "2026-11-06")
        self.assertEqual(poll.workday_posted("Posted 30+ Days Ago", TODAY), "2026-10-20")

    def test_gupy_company_and_detail(self):
        h = FakeHttp({"/jobs/": page("gupy_job.html"), "grupoiter.gupy.io/": page("gupy_company.html")})
        jobs = poll.fetch_gupy({"name": "Grupo Iter", "slug": "grupoiter"}, h)
        check_shape(self, jobs)
        j = next(x for x in jobs if x["id"] == "12749297")
        self.assertEqual(j["posted"], "2026-10-19")
        self.assertIn("Rio de Janeiro", j["location"])
        self.assertFalse(j["remote"])

    def test_gupy_portal(self):
        jobs = poll.fetch_gupy_portal({"name": "Gupy portal", "terms": ["compras"], "states": ["Rio de Janeiro"], "pages": 1},
                                      FakeHttp({"portal.gupy.io": page("gupy_portal.html")}))
        check_shape(self, jobs)
        self.assertEqual(jobs[0]["ats"], "gupy")
        self.assertRegex(jobs[0]["posted"], r"^\d{4}-")

    def test_inhire(self):
        h = FakeHttp({"/job-posts/public/pages/": jf("inhire_detail.json"), "/job-posts/public/pages": jf("inhire_list.json")})
        jobs = poll.fetch_inhire({"name": "Conta Azul", "slug": "contaazul"}, h)
        check_shape(self, jobs)
        self.assertTrue(jobs[0]["posted"])
        self.assertIn("inhire.app", jobs[0]["url"])

    def test_breezy_himalayas_jobicy(self):
        check_shape(self, poll.fetch_breezy({"name": "Veta", "slug": "veta"}, FakeHttp({"breezy": jf("breezy.json")})))
        hj = poll.fetch_himalayas({"name": "Himalayas", "terms": ["procurement"]}, FakeHttp({"himalayas": jf("himalayas.json")}))
        check_shape(self, hj)
        self.assertEqual(hj[0]["posted"][:2], "20")
        check_shape(self, poll.fetch_jobicy({"name": "Jobicy", "geos": ["latam"]}, FakeHttp({"jobicy": jf("jobicy.json")})))

    def test_empregos(self):
        cards = poll.empregos_cards(page("empregos_search.html"), TODAY)
        self.assertEqual(len(cards), 6)
        c = cards[0]
        self.assertEqual((c["id"], c["company"], c["location"], c["mode"], c["salary"]),
                         ("11879515", "Innolevels", "Rio de Janeiro, RJ", "Remoto", "R$ 9.000,00"))
        self.assertEqual(c["posted"], "2026-09-29")  # "Publicada há 51 dias" before TODAY
        det = poll.empregos_detail(page("empregos_job.html"))
        self.assertTrue(det["description"].startswith("Buscamos um(a) Engenheiro(a) de IA"))
        self.assertEqual((det["salary"], det["mode"]), ("R$ 10.000,00", "Remoto"))
        http = FakeHttp({"/vagas/": page("empregos_search.html"), "/vaga/": page("empregos_job.html")})
        jobs = poll.fetch_empregos({"name": "Empregos", "terms": ["desenvolvedor-de-ia"], "scopes": ["rio"]}, http,
                                   want=lambda j: j["remote"])
        check_shape(self, jobs)
        self.assertEqual(jobs.listed, 6)
        self.assertEqual([j["id"] for j in jobs], ["11879515", "12042389"])  # only remote cards get a detail fetch
        self.assertIn("empregos.com.br/vagas/desenvolvedor-de-ia-em-rio-de-janeiro-rj", http.calls[0])
        self.assertTrue(jobs[0]["remote"] and jobs[0]["description_text"].startswith("Buscamos"))


def J(title, location="", remote=None, desc="", company="Acme", posted="2026-11-18", id="1", ats="x"):
    return poll.make_job(company, title, location, remote, "https://x/1", "https://x/1", posted, desc, ats, id)


class TestFilters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg = json.loads((Path(__file__).parent / "filters.json").read_text(encoding="utf-8"))
        cfg["exclude_company"] = ["acme blocked", "globex"]  # test values; the real list lives in filters.json
        cls.f = poll.Filters(cfg)

    def ev(self, job, days=7):
        return self.f.evaluate(job, days, TODAY)

    def test_tracks_pt_en(self):
        for title, track in [("Analista de Compras Pleno", "procurement"), ("Procurement Specialist", "procurement"),
                             ("Analista de Suprimentos", "procurement"), ("Demand Planner", None),
                             ("Analista de Recrutamento e Seleção", "recruiting"), ("Talent Acquisition Specialist", "recruiting"),
                             ("Assistente Executiva", "assistant"), ("Chief of Staff", "assistant"),
                             ("Analista de Dados", "data_ai"), ("Especialista em Automação de Processos", "data_ai"),
                             ("Analista de Melhoria Contínua", "data_ai"), ("Operations Analyst", "data_ai")]:
            ok, reason, tr, kw = self.ev(J(title, "Rio de Janeiro, RJ"))
            if track:
                self.assertEqual(tr, track, title)
                self.assertTrue(ok, f"{title}: {reason}")

    def test_demand_planning_matches(self):
        self.assertEqual(self.f.track_of("Demand Planning Analyst")[0], "procurement")

    def test_title_exclusions(self):
        for t in ["Estagiário de Compras", "Procurement Intern", "Trainee Supply Chain", "Jovem Aprendiz RH",
                  "Engenheiro de Suprimentos Sênior", "Software Engineer, Data Platform", "Desenvolvedor de Dados",
                  "Diretor de Compras"]:
            ok, reason, *_ = self.ev(J(t, "Rio de Janeiro, RJ"))
            self.assertFalse(ok, t)

    def test_location_rio_vs_other_cities(self):
        self.assertTrue(self.ev(J("Analista de Compras", "Rio de Janeiro, RJ"))[0])
        self.assertTrue(self.ev(J("Analista de Compras", "Centro, Rio de Janeiro - RJ"))[0])
        self.assertTrue(self.ev(J("Analista de Compras", "BR-RJ-RIO DE JANEIRO-AV 1"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "São Paulo, SP"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "Macaé, RJ"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "BR-RJ-MACAE-ESTRADA DE FAZENDA"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "Niterói, Rio de Janeiro"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "Rio Grande do Sul"))[0])

    def test_location_remote(self):
        ok = lambda loc, **kw: self.ev(J("Procurement Analyst", loc, remote=True, **kw))[0]
        self.assertTrue(ok("Remote (Brazil)"))
        self.assertTrue(ok("Remote - LATAM"))
        self.assertTrue(ok("Remote, Worldwide"))
        self.assertTrue(ok("Remote (MX, BR or AR)"))
        self.assertTrue(ok("Remoto - São Paulo, SP"))
        self.assertTrue(ok("Remote"))
        self.assertFalse(ok("Remote (United States)"))
        self.assertFalse(ok("Remote - Europe"))
        self.assertFalse(ok("Remote, Philippines"))
        self.assertFalse(ok("Remote - Colombia"))
        self.assertFalse(self.ev(J("Procurement Analyst", "Remote", remote=True,
                                   desc="You must be located in the United States. No visa sponsorship."))[0])
        self.assertTrue(self.ev(J("Procurement Analyst", "Remote (Brazil)", remote=True,
                                  desc="Our HQ is US-based but you work from Brazil."))[0])

    def test_date_window(self):
        self.assertTrue(self.ev(J("Analista de Compras", "Rio de Janeiro", posted="2026-11-12"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "Rio de Janeiro", posted="2026-11-11"))[0])
        self.assertTrue(self.ev(J("Analista de Compras", "Rio de Janeiro", posted="2026-11-01"), days=30)[0])
        self.assertTrue(self.ev(J("Analista de Compras", "Rio de Janeiro", posted=None))[0])  # undated kept

    def test_description_and_company_exclusions(self):
        self.assertFalse(self.ev(J("Analista de Compras", "Rio de Janeiro", desc="Requisitos: 10+ anos de experiência"))[0])
        self.assertFalse(self.ev(J("Procurement Lead", "Rio de Janeiro", desc="at least 8 years of experience"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "Rio de Janeiro", desc="Registro no CREA obrigatório"))[0])
        self.assertTrue(self.ev(J("Analista de Compras", "Rio de Janeiro", desc="Experiência de 2 a 3 anos"))[0])
        self.assertFalse(self.ev(J("Analista de Compras", "Rio de Janeiro", company="Acme Blocked"))[0])
        self.assertFalse(self.ev(J("AI Automation Analyst", "Remote (Brazil)", remote=True, company="Globex"))[0])

    def test_prefilter(self):
        self.assertTrue(self.f.prefilter(J("Analista de Compras", "Rio de Janeiro")))
        self.assertFalse(self.f.prefilter(J("Analista de Compras", "Curitiba, PR")))
        self.assertFalse(self.f.prefilter(J("Motorista", "Rio de Janeiro")))
        self.assertTrue(self.f.prefilter(J("Analista de Compras", "3 Locations")))


class TestDedupe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = Path(tempfile.mkdtemp())
        (d / "applied.txt").write_text("Semantix, Analista de Automação de Dados (junior/pleno, home office), LinkedIn 4487344062\n"
                                       "Acme Blocked (never), Procurement Lead, LinkedIn 1\n"
                                       "Supergasbras, Analista de Compras Jr, Gupy 11214937\n", encoding="utf-8")
        (d / "apps.md").write_text("| When | Job | Site |\n|---|---|---|\n"
                                   "| 2026-11-16 | Pipefy, Junior Solutions Consultant (Brazil, remote), LinkedIn 4483692284 | x |\n"
                                   "- American Pet, Analista de Compras (InfoJobs 11673607, applied): Pandapé\n", encoding="utf-8")
        cls.a = poll.Applied([(d / "applied.txt", "txt"), (d / "apps.md", "md")])

    def test_exact_and_fuzzy(self):
        self.assertTrue(self.a.match(J("Analista de Automação de Dados", company="Semantix", id="abc")))
        self.assertTrue(self.a.match(J("Analista de Automacao de Dados Pleno", company="Semantix SA", id="abc")))
        self.assertTrue(self.a.match(J("Junior Solutions Consultant", company="Pipefy", id="zz")))
        self.assertTrue(self.a.match(J("Analista de Compras", company="American Pet Brasil", id="q")))

    def test_id_match(self):
        self.assertTrue(self.a.match(J("Totally different title", company="Other", id="11214937")))
        self.assertTrue(self.a.match(poll.make_job("Z", "T", url="https://x.gupy.io/jobs/4487344062?x=1", id="u1")))

    def test_not_matched(self):
        self.assertFalse(self.a.match(J("Analista de Compras Sênior", company="Petrobras", id="5551234")))
        self.assertFalse(self.a.match(J("Analista de Dados", company="Semantix", id="9999999")))  # same company, other role

    def test_seen_roundtrip_and_pipeline(self):
        p = Path(tempfile.mkdtemp()) / "seen.json"
        seen = poll.Seen(p)
        flt = poll.Filters(json.loads((Path(__file__).parent / "filters.json").read_text(encoding="utf-8")))
        jobs = [J("Analista de Compras", "Rio de Janeiro", company="Petrobras", id="5551234"),
                J("Analista de Compras", "São Paulo", company="Vale", id="2"),
                J("Analista de Automação de Dados", "Rio de Janeiro", company="Semantix", id="3")]
        passed, new, drops = poll.process(jobs, flt, self.a, seen, 7, TODAY)
        self.assertEqual(len(passed), 2)
        self.assertEqual([j["company"] for j in new], ["Petrobras"])
        self.assertEqual(drops["already applied"], 1)
        for j in new:
            seen.add(j, "2026-11-19")
        seen.save()
        seen2 = poll.Seen(p)
        _, new2, d2 = poll.process(jobs, flt, self.a, seen2, 7, TODAY)
        self.assertEqual(new2, [])
        self.assertEqual(d2["seen before"], 1)


class TestRobotsAndAlerts(unittest.TestCase):
    def test_robots_wildcards(self):
        r = poll.Robots("User-agent: *\nDisallow: /jobs*&page=\nDisallow: /apply\nAllow: /jobs/api\nDisallow: /\n#c\n")
        self.assertFalse(r.ok("/anything"))
        self.assertTrue(r.ok("/jobs/api"))
        r = poll.Robots("User-agent: *\nDisallow: /jobs*&page=\nDisallow: /apply\n")
        self.assertTrue(r.ok("/jobs/api/search?q=x"))
        self.assertFalse(r.ok("/jobs/api/search?q=x&page=2"))
        self.assertFalse(r.ok("/apply/123"))

    def test_indeed_subject_and_blocks(self):
        msg = {"subject": "Analista de Compras na empresa Gerdau Açominas - Rio de Janeiro",
               "anchors": [{"t": "Analista de Compras Pleno", "h": "https://br.indeed.com/rc/clk?jk=abc123",
                            "b": "Analista de Compras Pleno\nGerdau\nRio de Janeiro, RJ"}]}
        jobs = alerts.parse_indeed(msg, "2026-11-19")
        self.assertEqual(jobs[0]["company"], "Gerdau Açominas")
        self.assertEqual(jobs[0]["title"], "Analista de Compras")
        self.assertTrue(any(j["company"] == "Gerdau" and j["location"].startswith("Rio") for j in jobs))
        self.assertTrue(all(set(j) == KEYS for j in jobs))

    def test_linkedin_gupy_infojobs(self):
        li = alerts.parse_linkedin({"anchors": [{"t": "Assistente Executiva", "h": "https://www.linkedin.com/comm/jobs/view/4490000001?trk=x",
                                                 "b": "Assistente Executiva\nAcme Corp · Rio de Janeiro, RJ"}]})
        self.assertEqual((li[0]["company"], li[0]["location"], li[0]["id"]), ("Acme Corp", "Rio de Janeiro, RJ", "4490000001"))
        gu = alerts.parse_gupy({"anchors": [{"t": "Analista de Suprimentos", "h": "https://acme.gupy.io/jobs/123", "b": "Analista de Suprimentos\nAcme\nRio de Janeiro"}]})
        self.assertEqual(gu[0]["ats"], "alert:gupy")
        ij = alerts.parse_infojobs({"anchors": [{"t": "Comprador", "h": "https://www.infojobs.com.br/vaga-de-comprador__123.aspx", "b": "Comprador\nXPTO\nRio de Janeiro"}]})
        self.assertEqual(ij[0]["company"], "XPTO")


if __name__ == "__main__":
    unittest.main()
