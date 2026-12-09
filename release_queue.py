#!/usr/bin/env python3
"""Daily drip release of Supplier 1 items from pending_queue.json into products.json.
Env: MIN_PER_DAY / MAX_PER_DAY (default 30 / 80, random amount each day), FORCE=1 (ignore once-per-day), REMOVE_LOW=1 (delete existing 'A' items from catalog)
"""
import json, os, time, datetime, collections

import random
MIN_PER_DAY = int(os.environ.get('MIN_PER_DAY', '30'))
MAX_PER_DAY = int(os.environ.get('MAX_PER_DAY', '80'))
PER_DAY = random.randint(MIN_PER_DAY, MAX_PER_DAY)
FORCE = os.environ.get('FORCE') == '1'
REMOVE_LOW = os.environ.get('REMOVE_LOW') == '1'
STEP_A = ('Bags','Wallets','Shoes','Clothing','Jewelry')
X3 = ('Sunglasses','Scarves & Hats','Belts')

def load(p, default):
    try: return json.load(open(p, encoding='utf-8'))
    except FileNotFoundError: return default
def save(p, o): json.dump(o, open(p,'w',encoding='utf-8'), ensure_ascii=False, separators=(',',':'))

def new_price(p):
    ref = p.get('ref') or ''
    import re
    m = re.match(r'^(?:TQ|3A|OQ|A)(\d{2,3})$', ref)
    if p.get('src') != 'harvest' or not m: return p['p']
    code = int(m.group(1))
    if p['c'] in STEP_A: return (code*2625 + 999)//1000
    if p['c'] in X3: return code*3
    return p['p']

def main():
    prods = load('products.json', []); queue = load('pending_queue.json', []); state = load('queue_state.json', {})
    n0 = len(prods)
    changed = 0
    for p in prods:                                   # 1) idempotent repricing of Supplier 1
        np_ = new_price(p)
        if np_ != p['p']: p['p'] = np_; changed += 1
    print('repriced:', changed)
    if REMOVE_LOW:
        before = len(prods); prods = [p for p in prods if not (p.get('src')=='harvest' and p.get('q')=='A')]
        print('removed low quality:', before-len(prods))
    have = {p['i'] for p in prods} | {p.get('img') for p in prods}
    queue = [x for x in queue if x['i'] not in have and x['img'] not in have and x.get('q') != 'A']   # 2) prune
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    released = []
    if state.get('last_release') == today and not FORCE:
        print('already released today, skipping')
    else:                                             # 3) round-robin across categories
        bycat = collections.OrderedDict()
        for x in queue: bycat.setdefault(x['c'], []).append(x)
        cats = sorted(bycat, key=lambda c: -len(bycat[c]))
        while len(released) < PER_DAY and any(bycat.values()):
            for c in cats:
                if bycat[c] and len(released) < PER_DAY: released.append(bycat[c].pop(0))
        ids = {x['i'] for x in released}
        queue = [x for x in queue if x['i'] not in ids]
        now = int(time.time())
        for x in released: x['ts'] = now; prods.append(x)
        state['last_release'] = today
    prods.sort(key=lambda p: p.get('ts', 0), reverse=True)
    if len(prods) < n0 and not REMOVE_LOW: raise SystemExit('refusing to shrink catalog')
    save('products.json', prods); save('pending_queue.json', queue); save('queue_state.json', state)
    print('released:', len(released), dict(collections.Counter(x['c'] for x in released)), '| queue left:', len(queue), '| catalog:', len(prods))
main()
