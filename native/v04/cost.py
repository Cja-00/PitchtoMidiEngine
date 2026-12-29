"""Run the original fixed-load timing harness with the v0.4 module."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from stage import BASE, BUNDLE, OUT, replace


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--build',default='v04-articulate')
    ap.add_argument('--offline',action='store_true')
    ap.add_argument('--observer',action='store_true')
    ap.add_argument('--rates',nargs='+',type=int,choices=(48000,44100),default=[48000,44100])
    ap.add_argument('--widths',nargs='+',type=int,choices=(32,64,128,256,0,-1),default=[64])
    args=ap.parse_args()
    if (not all(re.fullmatch('v04-[a-zA-Z0-9-]+',s) for s in (args.name,args.build)) or
            len(set(args.rates))!=len(args.rates) or len(set(args.widths))!=len(args.widths)):
        ap.error('Use fresh v04- folders and unique conditions')
    bench=BASE.parent/'bench'
    src=(bench/'phase6_cost.py').read_text(encoding='utf8')
    path='PitchtoMidiEngine P6.vst3/Contents/x86_64-win/PitchtoMidiEngine P6.vst3'
    src=replace(src,path,f'{BUNDLE}/Contents/x86_64-win/{BUNDLE}',2)
    src=replace(src,'default="p6-native"','default="v04-articulate"')
    src=replace(src,'for v in (args.build,args.inputs,args.name)','for v in (args.inputs,)')
    scratch=OUT/'v04-integration'
    scratch.mkdir(exist_ok=True)
    script=scratch/(args.name+'-cost.py')
    with script.open('x',encoding='utf8') as f:
        f.write(src)
    env=dict(os.environ,PYTHONPATH=str(bench))
    cmd=[sys.executable,'-B',str(script),args.name,'--build',args.build,
        '--seconds','30','--rates',*map(str,args.rates),'--widths',*map(str,args.widths)]
    if args.offline:
        cmd.append('--offline')
    if args.observer:
        cmd.append('--observer')
    subprocess.run(cmd,check=True,env=env)


if __name__=='__main__':
    main()
