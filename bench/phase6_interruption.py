"""Paced interruption diagnostic on development N01 only.

A silence prefix changes the instance clock relative to the guitar. Never
replace, splice or patch the scored whole-file captures with this test.
"""
import argparse
import numpy as np
from phase6_capture import WORK, RATE, load_card, capture, artifacts, write, read
from phase6_score import captured, decode, until


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--lead", type=int, default=20, choices=(20,40))
    args = parser.parse_args()
    if not args.name.isalnum():
        parser.error("Use a new alphanumeric name")
    lead = args.lead*RATE
    def diagnostic(card):
        return np.pad(load_card(card),(lead,0))
    root = WORK/args.name
    capture(root,"mg3",["N01"],diagnostic,artifacts("mg3"))
    ref = read(WORK/"ref/development/N01.json")
    ref["frames"] += lead
    rows = list(captured(root,"N01",ref,"block"))
    voices,issues,setup = decode(rows)
    details = []
    for n in ref["notes"]:
        a,b = n["on"]+lead,n["off"]+lead
        lifetime = [(v["key"],v["on"]/RATE,v["off"]/RATE if v["off"] is not None else None)
                    for v in voices if v["on"] < b and until(v) > a]
        times = np.array([a,*[d for o,d,*_ in rows if a <= d < b],b])
        j = int(np.argmax(np.diff(times)))
        details.append(dict(id=n["id"],range=[a/RATE,b/RATE],voices=lifetime,
                            longestNoEvents=(times[j:j+2]/RATE).tolist()))
    write(root/"inspection.json",dict(lead=lead,setup=setup,issues=issues,notes=details))


if __name__ == "__main__":
    main()
