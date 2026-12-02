"""Build an offline bias-scan PDF from completed JANUS manifests and list CSVs."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run_root",type=Path,help="folder containing archived JanusHeadless_Run* directories")
    p.add_argument("scan_directory",type=Path,help="folder with completed results.json")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--run",type=int,action="append",default=[])
    a=p.parse_args()
    here=Path(__file__).resolve().parent
    a.out.mkdir(parents=True,exist_ok=True)
    reduced=subprocess.check_output(["node",str(here/"reduce.cjs"),str(a.run_root),str(a.scan_directory),*map(str,a.run)])
    (a.out/"reduced.b64").write_bytes(reduced)
    env=dict(os.environ)
    env["PYTHONPATH"]=os.pathsep.join((str(here.parent),env.get("PYTHONPATH","")))
    for script,arg in [
        ("snapshot_to_plot.py",a.out),("render_prelim.py",a.out/"data.json"),
        ("fit_voltage.py",a.out),("voltage_pdf_all.py",a.out),
    ]:
        cmd=[sys.executable,str(here/script),str(arg)]
        if script=="voltage_pdf_all.py": cmd.append("auto")
        subprocess.run(cmd,check=True,env=env)

if __name__=="__main__":main()
