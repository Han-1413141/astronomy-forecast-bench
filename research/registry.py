"""逐件登记原始材料及其版本。收录规则见 registry.psv，未核实的探测响应不入目录。"""
from collections import Counter
from datetime import datetime,timezone,timedelta
import argparse
import hashlib
import shutil
from pathlib import Path
from zipfile import ZipFile

from astrobench.files import ROOT,WORK,RAW,FACTS,records,jsonl,read,put,compact,file_hash,digest

EVIDENCE=ROOT/"evidence"
REGISTER=EVIDENCE/"sources.jsonl"
ZONE=timezone(timedelta(hours=8))


def stream_hash(stream):
    return hashlib.file_digest(stream,"sha256").hexdigest()


def table_hash(path):
    """CDS 服务器的请求 ID、时间戳常变。另保留忽略 # 注释和空行的结果指纹。"""
    h=hashlib.sha256()
    with path.open("rb") as fp:
        for data in fp:
            if data.startswith(b"#") or not data.strip(): continue
            h.update(data.rstrip(b"\r\n")+b"\n")
    return h.hexdigest()


def timestamp(file):
    return datetime.fromtimestamp(file.stat().st_mtime,timezone.utc).isoformat()


def describe_file(item,local=None):
    location=item["file"]
    local=local or WORK/location
    if local.stat().st_size<1: raise ValueError("零长度原件 "+str(local))
    sha=file_hash(local)
    if item.get("sha256",sha)!=sha:
        raise ValueError("版本或上游摘要不符 "+location)
    item.update(sha256=sha,bytes=local.stat().st_size)
    if not item.get("accessed"):
        item.update(accessed=timestamp(local),time_source="original_download_mtime")
    item["accessed_shanghai"]=datetime.fromisoformat(item["accessed"]).astimezone(ZONE).date().isoformat()
    if ".tsv" in location and "vizier" in item["url"].lower():
        item["table_sha256"]=table_hash(local)
    if not item["url"].startswith("https://"):
        raise ValueError("非预期协议 "+item["url"])
    if (RAW/location).is_file():
        assert file_hash(RAW/location)==sha,location
        item["archive"]="evidence/archive/"+location
    return item


def source_cards():
    for line in (ROOT/"research/registry.psv").read_text(encoding="utf8").splitlines():
        if not line or line.startswith("#"):continue
        family,work,rights,files=line.split("|")
        for name in files.split():yield family,work,rights,name
    for path in sorted((WORK/"epw").glob("*/*.json")):
        yield "EPW","AAVSO / Exoplanet Watch，原始 BJD_TDB 光变数据，文件名含观测号",(
             "只作本地核对。遵守项目发表署名和致谢条件，勿转发原件"),path.relative_to(WORK).as_posix()
    if (FACTS/"asteroid.jsonl").is_file():
        for n in range(1997,2023):
            name=f"eura{n%100:02d}.html"
            if (WORK/name).exists():
                yield "Euraster","Frappa, E. — Euraster (2023)，"+str(n)+" 年报告，日期锚点",(
                    "原作者和观测者权利，仅保留单次事实及网页定位"),name
        for path in sorted((WORK/"aststar/data").glob("*.tsv")):
            yield "Astrometry","CDS VizieR 原始星表条目，完整检索参数见 url",(
                "CDS 合同及原星表权利，取回核对"),path.relative_to(WORK).as_posix()


