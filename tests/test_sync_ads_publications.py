"""Behavior tests for the ADS publications sync."""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync_ads_publications.py"


def load_sync():
    spec = importlib.util.spec_from_file_location("sync_ads_publications", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["sync_ads_publications"] = module
    spec.loader.exec_module(module)
    return module


BIB_HEADER = """@string{mnras = {Monthly Notices of the Royal Astronomical Society}}
@string{jaavso = {Journal of the American Association of Variable Star Observers}}

"""

EXISTING_BIB = BIB_HEADER + """@ARTICLE{2025MNRAS.543..934U,
       author = {{Uchida}, Shun-ya S. and {Cooray}, Suchetha and {Nishizawa}, Atsushi J.},
        title = "{*Insights into the dependence of galaxy properties on the environment with explainable machine learning models}",
      journal = {\\mnras},
         year = 2025,
        month = oct,
       eprint = {2505.06815},
          doi = {10.1093/mnras/staf1453},
       adsurl = {https://ui.adsabs.harvard.edu/abs/2025MNRAS.543..934U}
}

@INPROCEEDINGS{2025AAS...24512006I,
       author = {{Iyer}, Kartheik and {Cooray}, Suchetha},
        title = "{Understanding the morphological imprints of current and past star formation in galaxies}",
    booktitle = {American Astronomical Society Meeting Abstracts \\#245},
         year = 2025,
        month = jan,
       adsurl = {https://ui.adsabs.harvard.edu/abs/2025AAS...24512006I}
}

@ARTICLE{2025arXiv251024591Y,
       author = {{Ye}, Christine and {Yuan}, Sihan and {Cooray}, Suchetha},
        title = "{*ReplicationBench: Can AI Agents Replicate Astrophysics Research Papers?}",
      journal = {arXiv e-prints},
         year = 2025,
        month = oct,
       eprint = {2510.24591},
          doi = {10.48550/arXiv.2510.24591},
       adsurl = {https://ui.adsabs.harvard.edu/abs/2025arXiv251024591Y}
}
"""

EXISTING_NEWS = """---
layout: page
title: News
---

<!-- ### Recent Updates -->
- **2026/11/13** Updated the SSP template repository.

- **2023/04/01** Moved to National Astronomical Observatory of Japan as a JSPS PD Fellow.
"""

DIFFSKY_BIB = """@ARTICLE{2026arXiv261209353B,
       author = {{Beltz-Mohrmann}, Gillian D. and {Hearin}, Andrew P. and {Cooray}, Suchetha and {Rodrigues}, Nat{\\'a}lia V.~N.},
        title = "{Introducing Diffsky: A Differentiable Model of the Galaxy-Halo Connection}",
      journal = {arXiv e-prints},
         year = 2026,
        month = dec,
       eprint = {2612.09353},
       adsurl = {https://scixplorer.org/abs/2026arXiv261209353B},
      adsnote = {Provided by the SAO/NASA Astrophysics Data System}
}
"""

JAAVSO_BIB = """@ARTICLE{2023JAVSO..51..111M,
       author = {{Matsui}, S.~A. and {Takeuchi}, T.~T. and {Kono}, K.~T. and {Cooray}, S.},
        title = "{Photometric Observations and Period Analysis of an SU UMa-type Dwarf Nova, MASTER OT J004527.52+503213.8}",
      journal = {\\jaavso},
         year = 2023,
        month = jun,
       volume = {51},
        pages = {111},
          doi = {10.48550/arXiv.2303.14558},
       eprint = {2303.14558},
       adsurl = {https://scixplorer.org/abs/2023JAVSO..51..111M}
}
"""

FIRST_AUTHOR_BIB = """@ARTICLE{2027MNRAS.1.1C,
       author = {{Cooray}, Suchetha and {Takeuchi}, Tsutomu T.},
        title = "{A lead paper}",
      journal = {\\mnras},
         year = 2027,
        month = jan,
          doi = {10.1093/mnras/example},
       adsurl = {https://scixplorer.org/abs/2027MNRAS.1.1C}
}
"""

AAS_BIB = """@INPROCEEDINGS{2025AAS...24512006I,
       author = {{Iyer}, Kartheik and {Cooray}, Suchetha},
        title = "{Understanding the morphological imprints of current and past star formation in galaxies}",
         year = 2025,
       adsurl = {https://scixplorer.org/abs/2025AAS...24512006I}
}
"""

FACE_BIB = """@INPROCEEDINGS{2005avss.conf...53C,
       author = {{Cooray}, S. and {O'Connor}, N.},
        title = "{A hybrid technique for face detection in color images}",
         year = 2005,
          doi = {10.1109/AVSS.2005.1577276},
       adsurl = {https://scixplorer.org/abs/2005avss.conf...53C}
}
"""

PUBLISHED_UPGRADE_BIB = """@ARTICLE{2026PASJ...78.1731T,
       author = {{Takeuchi}, Tsutomu T. and {Cooray}, Suchetha},
        title = "{Estimating galaxy star formation rates from Murchison Widefield Array radio continuum emission}",
      journal = {\\pasj},
         year = 2026,
        month = oct,
       eprint = {2204.00831},
          doi = {10.1093/pasj/psag096},
       adsurl = {https://scixplorer.org/abs/2026PASJ...78.1731T}
}
"""

PREPRINT_ON_SITE = BIB_HEADER + """@ARTICLE{2022arXiv220400831T,
       author = {{Takeuchi}, Tsutomu T. and {Cooray}, Suchetha},
        title = "{*Estimating galaxy star formation rates from Murchison Widefield Array radio continuum emission}",
      journal = {arXiv e-prints},
         year = 2022,
        month = apr,
       eprint = {2204.00831},
          doi = {10.48550/arXiv.2204.00831},
       adsurl = {https://ui.adsabs.harvard.edu/abs/2022arXiv220400831T}
}
"""


def doc(bibcode, **kwargs):
    record = {
        "bibcode": bibcode,
        "doctype": "article",
        "bibstem": [bibcode[4:9].rstrip(".")],
        "pubdate": "2026-12-00",
        "title": ["Example"],
        "identifier": [],
        "doi": [],
    }
    record.update(kwargs)
    return record


class SyncAdsPublicationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sync = load_sync()

    def plan(self, bib, news, docs, bibtex, dates=None):
        return self.sync.plan_sync(
            bib,
            news,
            docs,
            bibtex,
            dates=dates or {},
        )

    def test_adds_missing_preprint_and_news_with_arxiv_date(self):
        result = self.plan(
            EXISTING_BIB,
            EXISTING_NEWS,
            [
                doc(
                    "2026arXiv261209353B",
                    doctype="eprint",
                    bibstem=["arXiv"],
                    pubdate="2026-12-00",
                    title=["Introducing Diffsky: A Differentiable Model of the Galaxy-Halo Connection"],
                    identifier=["arXiv:2612.09353"],
                )
            ],
            {"2026arXiv261209353B": DIFFSKY_BIB},
            dates={"2026arXiv261209353B": "2026/12/06"},
        )
        self.assertIn("2026arXiv261209353B", result.bib_text)
        self.assertIn("https://ui.adsabs.harvard.edu/abs/2026arXiv261209353B", result.bib_text)
        self.assertIn("doi = {10.48550/arXiv.2612.09353}", result.bib_text)
        self.assertNotRegex(result.bib_text, r"\n,\n")
        self.assertRegex(result.bib_text, r"adsnote = \{Provided by the SAO/NASA Astrophysics Data System\},?\n\s+doi = \{10.48550/arXiv.2612.09353\}")
        self.assertNotIn("*Introducing Diffsky", result.bib_text)
        self.assertIn(
            '- **2026/12/06** New arXiv preprint: "_Introducing Diffsky: A Differentiable Model of the Galaxy-Halo Connection_" [arxiv:2612.09353](https://arxiv.org/abs/2612.09353)',
            result.news_text,
        )
        self.assertLess(
            result.news_text.index("2026/12/06"),
            result.news_text.index("2026/11/13"),
        )

    def test_adds_published_paper_with_publication_date_and_full_author_name(self):
        result = self.plan(
            EXISTING_BIB,
            EXISTING_NEWS,
            [
                doc(
                    "2023JAVSO..51..111M",
                    bibstem=["JAVSO"],
                    pubdate="2023-06-00",
                    title=["Photometric Observations and Period Analysis of an SU UMa-type Dwarf Nova, MASTER OT J004527.52+503213.8"],
                    identifier=["arXiv:2303.14558"],
                    doi=["10.48550/arXiv.2303.14558"],
                )
            ],
            {"2023JAVSO..51..111M": JAAVSO_BIB},
            dates={"2023JAVSO..51..111M": "2023/06/15"},
        )
        self.assertIn("{Cooray}, Suchetha", result.bib_text)
        self.assertNotIn("{Cooray}, S.", result.bib_text)
        self.assertNotIn("*Photometric Observations", result.bib_text)
        self.assertIn(
            '- **2023/06/15** New paper: "_Photometric Observations and Period Analysis of an SU UMa-type Dwarf Nova, MASTER OT J004527.52+503213.8_", published in JAAVSO. [arxiv:2303.14558](https://arxiv.org/abs/2303.14558)',
            result.news_text,
        )

    def test_stars_new_first_or_second_author_titles(self):
        result = self.plan(
            EXISTING_BIB,
            EXISTING_NEWS,
            [doc("2027MNRAS.1.1C", bibstem=["MNRAS"], pubdate="2027-01-02", doi=["10.1093/mnras/example"])],
            {"2027MNRAS.1.1C": FIRST_AUTHOR_BIB},
            dates={"2027MNRAS.1.1C": "2027/01/02"},
        )
        self.assertIn('title = "{*A lead paper}"', result.bib_text)

    def test_skips_aas_abstracts_and_excluded_records(self):
        result = self.plan(
            EXISTING_BIB.replace(
                """@INPROCEEDINGS{2025AAS...24512006I,
       author = {{Iyer}, Kartheik and {Cooray}, Suchetha},
        title = "{Understanding the morphological imprints of current and past star formation in galaxies}",
    booktitle = {American Astronomical Society Meeting Abstracts \\#245},
         year = 2025,
        month = jan,
       adsurl = {https://ui.adsabs.harvard.edu/abs/2025AAS...24512006I}
}

""",
                "",
            ),
            EXISTING_NEWS,
            [
                doc("2025AAS...24512006I", doctype="abstract", bibstem=["AAS"], pubdate="2025-01-00"),
                doc("2005avss.conf...53C", doctype="inproceedings", bibstem=["avss"], pubdate="2005-01-00"),
            ],
            {
                "2025AAS...24512006I": AAS_BIB,
                "2005avss.conf...53C": FACE_BIB,
            },
        )
        self.assertNotIn("2025AAS...24512006I", result.bib_text)
        self.assertNotIn("2005avss.conf...53C", result.bib_text)
        self.assertEqual(result.added, [])

    def test_removes_aas_abstract_already_on_the_site(self):
        result = self.plan(EXISTING_BIB, EXISTING_NEWS, [], {})
        self.assertNotIn("2025AAS...24512006I", result.bib_text)
        self.assertIn("2025MNRAS.543..934U", result.bib_text)
        self.assertIn("*ReplicationBench", result.bib_text)

    def test_does_not_rewrite_papers_already_in_the_bibliography(self):
        result = self.plan(
            EXISTING_BIB,
            EXISTING_NEWS,
            [doc("2025MNRAS.543..934U", bibstem=["MNRAS"], identifier=["arXiv:2505.06815"], doi=["10.1093/mnras/staf1453"])],
            {"2025MNRAS.543..934U": FIRST_AUTHOR_BIB.replace("2027MNRAS.1.1C", "2025MNRAS.543..934U")},
        )
        self.assertIn("*Insights into the dependence of galaxy properties", result.bib_text)
        self.assertNotIn("A lead paper", result.bib_text)
        self.assertEqual(result.added, [])

    def test_upgrades_a_preprint_when_the_journal_version_appears(self):
        result = self.plan(
            PREPRINT_ON_SITE,
            EXISTING_NEWS,
            [
                doc(
                    "2026PASJ...78.1731T",
                    bibstem=["PASJ"],
                    pubdate="2026-10-01",
                    title=["Estimating galaxy star formation rates from Murchison Widefield Array radio continuum emission"],
                    identifier=["arXiv:2204.00831"],
                    doi=["10.1093/pasj/psag096"],
                )
            ],
            {"2026PASJ...78.1731T": PUBLISHED_UPGRADE_BIB},
            dates={"2026PASJ...78.1731T": "2026/08/13"},
        )
        self.assertIn("2026PASJ...78.1731T", result.bib_text)
        self.assertNotIn("2022arXiv220400831T", result.bib_text)
        self.assertIn("*Estimating galaxy star formation rates", result.bib_text)
        self.assertEqual(result.bib_text.count("2204.00831"), 1)
        self.assertIn("published in PASJ", result.news_text)

    def test_skips_the_excluded_nature_communications_record(self):
        result = self.plan(
            EXISTING_BIB,
            EXISTING_NEWS,
            [doc("2024NatCo..15..924S", bibstem=["NatCo"], doi=["10.1038/s41467-024-00000-0"])],
            {"2024NatCo..15..924S": FIRST_AUTHOR_BIB.replace("2027MNRAS.1.1C", "2024NatCo..15..924S")},
        )
        self.assertNotIn("2024NatCo..15..924S", result.bib_text)
        self.assertEqual(result.added, [])

    def test_monthless_ads_date_does_not_become_month_zero(self):
        self.assertEqual(
            self.sync.fallback_date("@ARTICLE{x,\n year = 2023\n}\n", {"pubdate": "2023-00-00"}),
            "2023/01/01",
        )

    def test_upgrade_second_run_changes_nothing(self):
        docs = [
            doc(
                "2026PASJ...78.1731T",
                bibstem=["PASJ"],
                pubdate="2026-10-01",
                title=["Estimating galaxy star formation rates from Murchison Widefield Array radio continuum emission"],
                identifier=["arXiv:2204.00831"],
                doi=["10.1093/pasj/psag096"],
            )
        ]
        first = self.plan(
            PREPRINT_ON_SITE,
            EXISTING_NEWS,
            docs,
            {"2026PASJ...78.1731T": PUBLISHED_UPGRADE_BIB},
            dates={"2026PASJ...78.1731T": "2026/08/13"},
        )
        second = self.plan(first.bib_text, first.news_text, docs, {"2026PASJ...78.1731T": PUBLISHED_UPGRADE_BIB})
        self.assertEqual(second.upgraded, [])
        self.assertEqual(second.news_text.count("published in PASJ"), 1)

    def test_second_run_changes_nothing(self):
        first = self.plan(
            EXISTING_BIB,
            EXISTING_NEWS,
            [
                doc(
                    "2026arXiv261209353B",
                    doctype="eprint",
                    bibstem=["arXiv"],
                    title=["Introducing Diffsky: A Differentiable Model of the Galaxy-Halo Connection"],
                    identifier=["arXiv:2612.09353"],
                )
            ],
            {"2026arXiv261209353B": DIFFSKY_BIB},
            dates={"2026arXiv261209353B": "2026/12/06"},
        )
        second = self.plan(
            first.bib_text,
            first.news_text,
            [
                doc(
                    "2026arXiv261209353B",
                    doctype="eprint",
                    bibstem=["arXiv"],
                    title=["Introducing Diffsky: A Differentiable Model of the Galaxy-Halo Connection"],
                    identifier=["arXiv:2612.09353"],
                )
            ],
            {"2026arXiv261209353B": DIFFSKY_BIB},
            dates={"2026arXiv261209353B": "2026/12/06"},
        )
        self.assertEqual(second.bib_text, first.bib_text)
        self.assertEqual(second.news_text, first.news_text)
        self.assertEqual(second.added, [])


if __name__ == "__main__":
    unittest.main()
