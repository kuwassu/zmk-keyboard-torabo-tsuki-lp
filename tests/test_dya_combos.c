#include <assert.h>
#include <stdio.h>
#include <pb_encode.h>
#include <pb_decode.h>
#include <cormoran/runtime_combo/runtime_combo.pb.h>

int main(void) {
    static cormoran_runtime_combo_Response tx, rx;
    static uint8_t buffer[16384];
    tx.which_response_type = cormoran_runtime_combo_Response_list_combos_tag;
    cormoran_runtime_combo_ListCombosResponse *list = &tx.response_type.list_combos;
    assert(sizeof(list->combos) / sizeof(list->combos[0]) >= 40);
    for (unsigned i = 0; i < 40; ++i) {
        cormoran_runtime_combo_Combo *entry = &list->combos[list->combos_count++];
        entry->index = i;
        entry->enabled = true;
        entry->key_positions_count = 2;
        entry->key_positions[0] = i;
        entry->key_positions[1] = 41;
        entry->has_behavior = true;
        entry->behavior.param1 = 0x1207002b;
        snprintf(entry->name, sizeof(entry->name), "combo_%u", i);
    }
    pb_ostream_t out = pb_ostream_from_buffer(buffer, sizeof(buffer));
    assert(pb_encode(&out, cormoran_runtime_combo_Response_fields, &tx));
    pb_istream_t in = pb_istream_from_buffer(buffer, out.bytes_written);
    assert(pb_decode(&in, cormoran_runtime_combo_Response_fields, &rx));
    list = &rx.response_type.list_combos;
    assert(list->combos_count == 40);
    for (unsigned i = 0; i < 40; ++i) {
        assert(list->combos[i].index == i && list->combos[i].key_positions[0] == i);
        assert(list->combos[i].behavior.param1 == 0x1207002b);
    }
    puts("PASS: Studio combo response round-trip with all 40 slots");
}