def assets():
    trace={}
    for r in records(WORK/"requests.jsonl"):
        if r.get("sha256") and not r.get("error"):
            trace[r["file"]]=r
    for family,work,rights,name in source_cards():
        url=(WORK/(name+".url")).read_text(encoding="utf8").strip()
        rec=dict(family=family,work=work,rights=rights,file=name,url=url)
        prev=trace.get(name)
        if prev and prev.get("url")==url:
            rec.update(accessed=prev["accessed"],sha256=prev["sha256"],time_source="request_log")
        yield describe_file(rec)
    for row in read(WORK/"astronomy.json")["urls"]:
        if row["filename"].endswith(".whl"):
            name="vendor/"+row["filename"]
            yield describe_file(dict(family="Engine",work="Astronomy Engine 2.1.19, Don Cross",
                file=name,archive=name,url=row["url"],sha256=row["digests"]["sha256"],
                rights="MIT，包中含许可原文"),ROOT/name)
    for category,label,work,rights in [
        ("icop","ICOP","IAC 实际观测档案，单月一页","IAC 保留版权，网页仅供本地复核"),
        ("usno","USNO","USNO 日食历表 API 年表与观测站请求",
         "美国政府的公开计算结果，仅归档 JSON。保留来源与时间"),
        ("horizons","JPL","NASA/JPL Horizons，地面站日月视位置，独立回算",
         "SSD FAQ 说明数据属公有领域。保留来源和查询参数")]:
        for r in records(EVIDENCE/f"{category}_requests.jsonl"):
            member=r["file"]
            name=member if category=="horizons" else f"{category}/{member}"
            rec=dict(family=label,work=work,rights=rights,file=name,sha256=r["sha256"],url=r["url"],
                    status=r.get("status",200),accessed=r["accessed"],time_source="request_log")
            if category!="icop":
                rec.update(archive="evidence/archive/"+category+".zip",member=member)
            if r.get("numerical_sha256"):
                rec["numerical_sha256"]=r["numerical_sha256"]
            yield describe_file(rec)


def register():
    # 全部来源通过后才更换目录。对同路径旧快照报错，避免静默改写。
    frozen={r["file"]:r["sha256"] for r in records(REGISTER)} if REGISTER.exists() else {}
    manifest={}
    for rec in assets():
        key=rec["file"]
        if key in manifest: raise ValueError("重复原件 "+key)
        if key in frozen and rec["sha256"]!=frozen[key]:
            raise ValueError("原件发生变化，请登记新版本 "+key)
        manifest[key]=rec
    if frozen.keys()-manifest.keys():
        raise ValueError("已登记原件缺少 "+str(frozen.keys()-manifest.keys()))
    tmp=REGISTER.with_suffix(".partial")
    jsonl(tmp,(manifest[k]for k in sorted(manifest)))
    tmp.replace(REGISTER)
    summary=dict(assets=len(manifest),archived=sum(bool(x.get("archive"))for x in manifest.values()),
                 by_family=Counter(x["family"] for x in manifest.values()),sha256=file_hash(REGISTER))
    put(EVIDENCE/"registry_counts.json",summary)
    print("已登记",summary["assets"],"件，其中归档",summary["archived"],"件")


def catalogue(suite):
    if suite=="core":
        yield from records(REGISTER)
    elif suite=="knowledge":
        known=set()
        for r in read(ROOT/"knowledge/private/sources.json").values():
            if r["file"] in known:
                continue
            known.add(r["file"])
            yield dict(family=r["family"], file=r["file"], work=r["title"], url=r["url"],
                       rights=r["license"], accessed=r["accessed"], sha256=r["sha256"])
    elif suite in ("asteroid", "satellites", "binary", "kepler_eb", "koyomi"):
        yield from records(ROOT/suite/"private"/"sources.jsonl.gz")
    else:
        raise ValueError("未登记的题库")


def chosen(family=None, scope=None, suite="core"):
    for rec in catalogue(suite):
        if family and rec["family"]!=family:continue
        if scope=="archive" and not rec.get("archive"):continue
        if scope=="retrieve" and rec.get("archive"):continue
        yield rec


def verify(family=None,scope="all",suite="core"):
    """归档从项目归档逐件哈希，私有件由 .work 取值。不会接入网络。"""
    total=0
    seen=Counter()
    handles={}
    errors=[]
    try:
        for rec in chosen(family,scope,suite):
            name=rec["file"]
            total+=1
            try:
                if rec.get("member"):
                    path=ROOT/rec["archive"]
                    if path not in handles:handles[path]=ZipFile(path)
                    with handles[path].open(rec["member"]) as f:
                        sha=stream_hash(f)
                else:
                    path=ROOT/rec["archive"] if "archive" in rec else WORK/name
                    sha=file_hash(path)
                if sha!=rec["sha256"]: errors.append(name)
                else: seen[rec["family"]]+=1
            except (OSError,KeyError,ValueError) as exc:
                errors.append(name+" "+str(exc)[:80])
    finally:
        for handle in handles.values():handle.close()
    if total==0: raise ValueError("所选范围没有登记件")
    print("核对件数",total,"匹配",sum(seen.values()),"不符",len(errors))
    if errors:raise ValueError(str(errors[:20]))


