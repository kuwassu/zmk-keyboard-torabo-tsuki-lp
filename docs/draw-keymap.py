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
tips = ['Q + W', 'Q + W + E', 'J + K + L + Enter', '左親指 Shift ＋ ボール'] + [s for s in ['Bspc 長押し','Space 長押し','Space 右隣を長押し','Enter 長押し'] for _ in range(2)]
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
        return {'BT_CLR':'現在の登録を削除','BT_CLR_ALL':'全登録を削除'}[args[0]]
    if op=='studio_exit':
        return 'Studio'
    if re.fullmatch(r'(win|mac)_bt[0-6]',op):
        return op[:3].title()+' '+op[-1]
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
assert len(combos)==35
# Pack overlapping key spans on separate tracks. Each dot is a pressed key;
# a line crossing another column without a dot skips that key.
palette = ['#a93c12', '#006e67', '#6540a6', '#195aa6', '#a62561', '#445867']

def render(i):
    layer_name = list(layers)[i]
    layer = layers[layer_name]
    color = '#08695e' if i in mac else '#3056a0'
    card = []

    def label(x,y,s,size,fill,anchor='middle'):
        card.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{fill}">{escape(s)}</text>')

    label(25,40,f'L{i}   /   {names[i]}',24,color,'start')
    label(1054,39,tips[i],19,'#34475a','end')
    tracks = {r: [] for r in range(1,5)}
    for n,c in sorted(enumerate(combos), key=lambda item: len(item[1]['p'])):
        if layer_name not in c['l']:
            continue
        pos = [coords[j] for j in c['p']]
        row = max(p['y'] for p in pos)
        xs = sorted(58+80*p['x'] for p in pos if p['y']==row)
        cross = len(xs)!=len(pos)
        if cross:
            # Tab + Enter follows the outside edge to avoid crossing keycaps.
            assert len(pos)==2 and min(p['y'] for p in pos)==2 and row==4
            assert any(p['x']==12 and p['y']==2 for p in pos)
            xs.append(1067)
        side = 'left' if xs[-1]<540 else 'right' if xs[0]>540 else 'middle'
        lo = xs[0] - (218 if side=='right' else 10)
        hi = xs[-1] + (218 if side=='left' else 10)
        for lane in tracks[row]:
            if all(b<lo or a>hi for a,b,*_ in lane):
                break
        else:
            lane = []
            tracks[row].append(lane)
        lane.append((lo,hi,n,xs,side,cross))

    y = 60
    for row,lanes in tracks.items():
        for j,(k,pos) in enumerate(zip(layer,coords)):
            if pos['y']!=row:
                continue
            x = 21+80*pos['x']
            hold = isinstance(k,dict)
            tap = k['t'] if hold else k
            bg,fg = ('#e2eaf1','#586b7d') if tap in ['▽','—'] else (color,'white') if hold or tap=='Studio' else ('white','#162b43')
            card.append(f'<g><title>{escape("&"+bindings[i][j].strip())}</title><rect x="{x}" y="{y}" width="75" height="58" rx="9" fill="{bg}" stroke="#d6dfe7"/>')
            label(x+37,y+(24 if hold else 36),tap,min(19, int(106/max(1,len(tap))),15 if not tap.isascii() and len(tap)>3 else 19),fg)
            if hold:
                label(x+37,y+45,k['h'],14,fg)
            card.append('</g>')
        if row==2:
            enter_y = y+29
        if row==4:
            label(818,y+36,'●  BALL',16,color)
        for x in sorted({x for lane in lanes for _,_,_,xs,_,_ in lane for x in xs if x<1067}):
            last = max(t for t,lane in enumerate(lanes) if any(x in entry[3] for entry in lane))
            card.append(f'<path d="M{x} {y+58}v{19+28*last}" stroke="#a1b4c6" stroke-width="1.5" stroke-dasharray="3 3"/>')
        for t,lane in enumerate(lanes):
            cy = y+77+28*t
            for _,_,n,xs,side,cross in lane:
                c = combos[n]
                chord = '+'.join(physical[j] for j in c['p'])
                result = c['k']
                text = {'Ctrl+S+Tab':'前タブ','RC+S+Tab':'前タブ','Ctrl+Tab':'次タブ','RC+Tab':'次タブ'}.get(result,result)
                ink = palette[t]
                card.append(f'<g class="combo combopos-{n}"><title>{escape(chord+" → "+result)}</title>')
                path = f'M{xs[0]} {cy}H{xs[-1]}'
                dots = [(x,cy) for x in xs]
                if cross:
                    path += f'V{enter_y}H1056'
                    dots[-1] = (1056,enter_y)
                card.append(f'<path d="{path}" fill="none" stroke="{ink}" stroke-width="3" stroke-linejoin="round"/>')
                for dx,dy in dots:
                    card.append(f'<circle cx="{dx}" cy="{dy}" r="6" fill="{ink}" stroke="white" stroke-width="1.5"/>')
                width = max(48, 18+sum(9 if ch.isascii() else 15 for ch in text))
                if side=='middle':
                    cx = (xs[0]+xs[-1])//2
                elif side=='left':
                    cx = xs[-1]+14+width//2
                else:
                    cx = xs[0]-14-width//2
                card.append(f'<rect x="{cx-width//2}" y="{cy-11}" width="{width}" height="22" rx="7" fill="{ink}"/>')
                label(cx,cy+5,text,15,'white')
                if side!='middle':
                    direction = 1 if side=='left' else -1
                    label(cx+direction*(width//2+9),cy+5,chord,14,ink,'start' if direction==1 else 'end')
                card.append('</g>')
        y += 70+28*len(lanes)
    label(24,y+15,'● のキーを同時押し   /   点のないキーは押さない       ·       下段  長押し       ·       ▽  下層       ·       —  無効       ·       S  Shift       ·       RC  右Ctrl',14,'#42566c','start')
    h = y+32
    return h, f'<rect width="1080" height="{h}" rx="18" fill="#f1f5f8"/>'+''.join(card)

panels = [render(i) for i in range(len(layers))]
offset = 0
groups = []
for height,card in panels:
    groups.append(f'<g transform="translate(0 {offset})">{card}</g>')
    offset += height+14
diagram = svg+str(offset)+'">'+ '\n'.join(groups)+'</svg>\n'

(out/'torabo-tsuki.svg').write_text(diagram)
