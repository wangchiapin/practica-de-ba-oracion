# 產生 blocks.json（華師工具箱「積木組句」用）：人物／物品／地點的中文詞與讀音，取自遊戲現有的「放置」句子
# （讀音照 GoodTeacher），西英文與合理組合來自 tools/blocks_data.py。並實際把每一個組合畫一次，畫不出來就失敗。
# 用法：python3 tools/make_blocks.py          → 重新產生 blocks.json
#       python3 tools/make_blocks.py --check  → 只檢查是否過期（過期或有組合畫不出來就回傳 1）
#       python3 tools/make_blocks.py --sheet 輸出.png  → 另外畫一張抽樣預覽圖
import os, re, sys, json, collections, random
sys.path.insert(0, os.path.dirname(__file__))
import blocks_data as D
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HTML = 'file://' + os.path.join(ROOT, 'index.html')
OUT = os.path.join(ROOT, 'blocks.json')

def combos():
    out = []
    for ob in D.OB_ORDER:
        for pl in D.OB[ob][2].split():
            out.append((ob, pl))
    return out

def verb_of(ob, pl):
    if ob in D.VEHICLES: return 'park'
    if pl in D.HANG_PLACES: return 'stick' if (ob, pl) in D.STICK else 'hang'
    if pl in D.IN_PLACES: return D.SPECIAL_IN.get(pl, 'in')
    return 'put'

def harvest(pg):
    rows = pg.evaluate("DATA.filter(d=>SPEC[d.id]&&SPEC[d.id][0]==='P').map(d=>({tk:d.tok.map(t=>[t.tc,t.sc===t.tc?'':t.sc,t.py,t.zy].join('|')),sp:SPEC[d.id]}))")
    who, ob, pl, vb = [collections.defaultdict(collections.Counter) for _ in range(4)]
    for r in rows:
        who[r['sp'][3]][r['tk'][0]] += 1; ob[r['sp'][1]][r['tk'][2]] += 1; pl[r['sp'][2]][r['tk'][4]] += 1
        vb[r['tk'][3].split('|')[0]][r['tk'][3]] += 1
    top = lambda m, k: m[k].most_common(1)[0][0]
    return rows, who, ob, pl, vb, top

# 「動作結果」（小明把盤子打破了）的西英文：取遊戲自己的把字句，去掉主詞。
# ES1＝第一人稱的西文動詞；誰的眼鏡、日記一律寫成 el／the，換人物時才不會男女寫錯。
ES1 = {'rompió': 'rompí', 'descompuso': 'descompuse', 'dañó': 'dañé', 'ensució': 'ensucié', 'se terminó': 'me terminé',
       'apagó': 'apagué', 'rasgó': 'rasgué', 'cortó': 'corté', 'arregló': 'arreglé', 'desmenuzó': 'desmenucé', 'hizo': 'hice',
       'abrió': 'abrí', 'prendió': 'prendí', 'cerró': 'cerré', 'perdió': 'perdí', 'vendió': 'vendí', 'tiró': 'tiré',
       'se llevó': 'me llevé', 'lavó': 'lavé', 'limpió': 'limpié', 'borró': 'borré', 'partió': 'partí', 'dobló': 'doblé',
       'ordenó': 'ordené', 'llenó': 'llené', 'secó': 'sequé', 'tendió': 'tendí', 'tapó': 'tapé', 'terminó': 'terminé',
       'escribió': 'escribí', 'se cortó': 'me corté', 'encontró': 'encontré', 'vació': 'vacié', 'desordenó': 'desordené',
       'pintó': 'pinté', 'se tiñó': 'me teñí', 'extendió': 'extendí', 'mojó': 'mojé', 'derramó': 'derramé', 'unió': 'uní'}
PRED = {   # 直接指定：（西文第三人稱, 英文）
    'brk_phone': ('rompió el celular al dejarlo caer', 'dropped the phone and broke it'),
    'tear_letter': ('rasgó la carta', 'tore the letter'),
    'found_wallet': ('encontró la cartera', 'found the wallet'),
    'hair_short': ('se cortó el pelo muy corto', 'got a very short haircut'),
}

