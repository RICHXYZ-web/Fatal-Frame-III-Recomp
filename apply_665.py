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

# ---- pengukur waktu ("[ukur]" di reipan.log) ---------------------------------
# Tiap 2 detik saat bermain: nomor area, fps, dan rata-rata ms per frame untuk
# tiap bagian.  Angkanya bisa tumpang tindih (salju termasuk di dalam efek).
H = "src/reipan/debug/reipan_assists.h"
head = read(H)
if "ReiPanUkur" not in head:
    write(H, head + '''
#ifndef REIPAN_UKUR_H
#define REIPAN_UKUR_H
#include <SDL3/SDL_timer.h>
enum { kUkurHantu, kUkurEfek, kUkurSalju, kUkurKain, kUkurRambut,
       kUkurIngame, kUkurGambar, kUkurRuang, kUkurBenda, kUkurKarakter,
       kUkurBayang, kUkurAnimasi, kUkurCermin,
       kUkurUrut, kUkurLampu, kUkurMatriks, kUkurMesh, kUkurMesh2, kUkurWarna,
       kUkurCari, kUkurTekstur, kUkurKirim, kUkurEfekGbr, kUkurLangit, kUkurCine,
       kUkurCount };
extern unsigned long long g_ukur_ns[kUkurCount];
struct ReiPanUkur
{
    int which;
    unsigned long long from;
    explicit ReiPanUkur(int w) : which(w), from(SDL_GetTicksNS()) {}
    ~ReiPanUkur() { g_ukur_ns[which] += SDL_GetTicksNS() - from; }
};
#endif
''')

POINTS = [
    ("src/ingame/enemy/ene_main.c", "void EnemyMain(void)", "kUkurHantu"),
    ("src/graphics/effect/effect.c", "void EffectControl(int no)", "kUkurEfek"),
    ("src/graphics/effect/effect_oth.c", "void EffMapPartDraw(float rate, EFF_MAP_PART *mp)", "kUkurSalju"),
    ("src/graphics/motion/motion.c", "void ClothMotion::Calc(int collide)", "kUkurKain"),
    ("src/graphics/motion/motion.c", "void ShpPhysicsMotion::Calc()", "kUkurRambut"),
    ("src/ingame/ingame.c", "int IngameMain(u_int skip)", "kUkurIngame"),
    ("src/ingame/ingame.c", "void IngameDrawSub(u_int skip)", "kUkurGambar"),
    ("src/ingame/map/MapDraw.c", "void MapDrawRooms(u_int flags)", "kUkurRuang"),
    ("src/ingame/map/MapPut.c", "void MapPutDraw(u_int flags)", "kUkurBenda"),
    ("src/ingame/map/MapCtrl.c", "void MapDrawChars(u_int skip)", "kUkurKarakter"),
    ("src/ingame/map/MapCtrl.c", "static void MapDrawPlyrShadow(void)", "kUkurBayang"),
    ("src/graphics/game_model.c", "void GameModel::UpdateMatrix()", "kUkurAnimasi"),
    ("src/graphics/graph3d/gra3dMirror.c", "static void gra3dDrawMirrorView(", "kUkurCermin"),
    ("src/ingame/map/MapPut.c", "static MAP_PUT *MapPutSort(void)", "kUkurUrut"),
    ("src/ingame/map/MapPut.c", "static int MapPutSetLight(MAP_PUT *put)", "kUkurLampu"),
    ("src/graphics/mmanage.c", "void ModelManager::SetMatrix(float *matrix)", "kUkurMatriks"),
    ("src/reipan/rendering/reipan_graph3d.cpp", "void ReiPan_Graph3dDrawPresetMesh(SGDFILEHEADER *owner,", "kUkurMesh"),
    ("src/reipan/rendering/reipan_graph3d.cpp", "void ReiPan_Graph3dDrawRuntimeMesh(SGDFILEHEADER *owner,", "kUkurMesh2"),
    ("src/reipan/rendering/reipan_graph3d.cpp", "void BuildPresetVertexColors(RUNTIME_VERTEX_COLORS &colors,", "kUkurWarna"),
    ("src/reipan/rendering/reipan_graph3d.cpp", "bool FindResidentPresetUnit(SGDFILEHEADER *owner,", "kUkurCari"),
    ("src/reipan/rendering/reipan_graph3d.cpp", "const void *ResolveResidentTexture(SGDFILEHEADER *owner, const sceGsTex0 &tex0)", "kUkurTekstur"),
    ("src/reipan/rendering/reipan_renderer.cpp", "int ReiPan_RendererDrawResidentMesh(unsigned int mesh_id,", "kUkurKirim"),
    ("src/graphics/effect/effect.c", "void EffectDrawMain(u_int flag)", "kUkurEfekGbr"),
    ("src/graphics/effect/effect_oth.c", "void EffSoraDraw(void)", "kUkurLangit"),
    ("src/ingame/cine_film.c", "void CineDraw(void)", "kUkurCine"),
]
for path, sig, which in POINTS:
    text = read(path)
    mark = "ReiPanUkur ukur_(%s);" % which
    if mark in text:
        continue
    at = text.find("\n" + sig)
    brace = text.find("{", at)
    if at < 0 or brace < 0:
        sys.exit("ERROR: %s tidak ditemukan di %s" % (sig, path))
    text = text[:brace + 1] + "\n    " + mark + text[brace + 1:]
    if '#include "reipan/debug/reipan_assists.h"' not in text:
        text = text.replace("#include", '#include "reipan/debug/reipan_assists.h"\n#include', 1)
    write(path, text)
    print("patched:", path, which)

