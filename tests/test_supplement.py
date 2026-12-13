"""小型技术夹具。与真实观测数据无关。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from astrobench import archive, score
from astrobench.files import WORK, records, file_hash
from astrobench.jpcalendar import julian_number, julian_date
from astrobench.packed import pack_rows
from astrobench.strict import rows


class Supplement(unittest.TestCase):
    def test_julian_calendar(self):
        self.assertEqual(julian_number("1582-10-04"),2299160)
        self.assertEqual(julian_date(julian_number("1300-02-29")),"1300-02-29")
        for bad in ("100-01-01","1201-02-29","1200-02-30","1200-00-30",True):
            self.assertRaises(ValueError,julian_number,bad)

    def test_day_score(self):
        q=dict(id="x",input=dict(year=1004))
        key=dict(id="x",track="koyomi",group="f",family="fixture",split="history",
                 stratum="other",reference=dict(date="1004-03-01"))
        res=score.mark(q,key,dict(id="x",date="1004-02-29"))
        self.assertEqual((res["signed_days"],res["score"]),(-1,0))
        self.assertEqual(score.describe([res],False)["hit_by_days"]["1"],1)
        for inp in (dict(id="x",date="1003-03-01"),dict(id="x",date="1004-03-01",why="")):
            self.assertEqual(score.mark(q,key,inp)["status"],"invalid")

    def test_sites(self):
        q=dict(id="x",input=dict(date="2001-04-05"))
        key=dict(id="x",track="asteroid",family="f",split="holdout",group="g",stratum="t",
                 reference=dict(seen_sites=["B"]),evidence=dict(star_ref=dict(catalog="c")),
                 codes={s:dict(site_block=s,observer_block="o") for s in ["A","B"]})
        for bad in (["B","B"],["C"],[True],"B"):
            self.assertEqual(score.mark(q,key,dict(id="x",seen_sites=bad))["status"],"invalid")
        self.assertEqual(score.mark(q,key,dict(id="x",seen_sites=["B"]))["score"],1)
        self.assertEqual(score.mark(q,key,dict(id="x",abstain=True))["utility"],0)

    @patch.object(archive,"grading_identity",return_value={"version":"fixture"})
    def test_gzip_retry(self,_):
        WORK.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            d=Path(tmp)
            q,a,subset=[d/(s+".jsonl.gz") for s in ("q","a","subset")]
            pack_rows(q,[{"id":"q1"},{"id":"q2"}])
            pack_rows(a,[{"id":"q1","seen":True}])
            def grade(paper,answers,path):
                yes=rows(answers,rows(paper))
                pack_rows(path/"by_item.jsonl.gz",[
                    dict(id=i,status="answered" if i in yes else "missing") for i in rows(paper)])
            archive.ingest(d/"run",q,a,"koyomi",grade)
            self.assertEqual(file_hash(a),file_hash(d/"run"/"answers.jsonl.gz"))
            self.assertEqual(archive.selection(d/"run",subset),1)
            self.assertEqual(list(records(subset)),[{"id":"q2"}])
            pack_rows(a,[{"id":"q2","seen":False}])
            archive.ingest(d/"retry",subset,a,"koyomi",grade,parent=d/"run")
            self.assertEqual(archive.verify_attempt(d/"retry")["attempt"],"retry")
