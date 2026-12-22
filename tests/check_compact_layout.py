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
    combos = list(edt.get_node('/combos').children.values())
    assert len(combos) == len(keymap['combos']) == 35
    for combo in combos:
        assert all(0 <= pos < 42 for pos in combo.props['key-positions'].val), combo.name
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
    assert 'cormoran,runtime-combo-defaults' in edt.get_node('/combos').compats
    for combo, expected in zip(combos, keymap['combos']):
        assert combo.name == expected['name']
        for prop, field in [('key-positions','positions'), ('layers','layers')]:
            assert combo.props[prop].val == expected[field], combo.name
    macros = list(edt.get_node('/macros').children.values())
    assert len(macros) == 8
    for slot, pos in enumerate([35,5,6,7,8,9,15,16]):
        key = layers[2].props['bindings'].val[pos]
        assert 'rmacro' in key.controller.labels and list(key.data.values()) == [slot]
        assert 'cormoran,runtime-macro-default' in macros[slot].compats
        if slot:
            select, layout = macros[slot].props['bindings'].val
            assert 'bt' in select.controller.labels and list(select.data.values())[-1] == slot-1
            assert 'to' in layout.controller.labels and list(layout.data.values()) == [(slot-1)%2]
    studio = macros[0]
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
    print(f'PASS: {side} compiled layout, matrix bounds, split offset, 12 layers, 35 runtime combos, 8 runtime macros and Studio unlock')
