"""检查已封存试次，按指定状态从首试生成补测卷。"""
from pathlib import Path
import argparse
from astrobench.archive import selection,verify_attempt
from astrobench.files import compact


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--retry-out",type=Path)
    parser.add_argument("--states",nargs="+",default=["missing","invalid"],
                        choices=["all","missing","invalid","abstained","answered"])
    args=parser.parse_args()
    if args.retry_out:
        print(selection(args.directory,args.retry_out,args.states))
    else:
        meta=verify_attempt(args.directory)
        print(compact({k:meta.get(k) for k in ("attempt","suite","status","method","start","finish","grading")}))

if __name__=="__main__":
    main()
