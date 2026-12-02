"""Extract the Webflow interactions (IX2) data object from a downloaded page chunk
as plain JSON (data only: the JS literal is tokenised, never evaluated).
Usage: python -I scripts/parse-ix2.py <chunk.js> <out.json>"""
import json, re, sys

BS = chr(92)
src, out = sys.argv[1], sys.argv[2]
t = open(src, encoding='utf-8').read()
m = re.search(r'\{events:\{', t) or re.search(r'\{"events":\{', t)
if not m:
    sys.exit('no IX2 data found')
start = m.start()


def skip_string(s, i):
    """i at the opening quote; return the index of the closing quote."""
    q = s[i]
    i += 1
    while s[i] != q:
        i += 2 if s[i] == BS else 1
    return i


depth, i, n = 0, start, len(t)
while i < n:
    c = t[i]
    if c in '"\'`':
        i = skip_string(t, i)
    elif c == '{':
        depth += 1
    elif c == '}':
        depth -= 1
        if depth == 0:
            break
    i += 1
lit = t[start:i + 1]

res, j = [], 0
while j < len(lit):
    c = lit[j]
    if c == '"':
        k = skip_string(lit, j)
        res.append(lit[j:k + 1])
        j = k + 1
    elif c == "'":
        k = skip_string(lit, j)
        res.append(json.dumps(lit[j + 1:k]))
        j = k + 1
    elif lit.startswith('!0', j):
        res.append('true'); j += 2
    elif lit.startswith('!1', j):
        res.append('false'); j += 2
    elif lit.startswith('void 0', j):
        res.append('null'); j += 6
    else:
        mm = re.match(r'-?\.\d+(?:e[+-]?\d+)?', lit[j:])
        if mm:
            w = mm.group(0)
            res.append(('-0' + w[1:]) if w.startswith('-') else '0' + w); j += len(w); continue
        mm = re.match(r'0x[0-9a-fA-F]+', lit[j:])
        if mm:
            res.append(str(int(mm.group(0), 16))); j += len(mm.group(0)); continue
        mm = re.match(r'\d+(?:\.\d+)?(?:e[+-]?\d+)?', lit[j:])
        if mm:
            res.append(mm.group(0)); j += len(mm.group(0)); continue
        mm = re.match(r'[A-Za-z_$][\w$]*', lit[j:])
        if mm:
            word = mm.group(0)
            prev = res[-1][-1:] if res else ''
            if word in ('true', 'false', 'null') and prev not in '{,':
                res.append(word)
            else:
                res.append(json.dumps(word))
            j += len(word); continue
        res.append(c); j += 1
data = json.loads(''.join(res))
json.dump(data, open(out, 'w', encoding='utf-8'), indent=1)
print({k: len(v) if hasattr(v, '__len__') else v for k, v in data.items()})
