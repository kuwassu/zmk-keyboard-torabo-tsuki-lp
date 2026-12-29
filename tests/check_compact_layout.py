"""Run inside the build container after building both halves (see docs/compact-layout.md)."""
import json
from pathlib import Path
import pickle
import sys

WORKSPACE = Path('/workspaces/torabo')
REPO = Path('/repo')
sys.path.insert(0, str(WORKSPACE / 'zephyr/scripts/dts/python-devicetree/src'))

keymap_source = (REPO / 'docs/keymap-data.js').read_text()
keymap = json.loads(keymap_source.split('const KEYMAP = ', 1)[1].rstrip(';\n'))
assert len(keymap['layers']) == 12
assert all(len(layer['bindings']) == 42 for layer in keymap['layers'])
assert len(json.loads((REPO / 'config/info.json').read_text())['layouts']['LAYOUT']['layout']) == 42

for side, role, offset in [('left', 'peripheral', 0), ('right', 'central', 7)]:
    build = WORKSPACE / f'build/torabo_tsuki_lp_{side}_{role}/zephyr'
    with (build / 'edt.pickle').open('rb') as stream:
        edt = pickle.load(stream)
    layouts = [n for n in edt.nodes if n.status == 'okay' and 'zmk,physical-layout' in n.compats]
    assert len(layouts) == 1, (side, layouts)
    layout = layouts[0]
    assert edt.chosen_node('zmk,physical-layout') == layout
    assert len(layout.props['keys'].val) == 42
    transform = layout.props['transform'].val
    coords = [(value >> 8, value & 0xff) for value in transform.props['map'].val]
    assert len(coords) == len(set(coords)) == 42
    col_offset = transform.props.get('col-offset')
    assert (col_offset.val if col_offset else 0) == offset
    assert all(row < transform.props['rows'].val and col < transform.props['columns'].val for row, col in coords)
    assert not {(4, 11), (4, 10)} & set(coords), 'Trackball positions must not generate key events'
    # Q/A/Z and both edges of the gap must stay at the same electrical positions.
    assert [coords[p] for p in [0, 10, 20, 38, 39, 40, 41]] == [
        (1, 1), (2, 1), (3, 1), (4, 13), (4, 12), (4, 9), (4, 8)]
    layers = list(edt.get_node('/keymap').children.values())
    assert len(layers) == 12
    assert all(len(layer.props['bindings'].val) == 42 for layer in layers)
    for index, codes in [(8, [0x7004A, 0x7004D]), (9, [0x08070050, 0x0807004F])]:
        jk = layers[index].props['bindings'].val[16:18]
        assert [list(b.data.values())[0] for b in jk] == codes
    combos = list(edt.get_node('/combos').children.values())
    assert len(combos) == len(keymap['combos']) == 37
    for combo in combos:
        assert all(0 <= pos < 42 for pos in combo.props['key-positions'].val), combo.name
    for name, positions, code, idle in [
        ('qw_escape', [0,1], 0x70029, 0), ('as_tab', [10,11], 0x7002B, 0),
        ('win_layout', [4,5], 0, 150), ('mac_layout', [14,15], 1, 150)
    ]:
        props = edt.get_node('/combos/'+name).props
        assert props['key-positions'].val == positions and props['layers'].val == [0,1]
        assert props['timeout-ms'].val == 45 and props['require-prior-idle-ms'].val == idle
        assert list(props['bindings'].val[0].data.values()) == [code]
    for name, positions in [('left_click',[16,17]), ('right_click',[17,18]),
                            ('middle_click',[16,17,18]), ('left_kakukakko',[28,29]), ('right_kakukako',[29,30])]:
        props = edt.get_node('/combos/'+name).props
        assert props['key-positions'].val == positions
        assert props['layers'].val == ([0,1,6,7] if name.endswith('click') else [4,5])
    for index in (4, 5):
        keys = layers[index].props['bindings'].val
        assert [list(b.data.values())[0] for b in keys[29:31]] == [0x70033, 0x70034]
    question = edt.get_node('/combos/question_mark')
    assert [coords[p] for p in question.props['key-positions'].val] == [(3, 1), (3, 8)]
    assert question.props['layers'].val == [0, 1]
    for name, positions, active_layers, keycode in (
        ('mac_half_width_space', [36, 39], [1], 0x00070069),
        ('half_width_space', [36, 39], [0], 0x0207002C),  # Left Shift + Space
        ('win_ctrl_enter', [19, 38], [0], 0x10070028),  # Right Ctrl + Enter
        ('mac_cmd_enter', [19, 38], [1], 0x08070028),  # Left GUI (Cmd) + Enter
    ):
        combo = edt.get_node(f'/combos/{name}')
        assert combo.props['key-positions'].val == positions, name
        assert combo.props['layers'].val == active_layers, name
        assert combo.props['timeout-ms'].val == 100, name
        assert combo.props['require-prior-idle-ms'].val == 0, name
        binding, = combo.props['bindings'].val
        assert 'kp' in binding.controller.labels, name
        assert list(binding.data.values()) == [keycode], name
    bt_keys = layers[2].props['bindings'].val
    for slot, binding in enumerate(bt_keys[5:10]):
        assert f'auto_bt{slot}' in binding.controller.labels
        select, exit_bt = binding.controller.props['bindings'].val
        assert 'bt' in select.controller.labels and list(select.data.values())[-1] == slot
        assert 'tog' in exit_bt.controller.labels and list(exit_bt.data.values()) == [2]
    assert 'host_os' in bt_keys[15].controller.labels
    assert list(bt_keys[15].data.values()) == [2]
    assert all('none' in bt_keys[i].controller.labels for i in (16,20,21))
    for pos, command in [(32, 2), (34, 1)]:  # BT_PRV / BT_NXT
        assert 'bt' in bt_keys[pos].controller.labels
        assert list(bt_keys[pos].data.values()) == [command, 0]
    assert 'none' in bt_keys[33].controller.labels
    clear = edt.get_node('/combos/bt_clear').props
    assert clear['key-positions'].val == [32,33,34] and clear['layers'].val == [2]
    assert list(clear['bindings'].val[0].data.values()) == [0, 0]
    studio = layers[2].props['bindings'].val[35].controller
    unlock, leave = studio.props['bindings'].val
    assert 'studio_unlock' in unlock.controller.labels
    assert 'tog' in leave.controller.labels and list(leave.data.values()) == [2]
    for position, code in ((11, 0x0207002b), (12, 0x000700e2), (13, 0x0007002b)):
        key = layers[7].props['bindings'].val[position]
        assert 'kp' in key.controller.labels and list(key.data.values()) == [code]
    for layer, code in ((4, 0x0207002C), (5, 0x00070069)):
        space = layers[layer].props['bindings'].val[36]
        assert 'kp' in space.controller.labels and list(space.data.values()) == [code]
    toggle = layers[1].props['bindings'].val[37]
    assert 'lt' in toggle.controller.labels and list(toggle.data.values()) == [9, 0x00070068]
    finder = layers[9].props['bindings'].val[12]
    assert 'kp' in finder.controller.labels and list(finder.data.values()) == [0x14070008]
    print(f'PASS: {side} compiled layout, matrix bounds, split offset, 12 layers, 37 combos and Studio unlock')
