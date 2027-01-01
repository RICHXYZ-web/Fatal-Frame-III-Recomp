#!/usr/bin/env python3
"""Optimasi HP sekelas Snapdragon 665 / Helio G85.  Jalankan setelah apply_touch.py.

Langsung aktif, tanpa rekaman apa pun:
1. Thread game dikunci ke core besar (4x A73 di SD665, 2x A75 di G85).
2. Kode game disetel untuk core kelas itu dan dioptimasi lintas file (ThinLTO).
   Kalau build gagal atau game jadi bermasalah, buat file kosong "no-lto" di
   root repo untuk mematikan ThinLTO.
Opsional: pgo-generate / reipan.profraw untuk PGO.
"""
import sys

A = "src/reipan/debug/reipan_assists.cpp"


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


HEADERS = '''#ifdef __ANDROID__ // REIPAN_665
#include <SDL3/SDL_log.h>
#include <sched.h>
#include <stdio.h>
#include <time.h>
#ifdef REIPAN_PGO_GEN
extern "C" void __llvm_profile_set_filename(const char *);
extern "C" int  __llvm_profile_write_file(void);
#endif
#endif
'''

CODE = r'''#ifdef __ANDROID__
static void ReiPan665Tick()
{
    static bool pinned = false;
    if (!pinned)
    {
        pinned = true;
        long freq[32] = {0};
        long top = 0;
        int  cores = 0;
        for (int i = 0; i < 32; i++)
        {
            char path[96];
            snprintf(path, sizeof(path),
                     "/sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq", i);
            FILE *f = fopen(path, "r");
            if (f == nullptr) continue;
            if (fscanf(f, "%ld", &freq[i]) == 1) cores++;
            fclose(f);
            if (freq[i] > top) top = freq[i];
        }
        cpu_set_t set;
        CPU_ZERO(&set);
        int big = 0;
        for (int i = 0; i < 32; i++)
        {
            if (top > 0 && freq[i] == top)
            {
                CPU_SET(i, &set);
                big++;
            }
        }
        const bool ok = big >= 2 && big < cores &&
                        sched_setaffinity(0, sizeof(set), &set) == 0;
        SDL_Log("[665] %d cores, %d big, game thread %s", cores, big,
                         ok ? "pinned to big cores" : "not pinned");
    }
#ifdef REIPAN_PGO_GEN
    static time_t last = 0;
    const time_t now = time(nullptr);
    if (now - last >= 5)
    {
        last = now;
        __llvm_profile_set_filename("/storage/emulated/0/FatalFrame3/reipan.profraw");
        const int failed = __llvm_profile_write_file();
        SDL_Log("[665] pgo profile %s", failed ? "NOT written" : "written");
    }
#endif
}
#endif

'''

CMAKE = '''
# REIPAN_665
if(ANDROID)
    target_compile_options(ReiPan PRIVATE -mtune=cortex-a73)
    if(NOT EXISTS "${CMAKE_SOURCE_DIR}/no-lto")
        target_compile_options(ReiPan PRIVATE -flto=thin)
        target_link_options(ReiPan PRIVATE -flto=thin)
    endif()
    if(EXISTS "${CMAKE_SOURCE_DIR}/reipan.profraw")
        get_filename_component(REIPAN_LLVM_BIN "${CMAKE_CXX_COMPILER}" DIRECTORY)
        set(REIPAN_PROFDATA "${CMAKE_BINARY_DIR}/reipan.profdata")
        execute_process(
            COMMAND "${REIPAN_LLVM_BIN}/llvm-profdata" merge
                    -o "${REIPAN_PROFDATA}" "${CMAKE_SOURCE_DIR}/reipan.profraw"
            RESULT_VARIABLE REIPAN_MERGE)
        if(NOT REIPAN_MERGE EQUAL 0)
            message(FATAL_ERROR "reipan.profraw rusak atau tidak cocok; rekam ulang")
        endif()
        message(STATUS "ReiPan: PGO memakai reipan.profraw")
        target_compile_options(ReiPan PRIVATE "-fprofile-use=${REIPAN_PROFDATA}"
            -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date)
    elseif(EXISTS "${CMAKE_SOURCE_DIR}/pgo-generate")
        message(STATUS "ReiPan: APK perekam profil PGO")
        target_compile_options(ReiPan PRIVATE -fprofile-generate)
        target_link_options(ReiPan PRIVATE -fprofile-generate)
        target_compile_definitions(ReiPan PRIVATE REIPAN_PGO_GEN)
    endif()
endif()
'''

src = read(A)
if "REIPAN_665" not in src:
    anchor = "void ReiPan_AssistsFrame(void)\n{\n"
    if src.count(anchor) != 1:
        sys.exit("ERROR: ReiPan_AssistsFrame tidak ditemukan di " + A)
    src = src.replace(anchor, CODE + anchor
                      + "#ifdef __ANDROID__\n    ReiPan665Tick();\n#endif\n")
    write(A, HEADERS + src)
    print("patched:", A)

cm = read("CMakeLists.txt")
if "REIPAN_665" not in cm:
    write("CMakeLists.txt", cm + CMAKE)
    print("patched: CMakeLists.txt")
