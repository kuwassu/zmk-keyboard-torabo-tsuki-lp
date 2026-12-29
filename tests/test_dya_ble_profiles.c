/* Verify the generated DYA RPC schema can round-trip all five host profiles.
 * Compile with the actual generated ble_management.pb.c and nanopb sources.
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <pb_decode.h>
#include <pb_encode.h>
#include <zmk/ble_management/ble_management.pb.h>

int main(void) {
    zmk_ble_management_GetProfilesResponse original =
        zmk_ble_management_GetProfilesResponse_init_zero;
    assert(sizeof(original.profiles) / sizeof(original.profiles[0]) >= 5);
    original.max_profiles = 5;
    original.profiles_count = 5;
    for (unsigned int i = 0; i < 5; i++) {
        original.profiles[i].index = i;
        snprintf(original.profiles[i].name, sizeof(original.profiles[i].name), "Host %u", i);
        original.profiles[i].is_active = i == 4;
    }

    uint8_t buffer[2048];
    pb_ostream_t output = pb_ostream_from_buffer(buffer, sizeof(buffer));
    assert(pb_encode(&output, zmk_ble_management_GetProfilesResponse_fields, &original));

    zmk_ble_management_GetProfilesResponse restored =
        zmk_ble_management_GetProfilesResponse_init_zero;
    pb_istream_t input = pb_istream_from_buffer(buffer, output.bytes_written);
    assert(pb_decode(&input, zmk_ble_management_GetProfilesResponse_fields, &restored));
    assert(restored.max_profiles == 5 && restored.profiles_count == 5);
    for (unsigned int i = 0; i < 5; i++) {
        assert(restored.profiles[i].index == i);
        assert(strcmp(restored.profiles[i].name, original.profiles[i].name) == 0);
        assert(restored.profiles[i].is_active == (i == 4));
    }
    puts("PASS: all five DYA BLE profiles encode/decode, including active slot 4");
    return 0;
}