def predicates(pg):
    rows = pg.evaluate("""DATA.map(d=>({id:d.id,tk:d.tok.map(t=>t.tc),sp:SPEC[(typeof SRC!=='undefined'&&SRC[d.id])||d.id]||null,es:d.es,en:d.en}))""")
    by = collections.OrderedDict()
    for r in rows:
        sp = r['sp']
        if sp and sp[0] in ('M', 'D') and '把' in r['tk']:
            by.setdefault('d_%s_%s' % (sp[1], sp[2]) if sp[0] == 'D' else sp[1].replace(':', '_'), []).append(r)
    subj_es = {w[0] for w in D.WHO.values() if w[0]} | {'La maestra', 'El maestro', 'El jefe'}
    subj_en = {w[1] for w in D.WHO.values()} | {'The boss'}
    def strip(text, subjects):
        for s in sorted(subjects, key=len, reverse=True):
            if text.startswith(s + ' '): return text[len(s) + 1:].rstrip('.')
        return None
    out = []
    missing = []
    for k, rs in by.items():
        if k in PRED: es, en = PRED[k]
        else:
            es = en = None
            for r in rs:
                if r['tk'][0] != '我':
                    es, en = strip(r['es'], subj_es), strip(r['en'], subj_en)
                    if es and en: break
            if not es or not en:   # 只有「我」的句子
                r = rs[0]; first = r['es'].rstrip('.'); en = strip(r['en'], subj_en)
                back = [(a, b) for a, b in ES1.items() if first.lower().startswith(b.lower() + ' ')]
                if not back or not en: raise SystemExit('事件 %s 取不出西英文：%s %s' % (k, r['es'], r['en']))
                es = back[0][0] + first[len(back[0][1]):]
        es = re.sub(r'\b(sus|mis) ', 'los ', es); es = re.sub(r'\b(su|mi) ', 'el ', es)
        en = re.sub(r'\b(his|her|my) ', 'the ', en)
        en = re.sub(r' with (him|her)$', '', en)
        v = next((a for a in sorted(ES1, key=len, reverse=True) if es.startswith(a + ' ')), None)
        if not v: missing.append((k, es)); continue
        out.append({'k': k, 'es': es, 'es1': ES1[v] + es[len(v):], 'en': en})
    if missing: raise SystemExit('這些事件的西文動詞沒有第一人稱寫法，請補在 ES1：%s' % missing)
    return out

def build():
    with sync_playwright() as p:
        kw = {}
        if os.path.exists('/usr/bin/google-chrome'): kw = {'executable_path': '/usr/bin/google-chrome', 'args': ['--no-sandbox']}
        b = p.chromium.launch(**kw); pg = b.new_page()
        pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith('file:') else r.abort())
        pg.goto(HTML); pg.wait_for_timeout(500)
        rows, who, ob, pl, vb, top = harvest(pg)
        ba = top(collections.defaultdict(collections.Counter, {'ba': collections.Counter(r['tk'][1] for r in rows)}), 'ba')
        data = {'v': 1, 'ba': ba, 'who': [], 'ob': [], 'pl': [], 'vb': {}}
        for k in D.WHO_ORDER:
            es, en = D.WHO[k]; data['who'].append({'k': k, 'tk': top(who, k), 'es': es, 'en': en})
        for k, (zh, e3, e1, en) in D.VERBS.items():
            data['vb'][k] = {'tk': top(vb, zh), 'es': e3, 'es1': e1, 'en': en}
        for k in D.PL_ORDER:
            if k == 'door':
                e = {'k': 'door', 'v': {}}
                for vk, (es, en, zh) in D.DOOR.items():
                    tk = [t for t in pl['door'] if t.split('|')[0] == zh][0]; e['v'][vk] = {'tk': tk, 'es': es, 'en': en}
                data['pl'].append(e)
            else:
                es, en = D.PL[k]; data['pl'].append({'k': k, 'tk': top(pl, k), 'es': es, 'en': en})
        for k in D.OB_ORDER:
            es, en, places = D.OB[k]; to = {}
            for pk in places.split(): to[pk] = verb_of(k, pk)
            data['ob'].append({'k': k, 'tk': top(ob, k), 'es': es, 'en': en, 'to': to})
        data['ev'] = predicates(pg)
        # 每個組合都要能畫、畫出來的圖不是空的
        bad = pg.evaluate("""cs=>{const bad=[];cs.forEach(([o,p])=>{try{const r=sceneP(o,p,'me');if(!r||r.length!==2||r[1].length<300)bad.push(o+'.'+p);}catch(e){bad.push(o+'.'+p+':'+e.message);}});return bad;}""", combos())
        who_bad = pg.evaluate("ks=>ks.filter(k=>{try{sceneP('book','table',k);return false;}catch(e){return true;}})", D.WHO_ORDER)
        sheet = None
        if '--sheet' in sys.argv:
            random.seed(7); cs = random.sample(combos(), 48); whos = D.WHO_ORDER
            html = pg.evaluate("""a=>a.map(([o,p,w])=>'<div style="width:300px;margin:4px;font:12px sans-serif"><div>'+o+'.'+p+' ('+w+')</div>'+sceneP(o,p,w)[1]+'</div>').join('')""", [[o, p, whos[i % len(whos)]] for i, (o, p) in enumerate(cs)])
            pg2 = b.new_page(viewport={'width': 1300, 'height': 1000}); pg2.set_content('<body style="display:flex;flex-wrap:wrap;background:#fff">' + html + '</body>'); sheet = pg2
            sheet.screenshot(path=sys.argv[sys.argv.index('--sheet') + 1], full_page=True)
        b.close()
    if bad or who_bad: raise SystemExit('畫不出來：%s %s' % (bad[:10], who_bad))
    return data

if __name__ == '__main__':
    data = build()
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n'
    if '--check' in sys.argv:
        cur = open(OUT, encoding='utf-8').read() if os.path.exists(OUT) else ''
        if cur != text:
            print('blocks.json 過期了：請執行 python3 tools/make_blocks.py'); sys.exit(1)
        print('blocks.json OK（%d 物品、%d 地點、%d 人物、%d 種組合）' % (len(data['ob']), len(data['pl']), len(data['who']), len(combos()))); sys.exit(0)
    open(OUT, 'w', encoding='utf-8').write(text)
    print('寫入 blocks.json：%d 物品、%d 地點、%d 人物、%d 種組合' % (len(data['ob']), len(data['pl']), len(data['who']), len(combos())))
