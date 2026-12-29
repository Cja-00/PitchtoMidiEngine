"""Private Live diagnostics, two internal taps with no external input.

Only write new copies. Must use the exact player and unrecorded templates.
The MIDI tap has no output. The audio tap records the receiver's post mix.
"""
import argparse
from live import PROJECT, PLAYER, ROUTE, DI, sets, original
from p6_recorders import paired


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--create',action='store_true')
    args=ap.parse_args()
    templates,files=sets(True)
    for name in (PLAYER,ROUTE,DI):
        if (PROJECT/name).read_bytes()!=templates[name]:
            raise ValueError("Modified v0.4 Set")
    for leaf,source in files.items():
        if (PROJECT/leaf).read_bytes()!=source.read_bytes():
            raise ValueError("Modified playback input")
    for name in (ROUTE,DI):
        path=PROJECT/name.replace('Check','Paired Final')
        data=paired(templates[name])
        if args.create:
            with path.open('xb') as f:
                f.write(data)
            if path.read_bytes()!=data:
                raise ValueError('Saved file did not verify')
        print(path,original.digest(data))


if __name__=='__main__':
    main()
