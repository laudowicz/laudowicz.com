"""Assert-before-replace patching. Nothing is written unless every replacement matched."""
import sys
def apply(path, reps):
    s = open(path, encoding='utf-8').read(); o = s; bad = []
    for old, new, n in reps:
        c = s.count(old)
        if c != n: bad.append((c, n, old[:90]))
        else: s = s.replace(old, new)
    if bad:
        for b in bad: print('MISMATCH found=%d expected=%d :: %r' % b)
        sys.exit('nothing written to ' + path)
    open(path, 'w', encoding='utf-8').write(s)
    print('ok', path, len(o), '->', len(s))