src = read(A)
if "g_ukur_ns" not in src:
    anchor = "void ReiPan_AssistsFrame(void)\n{\n"
    body = '''unsigned long long g_ukur_ns[kUkurCount];

static void UkurFrame()
{
    static unsigned long long since;
    static int frames;
    const unsigned long long now = SDL_GetTicksNS();
    frames++;
    if (now - since < 2000000000ULL)
    {
        return;
    }
    if (since != 0 && ReiPan_WarpInGame() && ingame_wrk.plyr_wrk != nullptr)
    {
        const double per = 1.0e6 * frames;
        SDL_Log("[ukur] area %d | %.1f fps | hantu %.1f efek %.1f salju %.1f kain %.1f rambut %.1f ms",
                (int)GetPlyrAreaNo(), frames * 1.0e9 / (double)(now - since),
                g_ukur_ns[kUkurHantu] / per, g_ukur_ns[kUkurEfek] / per,
                g_ukur_ns[kUkurSalju] / per, g_ukur_ns[kUkurKain] / per,
                g_ukur_ns[kUkurRambut] / per);
        SDL_Log("[ukur2] ingame %.1f gambar %.1f ruang %.1f benda %.1f karakter %.1f bayang %.1f animasi %.1f cermin %.1f ms",
                g_ukur_ns[kUkurIngame] / per, g_ukur_ns[kUkurGambar] / per,
                g_ukur_ns[kUkurRuang] / per, g_ukur_ns[kUkurBenda] / per,
                g_ukur_ns[kUkurKarakter] / per, g_ukur_ns[kUkurBayang] / per,
                g_ukur_ns[kUkurAnimasi] / per, g_ukur_ns[kUkurCermin] / per);
        SDL_Log("[ukur3] urut %.1f lampu %.1f matriks %.1f mesh %.1f mesh2 %.1f warna %.1f cari %.1f tekstur %.1f kirim %.1f efekgbr %.1f langit %.1f cine %.1f ms",
                g_ukur_ns[kUkurUrut] / per,
                g_ukur_ns[kUkurLampu] / per,
                g_ukur_ns[kUkurMatriks] / per,
                g_ukur_ns[kUkurMesh] / per,
                g_ukur_ns[kUkurMesh2] / per,
                g_ukur_ns[kUkurWarna] / per,
                g_ukur_ns[kUkurCari] / per,
                g_ukur_ns[kUkurTekstur] / per,
                g_ukur_ns[kUkurKirim] / per,
                g_ukur_ns[kUkurEfekGbr] / per,
                g_ukur_ns[kUkurLangit] / per,
                g_ukur_ns[kUkurCine] / per);
    }
    since = now;
    frames = 0;
    for (int i = 0; i < kUkurCount; i++)
    {
        g_ukur_ns[i] = 0;
    }
}

'''
    src = src.replace(anchor, body + anchor + "    UkurFrame();\n")
    write(A, '#include <SDL3/SDL_log.h>\n' + src)
    print("patched:", A, "ukur")

# ---- distorsi hantu dan glow ruangan bisa diatur sendiri-sendiri -------------
if "g_fx_distorsi" not in read(H):
    write(H, read(H) + "\nextern int g_fx_distorsi, g_fx_glow;\n")

if "g_fx_distorsi" not in read(A):
    write(A, read(A) + """
int g_fx_distorsi = 1, g_fx_glow = 1;

#ifdef __ANDROID__
#include <jni.h>
extern "C" JNIEXPORT void JNICALL
Java_org_reipan_fatalframe3_ReiPanActivity_nativeSetFx(JNIEnv *, jclass, jboolean distort, jboolean glow)
{
    g_fx_distorsi = distort ? 1 : 0;
    g_fx_glow = glow ? 1 : 0;
}
#endif
""")
    print("patched:", A, "fx")


def include_assists(text):
    inc = '#include "reipan/debug/reipan_assists.h"'
    return text if inc in text else text.replace("#include", inc + "\n#include", 1)


# (file, fungsi pembungkus, panggilan gambar di dalamnya)
DRAW = "ReiPan_RendererDrawTexturedTriangles2D("
for path, func in [
    ("src/graphics/effect/effect_obj.c", "static void MakePartsDeformPacket("),
    ("src/graphics/effect/effect_oth.c", "static void EffDeformHostGrid("),
    ("src/graphics/effect/effect_oth.c", "static void SetDeformFanJitter(int type, float rate, u_char alp)\n{"),
    ("src/graphics/effect/effect_ene.c", "void EneDmgLargeHitMakePacket("),
]:
    text = read(path)
    eol = "\r\n" if "\r\n" in text else "\n"
    at = text.find("\n" + func.replace("\n", eol))
    # definisi, bukan deklarasi
    while at >= 0 and text.find(";", at) < text.find("{", at):
        at = text.find("\n" + func.replace("\n", eol), at + 1)
    call = text.find(DRAW, at)
    if at < 0 or call < 0 or text.find(eol + "}", at) < call:
        sys.exit("ERROR: panggilan gambar distorsi tidak ditemukan di %s (%s)" % (path, func))
    if not text[:call].endswith("if (g_fx_distorsi) "):
        text = text[:call] + "if (g_fx_distorsi) " + text[call:]
        write(path, include_assists(text))
        print("patched:", path, "distorsi")

R = "src/reipan/rendering/reipan_renderer.cpp"
text = read(R)
mark = "if (!g_fx_glow) return;"
if mark not in text:
    at = text.find("\nvoid ReiPan_RendererDrawRoomGlow(const ReiPanRoomGlow *glow)")
    brace = text.find("{", at)
    if at < 0 or brace < 0:
        sys.exit("ERROR: ReiPan_RendererDrawRoomGlow tidak ditemukan di " + R)
    text = text[:brace + 1] + "\n    " + mark + text[brace + 1:]
    write(R, include_assists(text))
    print("patched:", R, "glow")
