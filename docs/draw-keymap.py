"""Generate the README diagram from the torabo-tsuki keymap."""
from pathlib import Path
from html import escape
import json
import re

root = Path(__file__).resolve().parents[1]
src = (root/'docs/keymap-editor.keymap').read_text()
coords = json.loads((root/'config/info.json').read_text())['layouts']['LAYOUT']['layout']
for pos in coords:
    pos['x'] -= 1
names = 'Windows Mac 接続管理 タブ移動 記号・Win 記号・Mac 数字・Win 数字・Mac Fn・Win Fn・Mac メディア・Win メディア・Mac'.split()
tips = ['T + Y', 'G + H', 'J + K + L + Enter', '左親指 Shift ＋ ボール'] + [s for s in ['Bspc 長押し','Space 長押し','Space 右隣を長押し','Enter 長押し'] for _ in range(2)]
labels = dict(LEFT_SHIFT='Shift', RIGHT_SHIFT='Shift', LEFT_GUI='Win', LGUI='Win', LALT='Alt',
              LEFT_ALT='Alt', LCTRL='Ctrl', RCTRL='R Ctrl', RIGHT_CONTROL='R Ctrl', FSLH='/', SLASH='/',
              PERIOD='.', DOT='.', COMMA=',', MINUS='-', LEFT='←', RIGHT='→', UP='↑', DOWN='↓',
              PRINTSCREEN='PrtSc', C_BRI_UP='明るさ＋', C_BRI_DN='明るさ−', C_MUTE='消音',
              C_VOL_UP='音量＋', C_VOL_DN='音量−', C_PLAY_PAUSE='再生/停止', LANGUAGE_1='かな', LANG2='英数',
              LCLK='左クリック', RCLK='右クリック', MCLK='中クリック', MB4='戻る', MB5='進む',
              **{'LS('+k+')':v for k,v in zip('N1 N2 N3 N4 N5 N6 N7 N8 N9 SEMI SEMICOLON APOS FSLH RIGHT_BRACKET BSLH'.split(),'!"#$%&\'()+ +*?{}'.replace(' ',''))})
labels.update(RIGHT_BRACKET='[', BSLH=']', LBKT='@', SEMI=';', APOS=':', EQUAL='^', INT3='¥')
labels.update({'LS(INT1)':'_', 'LS(EQUAL)':'~'})
mac = {1,5,7,9,11}

def key(code, layer):
    if layer in mac and code in ['LEFT_GUI','LGUI','LEFT_ALT','LALT']:
        return 'Cmd' if 'GUI' in code else 'Option'
    if re.fullmatch('N[0-9]',code):
        return code[1:]
    if code == 'RC(SPACE)': return 'Ctrl+Space'
    if code in labels:
        return labels[code]
    if '(' in code:
        mod, base = code[:-1].split('(',1)
        return dict(RC='RC',LC='Ctrl',LS='S',LG='Cmd' if layer in mac else 'Win',LA='Opt' if layer in mac else 'Alt')[mod]+'+'+key(base,layer)
    return code.title() if len(code)>1 else code

def decode(raw, layer):
    op, *args = raw.split()
    if op in ['lt','space_lt','mt','z_mt','slash_mt']:
        hold = 'L'+args[0] if op.endswith('lt') else key(args[0],layer)
        return {'t':key(args[1],layer),'h':hold}
    if op in ('kp','mkp'):
        return key(args[0],layer)
    if op == 'thumb_shift':
        return {'t':'Shift','h':'L3'}
    if op == 'bt':
        if args[0]=='BT_DISC':
            return '切断 '+args[1]
        return {'BT_PRV':'← 前へ','BT_NXT':'次へ →','BT_CLR':'現在の登録を削除','BT_CLR_ALL':'全登録を削除'}[args[0]]
    if op=='studio_exit':
        return 'Studio'
    if re.fullmatch(r'auto_bt[0-4]',op):
        return 'BT '+op[-1]
    if op == 'host_os':
        return ['Win','Mac','OS自動'][int(args[0])]
    if op == 'tog':
        return '戻る' if layer==2 else '接続管理'
    if op == 'scroll_mode':
        return ['自由','縦','横'][int(args[0])]
    return {'trans':'▽','none':'—','to':'配列 L'+args[0] if args else ''}[op]

layers = {}
bindings = []
for num, body in re.findall(r'L(\d+)_\w+\s*\{\s*bindings\s*=\s*<([^>]+)>',src):
    i = int(num)
    assert i == len(bindings)
    keys = body.split('&')[1:]
    assert len(keys)==len(coords)==42
    layer = [decode(k,i) for k in keys]
    layers['L'+num+' '+names[i]] = layer
    bindings.append(keys)
assert len(bindings)==12
svg = '<svg xmlns="http://www.w3.org/2000/svg" font-family="system-ui,sans-serif" font-weight="600" viewBox="0 0 1080 '
out = root/'docs'
physical = [k['t'] if isinstance(k,dict) else k for k in next(iter(layers.values()))]
physical[31]='／'
physical[32:35]=['左下1','左下2','左下3']
combos = []
for body in re.findall(r'\w+\s*\{([^{}]*key-positions[^{}]*)\}',src):
    def prop(k):
        return re.search(k+r'\s*=\s*<([^>]+)>',body)[1]
    ids = list(map(int,prop('layers').split()))
    result = decode(prop('bindings')[1:],ids[0])
    result = {'配列 L0':'Win','配列 L1':'Mac'}.get(result,result)
    combos.append(dict(p=list(map(int,prop('key-positions').split())),k=result,l=[list(layers)[n] for n in ids]))
