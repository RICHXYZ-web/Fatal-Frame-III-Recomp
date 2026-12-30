#!/usr/bin/env python3
"""Bawaan untuk HP (hanya Android).  Jalankan SETELAH apply_touch.py."""
import sys

C = "src/reipan/reipan_config.cpp"
O = "src/reipan/reipan_ui/reipan_rml_options.cpp"


def patch(path, old, new):
    s = open(path, encoding="utf-8").read()
    if new in s:
        return
    if s.count(old) != 1:
        sys.exit("ERROR: expected 1 match in %s, found %d for:\n%s" % (path, s.count(old), old))
    open(path, "w", encoding="utf-8").write(s.replace(old, new))
    print("patched:", path)


def android(path, old, value):
    """Baris tabel `old` diganti `value` hanya pada build Android."""
    patch(path, old, "#ifdef __ANDROID__\n" + value + "#else\n" + old + "#endif\n")


def line(name, value):
    return "        /* .%-17s = */ %s,\n" % (name, value)


# resolusi 1x (apply_touch.py memasang 1.5)
patch(C, line("render_scale", "1.5f"), line("render_scale", "1.0f"))
# butiran film mati (apply_touch.py memasang PS2)
patch(C, line("film_grain", "REIPAN_FILM_GRAIN_PS2"),
      line("film_grain", "REIPAN_FILM_GRAIN_OFF"))
# sekeliling bidikan mati
android(C, line("finder_mask", "1"), line("finder_mask", "0"))

# mouse, gyro, getaran: nilai `look` muncul dua kali, jadi pakai blok masing-masing
for head, key, old, new in (("/* .mouse = */ {", "look", "1", "0"),
                            ("/* .gyro = */ {", "look", "1", "0"),
                            ("/* .rumble = */ {", "strength", "1.0f", "0.0f")):
    s = open(C, encoding="utf-8").read()
    at = s.index(head)
    end = s.index("\n    },", at)
    block = s[at:end]
    target = line(key, old)
    if "#ifdef __ANDROID__" not in block:
        if block.count(target) != 1:
            sys.exit("ERROR: %s not found in %s" % (key, head))
        block = block.replace(target, "#ifdef __ANDROID__\n" + line(key, new)
                              + "#else\n" + target + "#endif\n")
        open(C, "w", encoding="utf-8").write(s[:at] + block + s[end:])
        print("patched:", C, head)

# hapus bagian Mouse dari menu Kontrol
patch(O, '    rows.push_back(Heading("Mouse"));\n',
      '#ifndef __ANDROID__\n    rows.push_back(Heading("Mouse"));\n')
patch(O, '    rows.push_back(Heading("Gyro"));\n',
      '#endif\n    rows.push_back(Heading("Gyro"));\n')
