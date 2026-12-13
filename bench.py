"""天象实测和独立历表参照的离线命令行。"""
import argparse
from pathlib import Path
from astrobench.files import PUBLIC, compact, records
from astrobench import archive, forms, score, baseline
from astrobench.extensions import PARTITIONS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="op", required=True)
    subs.add_parser("build")
    generate = subs.add_parser("export")
    generate.add_argument("--track", choices=["crescent", "transit", "occultation", "mutual", "eclipse", "chronicle", *PARTITIONS])
    generate.add_argument("--split", choices=["dev", "test", "holdout", "reference", "history"])
    generate.add_argument("--seed", type=int, required=True)
    generate.add_argument("--out", type=Path, required=True)
    for name in ("baseline", "score"):
        command = subs.add_parser(name)
        command.add_argument("--questions", type=Path, default=PUBLIC / "questions.jsonl")
        command.add_argument("--run", type=Path, required=True)
        command.add_argument("--parent", type=Path)
        if name == "score":
            command.add_argument("--answers", type=Path, required=True)
            command.add_argument("--raw-dir", type=Path)
        else:
            command.add_argument("--method", choices=["positive", "negative", "coin", "science", "network", "alternative", "abstain"],
                                 default="science")
    args = p.parse_args()
    if args.op == "build":
        print(compact(forms.build()))
    elif args.op == "export":
        archive.inside_project(args.out)
        if args.out.exists():
            raise FileExistsError(args.out)
        print(forms.export(args.out, args.seed, args.track, args.split))
    else:
        first = next(records(args.questions), {})
        suite = forms.suite_for(first)
        if args.op=="baseline" and args.method=="network" and suite!="asteroid":
            p.error("network 仅适用于小行星掩星卷")
        if args.op=="baseline" and args.method=="alternative" and suite!="satellites":
            p.error("alternative 仅适用于卫星测光扩展卷")
        if args.op == "score":
            results = archive.ingest(args.run, args.questions, args.answers, suite,
                                     score.evaluate, args.raw_dir, args.parent)
        else:
            results = archive.execute(args.run, args.questions, suite, baseline.predict,
                                      args.method, score.evaluate, args.parent)
        for part in results["partitions"]:
            s = part["summary"]
            print(part["family"], s["n"], "group", s["events"], "score", s["mean_score"],
                  "exact", s["strict_hits"], "coverage", s["coverage"])


if __name__ == "__main__":
    main()
