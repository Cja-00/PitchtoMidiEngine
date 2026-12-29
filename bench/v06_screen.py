"""Deterministic algorithm controls, historical date-A screen and cut checks.

Clean environment, no tuning or reserved performance folders. Compare every
input checksum against the pinned v0.5 screen before using the scores.
"""
import argparse
import csv
import os
from pathlib import Path
import subprocess

from v06_compare import need
from v06_eval import BUILD, OUT, PREVIOUS, read, sha, stamp, write
from v06_freeze import verify

BASE=OUT.parent
ARMS=(("clarity","v05-candidate",2147483647,"v05"),("focus",BUILD.name,4294967295,"v06"))


def hold(files,env):
    test=BUILD/"hold-test.exe"
    need(sha(test)==files["files"][test.as_posix()],"Different hold executable")
    report=dict(start=stamp(),script=sha(Path(__file__)),test=sha(test),runs={})
    for rate in (48000,44100):
        for category,seconds,flags,count in (("solo",30,[],77),("dispersion",30,["--dispersion"],4),
                                            ("pairs",300,["--pairs"],16)):
            path=BUILD/f"{category}-{rate}.csv"
            with path.open("xb") as f:
                subprocess.run([test,"13",str(seconds),str(rate),*flags],stdout=f,check=True,env=env)
            with path.open(encoding="ascii",newline="") as f:
                rows=list(csv.DictReader(f))
            need(len(rows)==count and not any(int(t['open']) for t in rows),"Unexpected result")
            n=sum(int(t['failed']) for t in rows)
            report["runs"][path.name]=dict(results=sha(path),count=count,fail=n)
            print(stamp(),path.name,count,n,flush=True)
    report["end"]=stamp()
    write(OUT/'holds.json',report)


def screens(files,env):
    prior=read(PREVIOUS/"candidate.json")
    source=BASE/"v05-scr-final/screen.json"
    need(sha(source)==prior[source.as_posix()],"Earlier screen changed")
    before=read(source)
    def codes(run):
        return [(t['set'],t['rate'],t['id'],t['tap']) for t in run['rows']]
    for name,folder,flags,version in ARMS:
        player=BASE/folder/'replay-native.exe'
        need(sha(player)==files['control' if name=='clarity' else 'replay'],'Unexpected binary')
        tag='v06-scr-'+name
        path=BASE/tag/'screen.json'
        if not path.exists():
            subprocess.run(['node','native/screen.mjs',tag,'13','--all','--dev','--remix'],
                env=dict(env,PITCH_REPLAY=str(player),RAPID_FLAGS=str(flags)),check=True)
        data=read(path)
        need(sha(player)==data['build'] and len(data['rows'])==5685 and
             codes(data)==codes(before),'Different trial set')
        if name=='clarity':
            need([r['eventHash'] for r in data['rows']]==[r['eventHash'] for r in before['rows']],
                 'Changing control')
        cut='v06-ends-'+name
        tail=BASE/cut/'tails.json'
        if not tail.exists():
            subprocess.run(['node','bench/v06_tails.mjs',cut,version],env=env,check=True)
        ends=read(tail)
        need(ends['screen']==sha(path) and ends['build']==sha(player) and
             ends['script']==sha(Path('bench/v06_tails.mjs')) and
             len(ends['rows'])>0 and not any(t['after'] or t['latePicks'] for t in ends['rows']),
             'End checks')
        print(stamp(),name,len(data['rows']),sha(path),len(ends['rows']),sha(tail),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('group',choices=('holds','screen'))
    args=parser.parse_args()
    env={k:v for k,v in os.environ.items() if not k.startswith(('PITCH_','RAPID_','PME_'))}
    (hold if args.group=='holds' else screens)(verify(),env)
    verify()
