target_sources(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/layout.c
                           ${CMAKE_CURRENT_SOURCE_DIR}/usb.c
                           ${CMAKE_CURRENT_SOURCE_DIR}/ble.c)
zephyr_ld_options(-Wl,--wrap=usb_handle_bos -Wl,--wrap=bt_gatt_check_perm -Wl,--wrap=settings_register)
