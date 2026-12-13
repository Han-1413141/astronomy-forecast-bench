"""虚构的极小测试夹具。所有数据都只在内存或项目内临时目录出现。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from astrobench import archive, forms, score, strict
from astrobench.files import WORK, jsonl, read, records
from knowledge.score import grade


def dummy(track, ref, **extra):
    return dict(id="example",track=track,reference=ref,evidence={},split="fixture",family="fiction",
                stratum="testing",group="dummy",**extra)


class StrictProtocol(unittest.TestCase):
    def setUp(self):
        WORK.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def test_parse(self):
        for text in ('[]', '{"id":null}', '{"id":"a","id":"b"}',
                     '{"id":"a","x":{"z":1,"z":2}}',
                     '{"id":"a","x":1e9999}', '{"id":"a","x":NaN}', '{"id":"a","x":Infinity}'):
            with self.subTest(text=text),self.assertRaises(ValueError):
                strict.parse_line(text)
        self.assertFalse(strict.number(True))
        self.assertFalse(strict.number(10**3000))

    def test_duplicate_unknown_blank(self):
        path=self.root/"test.jsonl"
        for data in ([{"id":"a"},{"id":"a"}],[{"id":"b"}]):
            jsonl(path,data)
            with self.assertRaises(strict.FormatError):
                strict.rows(path,{"a"})
        path.write_bytes(b"\n")
        with self.assertRaises(strict.FormatError):
            strict.rows(path)

    def test_crescent_and_nonresponse(self):
        q={"id":"example","input":{"latitude":45,"longitude":0}}
        key=dummy("crescent",{"seen":False})
        def mark(a):
            return score.mark(q,key,None if a is None else {"id":"example",**a})
        self.assertEqual(mark({"seen":False})["score"],1)
        self.assertEqual(mark({"seen":True})["score"],0)
        for a in [{"seen":0},{"seen":"false"},{"seen":False,"other":1},{"seen":False,"abstain":True}]:
            self.assertEqual(mark(a)["status"],"invalid")
        self.assertEqual(mark(None)["status"],"missing")
        self.assertEqual(mark(None)["utility"],-1)
        self.assertEqual(mark({"abstain":True})["utility"],0)
        self.assertEqual(mark({"abstain":1})["status"],"invalid")

    def test_days_boundary(self):
        q={"id":"example","cutoff":11,"input":{"cutoff":11,"origin_bjd":2450000}}
        k=dummy("transit",{"mid":12},tolerance_minutes=10)
        for value, status,hit in [(11,"invalid",0),(True,"invalid",0),("12","invalid",0),
                                   (12.00694444444,"answered",1),(12.00694444445,"answered",0)]:
            row=score.mark(q,k,{"id":"example","mid":value})
            self.assertEqual((row["status"],row["exact"]),(status,hit))

    def test_seconds_boundary(self):
        q={"id":"example","input":{"day":"2010-01-02","lat":0,"lon":0,"front":1,"back":2}}
        for kind in ("occultation","mutual"):
            k=dummy(kind,{"utc":"2010-01-02T00:00:01Z"},tolerance_s=60)
            for value, status,hit in [("2010-01-02T00:01:01Z","answered",1),
                    ("2010-01-02T00:01:01.001Z","answered",0),
                    ("2010-01-01T23:59:59Z","invalid",0),("2010-01-02T00:00:01","invalid",0),
                    ("2010-02-31T00:00:01Z","invalid",0),("2010-01-02T24:00:00Z","invalid",0)]:
                row=score.mark(q,k,{"id":"example","utc":value})
                self.assertEqual((row["status"],row["exact"]),(status,hit))

    def test_station_set(self):
        q={"id":"example","input":{}}
        k=dummy("chronicle",{"total":["x"]},codes={"x":"1","y":"2"})
        for selected, valid, score_value in [(["x"],True,1),(["y"],True,0),([],True,0),
                                               (["x","x"],False,0),(["z"],False,0),("x",False,0)]:
            r=score.mark(q,k,{"id":"example","total":selected})
            self.assertEqual((r["status"]=="answered",r["score"]),(valid,score_value))

    def test_f1_and_empty(self):
        t="2020-04-21T10:00:00"
        q={"id":"example","input":{"date":"2020-04-21"}}
        k=dummy("eclipse",{"maxima":{"x":t}},codes={"x":"1","y":"2"},tolerance_s=120)
        for maxima, target in [({"x":t},1),({"x":t,"y":t},2/3),({"y":t},0),({},0),
                               ({"x":"2020-04-21T10:02:00"},1),({"x":"2020-04-21T10:02:01"},0)]:
            row=score.mark(q,k,{"id":"example","maxima":maxima})
            self.assertEqual(row["score"],target)
        k["reference"]["maxima"]={}
        self.assertEqual(score.mark(q,k,{"id":"example","maxima":{}})["score"],1)
        self.assertEqual(score.mark(q,k,{"id":"example","maxima":{"unlisted":t}})["status"],"invalid")

    def test_knowledge(self):
        q={"id":"example","absolute_tolerance":0.05}
        def check(fmt,truth,value):
            key=dict(id="example",format=fmt,reference=truth,level="a",skill="b",split="x",family="y",group="z")
            return grade(q,key,{"id":"example","answer":value})
        self.assertEqual(check("vector",[1,2],[1.05,2])["score"],1)
        self.assertEqual(check("vector",[1,2],[1.05,2.051])["score"],0)
        self.assertEqual(check("vector",[1,2],[1])["status"],"invalid")
        self.assertEqual(check("number",1,True)["status"],"invalid")
        self.assertEqual(check("text",["ABC","甲"]," ａｂｃ ")["score"],1)
        self.assertEqual(check("choice","A","A or B")["status"],"invalid")

    def test_cross_suite_and_unknown(self):
        p=self.root/"p"
        a=self.root/"a"
        jsonl(a,[])
        for rows in [[],[{"id":"fake","task":"mutual"}],
                     [{"id":"fake","task":"eclipse"},{"id":"other","task":"chronicle"}]]:
            jsonl(p,rows)
            with self.assertRaises(strict.FormatError):
                score.evaluate(p,a,self.root)

    def test_order(self):
        items=[{"id":str(i)} for i in range(30)]
        self.assertEqual(forms.order(items,4),forms.order(reversed(items),4))
        self.assertNotEqual(forms.order(items,4),forms.order(items,5))

    def test_attempt_and_retry(self):
        prompts=self.root/"q.jsonl"
        answers=self.root/"a.jsonl"
        log=self.root/"tools"
        log.mkdir()
        (log/"data.bin").write_bytes(b"\x00\x1f\xff")
        jsonl(prompts,[{"id":"x"},{"id":"y"}])
        jsonl(answers,[{"id":"x","seen":True}])
        def example_grade(q,a,d):
            jsonl(d/"by_item.jsonl",[{"id":"x","status":"answered"},{"id":"y","status":"missing"}])
            return {}
        first=self.root/"first"
        child=self.root/"second"
        subset=self.root/"subset.jsonl"
        archive.ingest(first,prompts,answers,"observations",example_grade,log)
        self.assertEqual((first/"raw/data.bin").read_bytes(),b"\x00\x1f\xff")
        self.assertEqual(archive.selection(first,subset),1)
        self.assertEqual(list(records(subset)),[{"id":"y"}])
        self.assertRaises(ValueError,archive.inside_project,first/"forbidden")
        self.assertRaises(FileExistsError,archive.begin,first,prompts,"observations","bad")
        with patch.object(archive,"grading_identity",return_value={"version":"alien"}):
            self.assertRaises(ValueError,archive.begin,child,subset,"observations","m",first)
        archive.ingest(child,subset,answers,"observations",example_grade,parent=first)
        self.assertEqual(archive.verify_attempt(child)["attempt"],"retry")
        self.assertRaises(ValueError,archive.begin,self.root/"another",subset,"observations","m",child)
        jsonl(subset,[{"id":"y","extra":False}])
        self.assertRaises(ValueError,archive.begin,self.root/"more",subset,"observations","m",first)
        (first/"extra").write_bytes(b"x")
        self.assertRaises(ValueError,archive.verify_attempt,first)

    def test_failed_attempt(self):
        p=self.root/"q"
        a=self.root/"a"
        d=self.root/"failed"
        jsonl(p,[{"id":"unknown"}])
        a.write_bytes(b'{"id":"oops","id":"other"}')
        with self.assertRaises(strict.FormatError):
            archive.ingest(d,p,a,"observations",score.evaluate)
        self.assertEqual((d/"answers.jsonl").read_bytes(),a.read_bytes())
        self.assertEqual(archive.verify_attempt(d)["status"],"failed")
