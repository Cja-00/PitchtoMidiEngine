"""Explicit replay plan for the sealed Focus builds. Run from the repository.

Only one VST3 or timed group at once. Replay-only groups can run on a
different worker. Restarting skips only complete jobs with the same plan
and manifest. Use --list for the commands without loading a plugin.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from v06_awake import timed
from v06_compare import need
from v06_eval import BUILD, OUT, read, sha, stamp, write
from v06_freeze import verify
from v05_freeze import TRIALS

SECTIONS=("check","takes","rapid","strings","texture","chords","experiments","native","receiver","clock")
DEST=OUT/"proof"
PYTHON="python -B -u "
HARNESS="native/v06/harness.py "
SUITE="bench/v06_suite.py "
HOST="bench/v06_host.py "


def plan():
    groups={k:{} for k in SECTIONS}
    def job(group, name, line, manifest="run.json", root=None):
        dest=(root if root is not None else OUT/name)/manifest
        need(all(name not in z for z in groups.values()),"Duplicate task "+name)
        groups[group][name]=dict(line=line,manifest=dest.as_posix())
    def suite(group, cases):
        for case in cases:
            job(group,case.split()[1],SUITE+case)
    def takes(name,options):
        job('takes',name,'bench/v06_eval.py '+name+' '+options)
    job('check','Challenge','bench/v06_challenge.py')
    job('check','CheckEntries','bench/v06_entries.py CheckEntries --phase check')
    job('check','AvailableStrings','bench/v06_available.py')
    takes('PlayerTakes','--all --reasons')
    takes('PlayerOffsets','--cards P01 P03 P04 P02 P05 Z01 --prefix 0 17 53 89 122 155 191 --flags default --reasons')
    takes('PlayerLiveAlign','--cards P01 P03 P04 P02 P05 --reasons --clock requested --prefix 0 32 64 96 128 160')
    offsets=' --offsets 0 17 53 89 122 155 191'
    steps=offsets+' --steps 0 1 2 3 4 5 6 7'
    suite('takes',('protect Protected','entry ChordEntry','levels PlayerLevels','initial PlayerInitial',
                   'contacts PlayerContacts --rates 48000 44100',
                   'frets PlayerFrets'+steps,'frets PlayerChanges'+steps+' --legato',
                   'frets PlayerBoundary'+offsets+' --boundary'))
    suite('rapid',('spacing PlayerJoined --joined','dynamics PlayerDynamics','varied PlayerVaried',
                   'spacing PlayerSpacing','balance PlayerBalance','held PlayerHeld',
                   'stops PlayerStops --intervals 62 94 78','fronts PlayerFronts','pairs PlayerPairs'))
    motion=' --bases natural48 natural55 sustain48 sustain55 --places upper lower'
    cuts=' --cuts 137 387 694'
    suite('strings',('intervals PlayerIntervals','intervals PlayerDifferent --sources varied',
                     'intervals PlayerExtension --sources extension','returns PlayerReturns',
                     'swaps PlayerSwaps','swaps PlayerLateSwaps --cuts --release 45 97 162',
                     'motion PlayerMotion','motion PlayerCutMotion --places upper lower'+cuts,
                     'motion PlayerNearMotion'+motion,'motion PlayerNearCutMotion'+motion+cuts,
                     'damping PlayerDamping','damping PlayerVarDamping --different'))
    suite('texture',('texture PlayerTexture','texture PlayerVarTexture --sources varied',
                     'texture PlayerCut0Texture --cut-after 0','texture PlayerCut145Texture --cut-after 145',
                     'layers PlayerLayers','layers PlayerPlayedLayers --played'))
    masks=(' --rates 48000 44100 --roots low strong light --mutes ring 48 55 64 81 below all '
           'keep48 keep55 keep64 keep48-55 keep48-64 keep48-81 keep55-64 keep55-81 keep64-81')
    for ms in ('','117','226','293'):
        suite('chords',['layers Player'+ms+'SubLayers'+masks+(' --gate-ms '+ms if ms else '')])
    groups6=' --groups 1 2 3 4 5 6'
    suite('chords',('chord_motion PlayerChordMotion','handoff PlayerHandoff'+groups6,
                    'handoff PlayerKeepHandoff'+groups6+' --keep --gaps 0 56',
                    'handoff PlayerOverHandoff'+groups6+' --cards P03 P04 --gaps -132'))
    need({k for sec in ('takes','rapid','strings','texture','chords') for k in groups[sec]}==set(TRIALS),
         'Lost a regression family')
    for line in ('entries FocusEntries --phase dev','strings FocusStrings','overtones FocusOvertones',
                 'touch FocusTouch','repick FocusRepick',
                 'sustain FocusSustain --build v06-focus --groups solo extended plain pairs quiet other --rates 48000 44100'):
        script,key,*more=line.split()
        job('experiments',key,'bench/v06_'+script+'.py '+' '.join([key,*more]))
    for name in ('grid','receiver'):
        tag='v06-final-'+name
        job('native',tag,HARNESS+'check '+name+' '+tag,name+'.json',OUT.parent/tag)
    job('native','FinalLayout',HARNESS+'storage FinalLayout','report.json')
    job('receiver','ShippingWire',SUITE+'wire ShippingWire')
    job('receiver','PlayerBuffers',HOST+'buffers PlayerBuffers')
    job('receiver','PlayerAlignSound','bench/v06_sound_storage.py alignment PlayerAlignSound','report.json')
    job('receiver','ShippingSound','bench/v06_sound_storage.py sound ShippingSound','report.json')
    job('clock','ClockCheck',HOST+'paced ClockCheck --preflight','Focus.clock')
    job('clock','ShippingClock',SUITE+'clock ShippingClock')
    job('clock','v06-paced',HARNESS+'cost v06-paced --rates 48000 --widths 64',root=OUT.parent/'v06-paced')
    job('clock','v06-alone',HARNESS+'cost v06-alone --offline --widths 64 32 128 256 0 -1',root=OUT.parent/'v06-alone')
    job('clock','PlayerClock480',HOST+'paced PlayerClock480')
    job('clock','PlayerLast',HOST+'last PlayerLast')
    return groups

def complete(task,marker):
    done=read(marker)
    need(task==done["command"] and done["end"] and
         sha(Path(task["manifest"]))==done["result"] and
         done["sealed"]==sha(OUT/"selection.json"),"Completion mismatch "+str(marker))


def run(group,key,task):
    marker=DEST/(key+'.json')
    target=Path(task['manifest'])
    if marker.exists():
        complete(task,marker)
        print(stamp(),key,'verified prior run',flush=True)
        return
    need(not target.exists() and not target.parent.exists(),"Partial result at "+str(target.parent))
    # Raw audio now streams through a private temporary folder per test.
    reserve = 300_000_000 if group == 'clock' else 410_000_000
    need(shutil.disk_usage('.').free > reserve, 'Disk space')
    started=stamp()
    print(started,'begin',key,flush=True)
    parts=task['line'].split()
    env={k:v for k,v in os.environ.items() if not k.startswith(('PITCH_','RAPID_','PME_'))}
    env.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1")
    log=DEST/(key+'.txt')
    with log.open("xb") as f:
        result=subprocess.run([sys.executable,"-B","-u",*parts],stdout=f,stderr=subprocess.STDOUT,env=env)
    if result.returncode:
        print(log.read_text(encoding='utf8',errors='replace')[-2000:],flush=True)
        raise RuntimeError('Failed '+key)
    need(target.is_file() and target.stat().st_size>0,'Missing manifest '+key)
    if target.name=='run.json' or key in ('PlayerAlignSound','ShippingSound'):
        need(read(target).get('end'),"Missing end marker "+key)
    done=dict(command=task,sealed=sha(OUT/'selection.json'),group=group,begin=started,end=stamp(),
              result=sha(target),script=sha(Path(parts[0])),log=sha(log))
    with marker.open('x',encoding='utf8') as f:
        json.dump(done,f,indent=2)
    complete(task,marker)
    print(done['end'],'checked',key,flush=True)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("groups",nargs="*",choices=SECTIONS)
    ap.add_argument("--list",action="store_true")
    args=ap.parse_args()
    commands=plan()
    keys=args.groups or SECTIONS
    if args.list:
        for group in keys:
            for key,t in commands[group].items():
                print(group,key,PYTHON+t['line'])
        return
    verify()
    DEST.mkdir(exist_ok=True)
    for group in keys:
        for key,task in commands[group].items():
            if group=='clock' and not task['line'].startswith(HOST):
                with timed():
                    run(group,key,task)
            else:
                run(group,key,task)
        verify()


if __name__=='__main__':
    main()
