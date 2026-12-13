"""独立历算知识测评命令。"""
import argparse
from pathlib import Path

from astrobench import archive
from astrobench.files import compact
from knowledge import compile_bank, score, baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True,dest="op")
    sub.add_parser("build")
    exp=sub.add_parser("export")
    exp.add_argument("--split",choices=["dev","test","holdout"])
    exp.add_argument("--out",type=Path,required=True)
    exp.add_argument("--seed",type=int,required=True)
    for name in ("baseline","score"):
        p=sub.add_parser(name)
        p.add_argument("--questions",type=Path,default=compile_bank.QUESTIONS)
        p.add_argument("--run",type=Path,required=True)
        p.add_argument("--parent",type=Path)
        if name=="score":
            p.add_argument("--answers",type=Path,required=True)
            p.add_argument("--raw-dir",type=Path)
        else:
            p.add_argument("--method",choices=["rules","random","first","abstain"],default="rules")
    a=parser.parse_args()
    if a.op=="build":
        print(compact(compile_bank.build()))
    elif a.op=="export":
        archive.inside_project(a.out)
        print(compile_bank.export(a.out,a.seed,a.split))
    else:
        if a.op=="score":
            result=archive.ingest(a.run,a.questions,a.answers,"knowledge",score.evaluate,a.raw_dir,a.parent)
        else:
            result=archive.execute(a.run,a.questions,"knowledge",baseline.predict,a.method,score.evaluate,a.parent)
        for row in result["partitions"]:
            print(row["split"],compact(row["summary"]))


if __name__=="__main__":
    main()
