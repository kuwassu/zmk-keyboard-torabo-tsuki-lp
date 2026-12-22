"""Refresh the manual and Keymap Editor export (stdlib only)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "config/keymap.keymap").read_text(encoding="utf-8")
optional_inputs = re.compile(
    r"^#if defined\(TORABO_TSUKI_LP_(?:KSCAN_4_DIRECTION_SWITCH|INPUT_HIRES_DIAL)\)\n"
    r".*?^#endif\n",
    re.M | re.S,
)
# The normal 42-key build leaves both optional-input flags undefined.
standard_keymap = optional_inputs.sub("", source)
if re.search(r"^\s*#\s*(?:if|ifdef|ifndef|elif|else|endif)\b", standard_keymap, re.M):
    raise ValueError("Unresolved preprocessor branch in the Keymap Editor export")
source = re.sub(r"//[^\n]*", "", standard_keymap)
layers = []
for name, body in re.findall(r"(L\d+_\w+)\s*\{\s*bindings\s*=\s*<(.*?)>;", source, re.S):
    bindings = re.findall(r"&\w+(?:\s+[^&]+)?", body)
    bindings = [" ".join(binding.split()) for binding in bindings]
    if len(bindings) != 42:
        raise ValueError(f"{name}: expected 42 bindings, found {len(bindings)}")
    enabled = not name.endswith("_reserved")
    system = "win" if re.match(r"L\d+_win_", name) else "mac" if re.match(r"L\d+_mac_", name) else "both"
    layers.append({"name": name, "bindings": bindings, "enabled": enabled, "os": system})
combos_source = source.split("combos {", 1)[1].split("macros {", 1)[0]
combos = []
for name, body in re.findall(r"(\w+)\s*\{([^{}]*)\};", combos_source, re.S):
    props = dict(re.findall(r"([\w-]+)\s*=\s*<(.*?)>;", body, re.S))
    combo = {"name": name, "binding": props["bindings"].strip(),
             "positions": list(map(int, props["key-positions"].split())),
             "layers": list(map(int, props["layers"].split()))}
    for prop in ("timeout-ms", "require-prior-idle-ms"):
        if prop in props:
            combo[prop] = int(props[prop])
    combos.append(combo)
assert len(layers) == 12 and len(combos) == 35
data = {"layers": layers, "combos": combos}
output = "// Generated from config/keymap.keymap by generate-keymap.py.\nconst KEYMAP = "
output += json.dumps(data, ensure_ascii=False, indent=2) + ";\n"
with (ROOT / "docs/keymap-data.js").open("w", encoding="utf-8", newline="\n") as stream:
    stream.write(output)
# Keymap Editor understands native ZMK nodes. Export the same factory actions.
standard_keymap = standard_keymap.replace('#include <behaviors/runtime_macro.dtsi>\n', '')
standard_keymap = standard_keymap.replace('cormoran,runtime-combo-defaults', 'zmk,combos')
names = re.findall(r'macro-name = "(\w+)";', standard_keymap)
assert len(names) == 8
standard_keymap = re.sub(r'&rmacro (\d+) *', lambda m: ('&' + names[int(m[1])].lower()).ljust(len(m[0]) if m[0].endswith(' ') else 0), standard_keymap)
standard_keymap = standard_keymap.replace('cormoran,runtime-macro-default";', 'zmk,behavior-macro";\n            #binding-cells = <0>;').replace('macro-name =', 'label =')
export_header = "// Generated from config/keymap.keymap by generate-keymap.py for the standard 42-key layout.\n"
with (ROOT / "docs/keymap-editor.keymap").open("w", encoding="utf-8", newline="\n") as stream:
    stream.write(export_header + standard_keymap.rstrip() + "\n")
print(f"Generated manual data and Keymap Editor export with {len(layers)} layers and {len(combos)} combos.")