assert len(combos)==37
def render(i):
    layer_name = list(layers)[i]
    layer = layers[layer_name]
    color = '#08695e' if i in mac else '#3056a0'
    card = []

    def label(x,y,s,size,fill,anchor='middle'):
        card.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{fill}">{escape(s)}</text>')

    label(25,40,f'L{i}   /   {names[i]}',24,color,'start')
    if i in (4,5):
        label(308,36,'Shift ＋ , → +    /    Shift ＋ . → *',14,color)
    label(1054,39,tips[i],19,'#34475a','end')
    colors = {2:'#a74213', 3:'#007264', 4:'#6842a2'}
    for count,x in [(2,414),(3,514),(4,614)]:
        card.append(f'<rect x="{x}" y="18" width="82" height="25" rx="12" fill="{colors[count]}"/>')
        label(x+41,36,f'{count}キー',14,'white')
    top = 76
    pitch = 86
    adjacent = set()
    for combo in combos:
        if layer_name in combo['l'] and len(combo['p'])==2:
            a,b = (coords[j] for j in combo['p'])
            if a['y']==b['y'] and abs(a['x']-b['x'])==1:
                adjacent.update(combo['p'])

    def row_top(row):
        return top+pitch*(row-1)+(26 if row>2 and i in (0,1) else 0)
    for j,(k,pos) in enumerate(zip(layer,coords)):
        x = 21+80*pos['x']
        y = row_top(pos['y'])
        hold = isinstance(k,dict)
        tap = k['t'] if hold else k
        bg,fg = ('#e2eaf1','#586b7d') if tap in ['▽','—'] else (color,'white') if hold or tap=='Studio' else ('white','#162b43')
        card.append(f'<g><title>{escape("&"+bindings[i][j].strip())}</title><rect x="{x}" y="{y}" width="75" height="64" rx="9" fill="{bg}" stroke="#d6dfe7"/>')
        label(x+37,y+(26 if hold else 27 if j in adjacent else 35),tap,min(19,106//max(1,len(tap)),15 if not tap.isascii() and len(tap)>3 else 19),fg)
        if hold:
            label(x+37,y+47,k['h'],14,fg)
        card.append('</g>')
    label(818,row_top(4)+37,'●  BALL',16,color)

    def badge(x,y,text,ink):
        width = max(28,10+sum(8 if ch.isascii() else 14 for ch in text))
        if text in ("左クリック","右クリック"):
            width = 74
        card.append(f'<rect x="{x-width//2}" y="{y-11}" width="{width}" height="22" rx="7" fill="{ink}" stroke="white" stroke-width="1.5"/>')
        label(x,y+5,text,13 if text in ('左クリック','右クリック') else 14,'white')

    for n,c in enumerate(combos):
        if layer_name not in c['l']:
            continue
        points = [coords[j] for j in c['p']]
        count = len(points)
        ink = colors[count]
        xs = sorted(58+80*p['x'] for p in points)
        a,b = xs[0],xs[-1]
        x = (a+b)//2
        rows = sorted(row_top(p['y']) for p in points)
        y = rows[0]
        chord = '+'.join(physical[j] for j in c['p'])
        result = c['k']
        card.append(f'<g class="combo combopos-{n}"><title>{escape(chord+" → "+result)}</title>')
        if count>2:
            # The overlapping QWE and WER chords share a row, so spread their labels.
            if count==3 and rows[0]==top and b<540:
                x += -28 if a==58 else 28
            if chord=='左下1+左下2+左下3':
                chord='左下3キー'
            badge(x,y-4 if count==3 else y+98 if i in (0,1) else y+73,chord+'  '+result,ink)
        elif rows[0]!=rows[-1]:
            # Route Enter + Tab around the edge of the board.
            assert chord=='Enter+Tab'
            cy = rows[-1]+86
            card.append(f'<path d="M1056 {y+32}H1067V{cy}H{a}V{rows[-1]+64}" stroke="{ink}" stroke-width="1.6" fill="none"/>')
            badge(845,cy,'Tab+Enter  '+result,ink)
        elif b-a==80:
            text = {'Ctrl+S+Tab':'前タブ',
                    'RC+S+Tab':'前タブ','Ctrl+Tab':'次タブ','RC+Tab':'次タブ'}.get(result,result)
            badge(x,y+46,text,ink)
        else:
            cy = y+73 if rows[0]!=row_top(4) else y+61
            card.append(f'<path d="M{a} {y+56}V{cy}H{b}V{y+56}" fill="none" stroke="{ink}" stroke-width="1.6"/>')
            for dx in (a,b):
                card.append(f'<circle cx="{dx}" cy="{y+56}" r="3.5" fill="{ink}" stroke="white"/>')
            badge(x,cy,result,ink)
        card.append('</g>')
    h = 496 if i in (0,1) else 449
    label(24,h-14,'境目のバッジは左右のキーを同時押し   ·   細線は両端のみ   ·   下段  長押し   ·   ▽  下層   ·   —  無効   ·   S  Shift   ·   RC  右Ctrl',14,'#42566c','start')
    return h, f'<rect width="1080" height="{h}" rx="18" fill="#f1f5f8"/>'+''.join(card)

panels = [render(i) for i in range(len(layers))]
offset = 0
groups = []
for height,card in panels:
    groups.append(f'<g transform="translate(0 {offset})">{card}</g>')
    offset += height+14
diagram = svg+str(offset)+'">'+ '\n'.join(groups)+'</svg>\n'

(out/'torabo-tsuki.svg').write_text(diagram)
