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
cards = []
for num, body in re.findall(r'L(\d+)_\w+\s*\{\s*bindings\s*=\s*<([^>]+)>',src):
    i = int(num)
    assert i == len(cards)
    keys = body.split('&')[1:]
    assert len(keys)==len(coords)==42
    layer = [decode(k,i) for k in keys]
    layers['L'+num+' '+names[i]] = layer
    color = '#08695e' if i in mac else '#3056a0'
    card = [f'<rect width="1080" height="346" rx="18" fill="#f1f5f8"/>']
    def label(x,y,s,size,fill,anchor='middle'):
        card.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{fill}">{escape(s)}</text>')
    label(25,40,f'L{num}   /   {names[i]}',24,color,'start')
    label(1054,39,tips[i],19,'#34475a','end')
    for j,(k,pos) in enumerate(zip(layer,coords)):
        x,y = 21+80*pos['x'], 60+76*(pos['y']-1)
        hold = isinstance(k,dict)
        tap = k['t'] if hold else k
        bg,fg = ('#e2eaf1','#667787') if tap in ['▽','—'] else (color,'white') if hold or (i==2 and j==35) else ('white','#162b43')
        card.append(f'<g><title>{escape("&"+keys[j].strip())}</title><rect x="{x}" y="{y}" width="75" height="58" rx="9" fill="{bg}" stroke="#d6dfe7"/>')
        label(x+37,y+(24 if hold else 36),tap,min(19, int(106/max(1,len(tap))),15 if not tap.isascii() and len(tap)>3 else 19),fg)
        if hold:
            label(x+37,y+45,k['h'],14,fg)
        card.append('</g>')
    label(818,326,'●  BALL',16,color)
    label(24,383,'上段  タップ     /     下段  長押し      ·      ▽  下の層を使用      ·      —  無効      ·      S  Shift      ·      RC  右Ctrl      ·      オレンジ  同時押し',14,'#42566c','start')
    cards.append(''.join(card))
assert len(cards)==12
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
# Keep the small two-key badges on the actual key boundary. Longer chords
# share keys with those badges, so spell out their physical keys underneath.
def render(i, card):
    extra = []
    for n,c in enumerate(combos):
        if list(layers)[i] not in c['l']:
            continue
        pos, result = c['p'], c['k']
        chord = ' + '.join(physical[j] for j in pos)
        title = escape(chord+' → '+result)
        group = f'<g class="combo combopos-{n}"><title>{title}</title>'
        a,b = [coords[j] for j in pos[:2]]
        if len(pos)==2 and a['y']==b['y'] and abs(a['x']-b['x'])==1:
            x = 58+40*(a['x']+b['x'])
            y = 60+76*(a['y']-1)+57
            text = {'左クリック':'左Click','右クリック':'右Click',
                    'Ctrl+S+Tab':'前タブ','RC+S+Tab':'前タブ',
                    'Ctrl+Tab':'次タブ','RC+Tab':'次タブ'}.get(result,result)
            w = 30 if len(text)==1 else 60
            card += (group+f'<rect x="{x-w//2}" y="{y-12}" width="{w}" height="24" rx="8" fill="#a63b17"/>'
                     f'<text x="{x}" y="{y+5}" font-size="15" text-anchor="middle" fill="white">{escape(text)}</text></g>')
        else:
            extra.append((group,chord,result))
    height = 399+40*((len(extra)+2)//3)
    card = card.replace('y="383"',f'y="{height-13}"')
    card = card.replace('height="346"',f'height="{height}"',1)
    for j,(group,chord,result) in enumerate(extra):
        x,y = 21+348*(j%3), 362+40*(j//3)
        card += (group+f'<rect x="{x}" y="{y}" width="339" height="34" rx="9" fill="#ffebdf"/>'
                 f'<text x="{x+11}" y="{y+23}" font-size="16" fill="#843217">{escape(chord)}</text>'
                 f'<text x="{x+327}" y="{y+23}" text-anchor="end" font-size="16" fill="#622407">→ {escape(result)}</text></g>')
    return height,card

panels = [render(i,c) for i,c in enumerate(cards)]
offset = 0
groups = []
for height,card in panels:
    groups.append(f'<g transform="translate(0 {offset})">{card}</g>')
    offset += height+14
diagram = svg+str(offset)+'">'+ '\n'.join(groups)+'</svg>\n'

(out/'torabo-tsuki.svg').write_text(diagram)
