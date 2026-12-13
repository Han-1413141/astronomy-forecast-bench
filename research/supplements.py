"""独立实测扩展的来源登记。保护旧档案的摘要和已完成试次。"""

from collections import Counter
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import argparse

from astrobench.files import ROOT, RAW, WORK, records, read, file_hash, put
from astrobench.packed import pack_rows
from astrobench.storage import check_room
from research.registry import describe_file, stream_hash

CDS = "CDS VizieR。原星表和编目权利按各表规定。仅保留取回参数及用于判断的数值。"
EUR = "Frappa, E. – Euraster – 2023。原作者与观测者保留权利。原报告仅本地复核。"
JPL = "NASA/JPL Horizons (SSD)。公开数据，保留机构、日期和查询参数。"


def requested_files(needed):
    lookup = {}
    for row in records(WORK/"requests.jsonl"):
        key = row["file"]
        if key in needed and row.get("sha256") and not row.get("error"):
            lookup.setdefault(key, row)
    return lookup


def small_archive(name, items):
    """只归档许可明确的上游，已有归档只核对。"""
    if not items:
        return None
    final = RAW / name
    staged = final if final.exists() else final.with_name(name+".writing")
    if final != staged:
        check_room()
        with ZipFile(staged, mode="x", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(items):
                archive.write(WORK/path, arcname=path)
    with ZipFile(staged) as archive:
        if sorted(archive.namelist())!=sorted(items):
            raise ValueError("归档清单发生变化，请新建版本")
        for key in items:
            with archive.open(key) as stream:
                if stream_hash(stream)!=file_hash(WORK/key):
                    raise ValueError("原件摘要与归档不符 "+key)
    if staged!=final:
        staged.replace(final)
    return final.relative_to(ROOT).as_posix()


def asteroid():
    for path in sorted(WORK.glob("eura[0-9][0-9].html")):
        yield path, "Euraster", "Euraster 逐年报告。按事件锚点和站点顺序定位", EUR, False
    for name in ("euraster.html", "euraex.txt", "euraform.txt"):
        yield WORK/name, "Euraster", "发布范围、字段和报告格式", EUR, False
    for name in ("orbits1998.tsv","orbit1998info.html"):
        yield WORK/name, "I/245", "Batrakov & Shor (1997) 轨道要素表和编目说明", CDS, False
    for area in ("early", "data"):
        for path in sorted((WORK/"aststar"/area).glob("*.tsv")):
            if path.name.startswith("urat_"):
                continue
            if not any(line.strip() and not line.startswith("#") for line in path.read_text("utf8").splitlines()):
                continue
            yield path, "VizieR", "取回的历史星表原行及列注。表号和筛选参数在 URL 中", CDS, False
    for path in sorted((WORK/"aststar/data").glob("urat_*_ipac.csv")):
        yield path, "URAT1", "NASA/IPAC IRSA，Zacharias 等 (2015) URAT1 按原星号取回，doi:10.26131/IRSA19", (
            "IRSA/IPAC 数据服务。研究使用须致谢 IRSA 并引用 URAT1，保留取回链接。"), False
    for path in [WORK/"aststar/early/ipac4.csv",*sorted((WORK/"aststar/ucac_check").glob("*.csv"))]:
        yield path, "UCAC4", "NASA/IPAC IRSA，Zacharias 等 (2013) UCAC4，doi:10.26131/IRSA17", (
            "按 IRSA/IPAC 使用规定注明作者、数据 DOI 和档案机构。原始响应仅保留在本地。"), False
    for sub in ("epoch","orbits_check"):
        for path in sorted((WORK/sub).glob("*.json")):
            title="统一历元对照" if sub=="epoch" else "日期固定的积分精度检查"
            yield path, "JPL", "JPL Horizons 太阳中心轨道，"+title+"。不参与判分", JPL, True


def satellites():
    base=WORK/"mutual"
    rights="IMCCE/NSDC 和原始观测者的权利，署名见各观测文献，原始光度文件仅供本地核对。"
    control="原作者及预报机构保留权利，留存表行定位、极大时刻数值与取回方法。"
    for group in ("sat95","sat09","j79","u07","j21","campaign21"):
        for p in sorted((base/group).iterdir()):
            if p.is_file() and p.suffix not in (".url",".part"):
                yield p,group,"IMCCE/NSDC "+group+" 实测光度，原文件名和数据列见题目依据",rights,False
    for name in ("sat95.html","sat95readme.txt","sat95ast.html","sat95format.html","sat95obs.html",
                 "sat09.html","sat09readme.txt","sat09ast.html","sat09format.html","sat09obs.html",
                 "ura07.html","ura07ast.txt","ura07format.txt","ura07readme.txt","lc79.html",
                 "nsjmu.html","phemu21cat.html","phemu21cat_readme.txt","phemu21-explan2_e.htm",
                 "phemu21-data.html","phemu21-astrom.htm","points21.html"):
        yield base/name,"IMCCE","观测档案、站点映射及列定义",rights,False
    for name in ("sat95doi.json","sat09doi.json","ura07doi.json","j21doi.json","campaign21doi.json"):
        yield base/name,"Crossref","论文 DOI 元数据，题源细节见研究目录中的站表",(
            "保留元数据位置和哈希，摘要及第三方附加内容遵循各自权利。"),False
    yield base/"brazil2021.pdf","Catani","Catani 等，MNRAS 526，arXiv:2310.00807，表 1 至表 4",(
        "论文版权保留，本站只保留用于复核的数值引证。"),False
    for p in sorted((base/"pred").iterdir()):
        if p.is_file() and p.suffix not in (".url",".part"):
            yield p,"PriorEphemeris","IMCCE 或 NASA PDS 收录的预报目录、资料说明及预报表",control,False
    yield WORK/"USleaps.dat","USNO","TAI−UTC 记录，按每个历日换算 TT",(
        "USNO 美国政府公开的时标数据，保留来源与日期。"),True


def binary():
    base = WORK / "eb"
    sets = {
        "Prsa22": (["prior?.tsv", "early_fields.tsv"], "J/ApJS/258/16/tess-ebs 早期历元和周期", CDS),
        "Esmer25": (["ajax170-322.tsv", "selected.tsv", "c1_census.tsv", "c1_totals.tsv", "c2_totals.tsv",
                     "edge.tsv", "observed?.tsv", "supplement_C1.tsv", "gauss??.tsv"],
                    "J/AJ/170/322，A2 核对表、C1 逐食测量和 C2 旁证", CDS),
        "MAST": (["obs_batch?.json", "obs_example.json", "product1676.json", "aws_sample.xml", "s3_tess.html"],
                 "STScI MAST 标准测光产品和 NASA 开放档案地址",
                 "公开观测档案的目录和产品元数据，保留署名、访问日及版本，仅供项目本地核验。"),
        "TESS_MIT": (["ffi.csv"],"MIT 公布的实际采集时段，核查日期所在扇区",
                     "保留原文件信息与复核所需起止时间。未另行取得分发授权。"),
        "publication": (["cdoi.json","esmerdoi.json","prsa_abs.html","esmer_abs.html"],
                        "期刊 Crossref 元数据和 arXiv 版本页面", "保留题名、出版日期等事实。原摘要及网页按作者或网站条款。"),
        "SIMBAD": (["simbad_mirror.csv", "v1143_mirror.html"], "SIMBAD 星表交叉索引和同星异名", "CDS SIMBAD，保留数值与出处，原始查询不再分发。"),
        "NASA_Exoplanet_Archive": (["kepler_pos?.csv"],"cumulative 经 TAP 取回主卷 KIC 宿主位置，仅用于排重",
                     "NASA Exoplanet Archive，保留来源信息及引用，原始查询仅供本地研究。")
    }
    for family, (patterns, title, rights) in sets.items():
        for pattern in patterns:
            names = sorted(base.glob(pattern))
            if not names:
                raise ValueError("缺少来源文件 " + pattern)
            for p in names:
                yield p, family, title, rights, False


def kepler_eb():
    index = {
        "Slawson2011": (["ebs?.tsv","ebs_check.tsv","early_multiples.tsv"],"J/AJ/142/160 表 3 原历元和表 2 目标勘误"),
        "Gies2012": (["gies2012.tsv"], "J/AJ/143/137 表 1 主食历元、周期及坐标"),
        "Conroy2014": (["quick_catalog.tsv","next?.tsv","overlap.tsv","searchlate.tsv"],
                        "J/AJ/147/45 目标及表 1 逐次主食的计算时刻、实测偏差、误差和类型"),
        "Gies2015": (["gies_head.tsv","gies_final.tsv","gies_q16.tsv","gies_late.tsv","taiprimary.tsv"],
                      "J/AJ/150/178 表 1 编号核对及表 2 主食测时"),
        "Kirk2016": (["kirk.tsv","kirk_multi.tsv","kirk_other.tsv","depth.tsv"],
                     "J/AJ/151/68 编号、相位与多历元、反射变化、食深变化复核"),
        "Coughlin2014": (["false_kics.tsv"],"J/AJ/147/119 表 2 假阳性与污染源"),
    }
    for family,(patterns,title) in index.items():
        for pattern in patterns:
            paths = sorted((WORK/"keb").glob(pattern))
            if not paths:
                raise ValueError(pattern)
            for path in paths:
                yield path, family, title, CDS, False
    for name in ("timing_error.html","quarter.html","agency.html"):
        yield WORK/"keb"/name, "Kepler", "Kepler 时标勘误、观测季度及目录列定义", "MAST 与 NASA Exoplanet Archive 公开资料，保留出处，网页本地复核。",False
    yield WORK/"eb/keplerHelp.html", "Villanova", "Kepler EB 团队光变与计算时刻的列定义", "研究组原页仅供本地核对。", False
    for path in sorted((WORK/"keb").glob("*doi.json")) + sorted((WORK/"keb").glob("*_abs.html")):
        yield path, "publication", "Crossref 与 arXiv 版本核对", "原文及摘要按作者与网站条款，项目保留书目定位。",False


def register(suite, source, public_name):
    folder=ROOT/suite/"private"
    rows={}
    public=[]
    for path,family,title,license_text,allowed in source():
        name=path.relative_to(WORK).as_posix()
        if name in rows:
            raise ValueError("重复件 "+name)
        link=path.with_name(path.name+".url").read_text("utf8").strip()
        rows[name]=dict(family=family, file=name, work=title, rights=license_text, url=link)
        if allowed:
            public.append(name)
    trace=requested_files(rows)
    archive=small_archive(public_name,public)
    for name,item in rows.items():
        if name in trace:
            r=trace[name]
            if item["url"]!=r["url"]:
                raise ValueError("原件 URL 变化 "+name)
            item.update(sha256=r["sha256"], accessed=r["accessed"], time_source="request_log")
        if name in public:
            item.update(archive=archive, member=name)
        describe_file(item)
    register_path=folder/"sources.jsonl.gz"
    if register_path.exists():
        frozen={rec["file"]:rec["sha256"] for rec in records(register_path)}
        if frozen!={name:item["sha256"] for name,item in rows.items()}:
            raise ValueError("既有扩展已经冻结，原件批次变更须另建版本")
    pack_rows(register_path, (rows[name] for name in sorted(rows)))
    counts=dict(assets=len(rows),archived=len(public),by_family=Counter(x["family"] for x in rows.values()),
                sha256=file_hash(register_path))
    put(folder/"registry_counts.json",counts)
    print(suite,counts["assets"],"件，允许归档且完成归档",counts["archived"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite",choices=["asteroid","satellites","binary","kepler_eb"])
    args=p.parse_args()
    if args.suite=="asteroid":
        register("asteroid", asteroid, "asteroid_horizons_v1.zip")
    elif args.suite=="satellites":
        register("satellites", satellites, "satellites_time_v1.zip")
    elif args.suite=="binary":
        register("binary", binary, "binary_v1.zip")
    elif args.suite=="kepler_eb":
        register("kepler_eb",kepler_eb,"kepler_eb_v1.zip")