def restore_request_logs(families):
    """复用已登记的逐件请求记录，补齐 .work 下重建原始事实所需的索引。"""
    from astrobench.storage import atomic_text
    for family in sorted(families.intersection({"ICOP","USNO"})):
        category=family.lower()
        original=EVIDENCE/f"{category}_requests.jsonl"
        folder=WORK/category
        dest=folder/"log.jsonl"
        if dest.exists():
            # 不改写含补取和重试轨迹的已有日志。
            if dest.stat().st_size==0:
                raise ValueError("已有请求索引为空，请核对 "+str(dest))
            continue
        if not all((folder/r["file"]).is_file() for r in records(original)):
            continue
        with atomic_text(dest) as output:
            with original.open(encoding="utf8") as source:
                shutil.copyfileobj(source,output,65536)


def restore(family=None,scope="all",suite="core"):
    """补齐研究目录。只补缺；变化的网页或响应一律不覆盖既有依据。"""
    from research.acquire import fetch
    import requests
    import time
    stats=Counter()
    restored_families=set()
    for rec in chosen(family,scope,suite):
        restored_families.add(rec["family"])
        name=rec["file"]
        dest=(ROOT/name if name.startswith("vendor/") else WORK/name).resolve()
        if not (dest.is_relative_to(WORK.resolve()) or (name.startswith("vendor/") and dest.is_relative_to(ROOT/"vendor"))):
            raise ValueError("取回目标超出研究目录")
        if dest.exists():
            stats["matched" if file_hash(dest)==rec["sha256"] else "local_conflict"]+=1
            continue
        if rec.get("archive") and not name.startswith("vendor/"):
            dest.parent.mkdir(exist_ok=True,parents=True)
            tmp=dest.with_suffix(dest.suffix+".restore")
            if rec.get("member"):
                with ZipFile(ROOT/rec["archive"])as z, z.open(rec["member"])as f,tmp.open("wb")as out:
                    shutil.copyfileobj(f,out,65536)
            else:
                shutil.copyfile(ROOT/rec["archive"],tmp)
            if file_hash(tmp)!=rec["sha256"]:raise ValueError(name+" 归档摘要不一致")
            tmp.replace(dest)
            dest.with_name(dest.name+".url").write_text(rec["url"],encoding="utf8")
            stats["from_archive"]+=1
            continue
        path=WORK/name
        with requests.Session() as session:
            status=fetch(rec["url"],path,session,expected=rec["sha256"],
                         accept_negative=rec.get("status")==400,read_timeout=180)
        state="retrieved"
        if status.get("error"):
            partial=path.with_name(path.name+".part")
            state="unavailable_or_changed"
            if rec.get("table_sha256") and partial.is_file() and table_hash(partial)==rec["table_sha256"]:
                state="table_same_bytes_differ"
            print(state,name,flush=True)
        elif name.startswith("vendor/"):
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(path,dest)
        stats[state]+=1
        time.sleep(.65)
        if status.get("status")==429:break
    if not stats:raise ValueError("所选范围没有登记件")
    if suite=="core" and not stats["local_conflict"]:
        restore_request_logs(restored_families)
    print(compact(stats))
    if any(stats[k]for k in ["unavailable_or_changed","local_conflict","table_same_bytes_differ"]):
        raise SystemExit(2)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=["register","verify","restore"])
    parser.add_argument("--family")
    parser.add_argument("--suite",default="core",choices=["core","knowledge","asteroid","satellites","binary","kepler_eb","koyomi"])
    parser.add_argument("--scope",choices=["all","archive","retrieve"],default="all")
    args=parser.parse_args()
    if args.operation=="register":
        if args.suite!="core":
            parser.error("扩展卷的来源表由其专用建卷模块登记")
        register()
    else:
        (verify if args.operation=="verify" else restore)(args.family,args.scope,args.suite)

if __name__=="__main__":
    main()
