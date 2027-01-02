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

# ---- pengukur waktu rinci ("[ukur]" dan "[rinci]" di reipan.log) --------------
# Tiap 2 detik saat bermain.  Waktu tiap bagian adalah waktu MILIKNYA SENDIRI
# (bagian di dalamnya sudah dikurangkan), jadi angkanya boleh dijumlahkan.
# "rinci" diurutkan dari yang termahal: nama=ms per frame(jumlah panggilan).
import re

G = "src/graphics/graph3d/gra3dSGD.c"
M = "src/reipan/rendering/reipan_graph3d.cpp"
MC = "src/ingame/map/MapCtrl.c"
MP = "src/ingame/map/MapPut.c"
POINTS = [
    ("logika", "src/ingame/ingame.c", "int IngameMain("),
    ("gambar_lain", "src/ingame/ingame.c", "void IngameDrawSub("),
    ("hantu_ai", "src/ingame/enemy/ene_main.c", "void EnemyMain("),
    ("efek", "src/graphics/effect/effect.c", "void EffectControl("),
    ("salju", "src/graphics/effect/effect_oth.c", "void EffMapPartDraw("),
    ("kain", "src/graphics/motion/motion.c", "void ClothMotion::Calc("),
    ("rambut", "src/graphics/motion/motion.c", "void ShpPhysicsMotion::Calc("),
    ("animasi", "src/graphics/game_model.c", "void GameModel::UpdateMatrix("),
    ("cermin", "src/graphics/graph3d/gra3dMirror.c", "static void gra3dDrawMirrorView("),
    ("ruang_lain", "src/ingame/map/MapDraw.c", "void MapDrawRooms("),
    ("lampu_ruang", "src/ingame/map/MapDraw.c", "static void MapDrawSetRoomLight("),
    ("benda_lain", MP, "void MapPutDraw("),
    ("benda_urut", MP, "static MAP_PUT *MapPutSort("),
    ("benda_lampu", MP, "static int MapPutSetLight("),
    ("benda_lampu2", MP, "static void MapPutLightPush("),
    ("benda_lampu3", MP, "static void MapPutLightPop("),
    ("karakter_lain", MC, "void MapDrawChars("),
    ("bayang", MC, "static void MapDrawPlyrShadow("),
    ("terap_lampu", "src/graphics/graph3d/gra3d.c", "void gra3dApplyLight("),
    ("sgd_jelajah", G, "void _gra3dDrawSGD("),
    ("sgd_unit", G, "static void SgSortUnitPrim("),
    ("sgd_unit_post", G, "static void SgSortUnitPrimPost("),
    ("sgd_material", G, "static void SetMaterialDataVU("),
    ("sgd_koordinat", G, "static void _SetCoordData("),
    ("sgd_pilih_lampu", G, "static void SelectLight("),
    ("sgd_kotak", G, "static int CheckBoundingBox("),
    ("mesh_ruang_lain", M, "void ReiPan_Graph3dDrawPresetMesh("),
    ("mesh_gerak_lain", M, "void DrawRuntimeMesh("),
    ("mesh_post", M, "void ReiPan_Graph3dDrawRuntimeMeshPost("),
    ("warna_ruang", M, "void BuildPresetVertexColors("),
    ("warna_gerak", M, "void BuildRuntimeVertexColors("),
    ("lampu_gpu", M, "int BuildFragmentLightState("),
    ("cari_tekstur", M, "const void *ResolveResidentTexture("),
    ("cari_geometri", M, "bool FindResidentPresetUnit("),
    ("urai_geometri", M, "bool BuildPresetStaticGeometry("),
    ("kirim_biasa", M, "void DrawIndexedFallback("),
    ("kirim_tetap", "src/reipan/rendering/reipan_renderer.cpp",
     "int ReiPan_RendererDrawResidentMesh("),
]

# Panggilan di dalam IngameDrawSub, untuk memecah "gambar_lain".
CALLS = [
    ("g_muat_peta", "MapLoadCheckLoadNow();"),
    ("g_langit", "EffSoraDraw();"),
    ("g_morph_ruang", "IngameDrawRoomMorph();"),
    ("g_peta", "MapDrawAll();"),
    ("g_adegan", "CineDraw();"),
    ("g_kirim_font", "FontTexSendVram();"),
    ("g_snapshot_peta", "MapSnapUpdate(ingame_wrk.plyr_wrk->pos);"),
    ("g_efek_layar", "EffectDrawMain(skip & 0x2000);"),
    ("g_lilin", "GetCandleControl()->Draw();"),
    ("g_kedip_hantu", "EneBlinkCapture();"),
    ("g_radio_teks", "RadioDraw();"),
    ("g_salin_buffer", "EffectOthBufCopy();"),
]


def definition_brace(text, sig):
    """Posisi '{' definisi sig (deklarasi yang berakhir ';' dilewati)."""
    for m in re.finditer("^" + re.escape(sig), text, re.M):
        brace = text.find("{", m.end())
        if brace >= 0 and ";" not in text[m.end():brace]:
            return brace
    return -1


found = []
for name, path, sig in POINTS:
    text = read(path)
    mark = "ReiPanUkur ukur_(kUkur_%s);" % name
    if mark not in text:
        brace = definition_brace(text, sig)
        if brace < 0:
            print("PERINGATAN: titik ukur %s dilewati (%s)" % (name, path))
            continue
        text = text[:brace + 1] + "\n    " + mark + text[brace + 1:]
        inc = '#include "reipan/debug/reipan_assists.h"'
        if inc not in text:
            at = re.search(r"^#include", text, re.M).start()
            text = text[:at] + inc + "\n" + text[at:]
        write(path, text)
        print("patched:", path, name)
    found.append(name)

IG = "src/ingame/ingame.c"
text = read(IG)
begin = text.find("\nvoid IngameDrawSub(")
end = text.find("\n}\n", begin)
body = text[begin:end]
for name, call in CALLS:
    mark = "ReiPanUkur ukur_(kUkur_%s);" % name
    if mark not in body:
        line = re.compile(r"^( +)" + re.escape(call) + r"$", re.M)
        body, n = line.subn(lambda m: "%s{ %s %s }" % (m[1], mark, call), body)
        if n == 0:
            print("PERINGATAN: titik ukur %s dilewati" % name)
write(IG, text[:begin] + body + text[end:])
POINTS += [(name, None, None) for name, _ in CALLS]

# ---- optimasi: warna ruangan saat pencahayaan di GPU ("fragment-all") ---------
# Hasil gambar sama; hanya kerja ganda di CPU yang dibuang.
text = read(M)
anchor = "    /* The baked colour is three components; alpha stays"
fast = '''    /* ReiPan665: pencahayaan di GPU, jadi tulis warna sekali saja. */
    if (!g_dbg_nolighting && local_world != nullptr && vuvn_data != nullptr &&
        vuvn_desc != nullptr && fragment_lights != nullptr &&
        (fragment_lights->config[2] & REIPAN_VU1_TERM_DIRECTIONAL) != 0)
    {
        const float alpha =
            Ps2AlphaFloat(fragment_lights->directional_diffuse[0][3]);
        const bool monotone = gra3dIsMonotoneDrawEnable() != 0;
        colors.resize((size_t)vertex_count * 4);
        float *out = colors.data();
        for (int i = 0; i < vertex_count; i++, out += 4)
        {
            float r = c != nullptr ? c[i * 3 + 0] : 0.0f;
            float g = c != nullptr ? c[i * 3 + 1] : 0.0f;
            float b = c != nullptr ? c[i * 3 + 2] : 0.0f;
            if (monotone)
            {
                r = g = b = (r + g + b) / 3.0f;
            }
            out[0] = Ps2ColorFloat(r);
            out[1] = Ps2ColorFloat(g);
            out[2] = Ps2ColorFloat(b);
            out[3] = alpha;
        }
        return;
    }

'''
push = '''            for (int j = 0; j < vertex_count; j++)
            {
                PushPresetColor(rgba, lit.data(), j);
            }
'''
bulk = '''            if (!g_dbg_flatcolor && lit.size() >= (size_t)vertex_count * 4)
            {
                /* ReiPan665: salin satu blok, bukan satu angka per kali. */
                rgba.insert(rgba.end(), lit.data(),
                            lit.data() + (size_t)vertex_count * 4);
            }
            else
            {
                for (int j = 0; j < vertex_count; j++)
                {
                    PushPresetColor(rgba, lit.data(), j);
                }
            }
'''
if "ReiPan665: pencahayaan di GPU" not in text:
    if text.count(anchor) == 1 and text.count(push) == 1:
        text = text.replace(anchor, fast + anchor).replace(push, bulk)
        write(M, text)
        print("patched:", M, "optimasi warna ruangan")
    else:
        print("PERINGATAN: optimasi warna ruangan dilewati")

H = "src/reipan/debug/reipan_assists.h"
head = read(H)
if "REIPAN_UKUR_H" not in head:
    ids = "".join("    kUkur_%s,\n" % n for n, _, _ in POINTS)
    write(H, head + '''
#ifndef REIPAN_UKUR_H
#define REIPAN_UKUR_H
#include <SDL3/SDL_timer.h>
enum
{
''' + ids + '''    kUkurCount
};
extern unsigned long long g_ukur_ns[kUkurCount];
extern unsigned int g_ukur_calls[kUkurCount];
struct ReiPanUkur;
extern thread_local ReiPanUkur *g_ukur_top;
struct ReiPanUkur
{
    int which;
    unsigned long long from, child;
    ReiPanUkur *parent;
    explicit ReiPanUkur(int w)
        : which(w), from(SDL_GetTicksNS()), child(0), parent(g_ukur_top)
    {
        g_ukur_top = this;
    }
    ~ReiPanUkur()
    {
        const unsigned long long total = SDL_GetTicksNS() - from;
        g_ukur_ns[which] += total - child;
        g_ukur_calls[which]++;
        if (parent != nullptr)
        {
            parent->child += total;
        }
        g_ukur_top = parent;
    }
};
#endif
''')

src = read(A)
if "g_ukur_ns" not in src:
    anchor = "void ReiPan_AssistsFrame(void)\n{\n"
    names = ", ".join('"%s"' % n for n, _, _ in POINTS)
    body = '''unsigned long long g_ukur_ns[kUkurCount];
unsigned int g_ukur_calls[kUkurCount];
thread_local ReiPanUkur *g_ukur_top;

static int UkurMhz()
{
    int khz = 0;
#ifdef __ANDROID__
    char path[96];
    snprintf(path, sizeof(path),
             "/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq",
             sched_getcpu());
    FILE *f = fopen(path, "r");
    if (f != nullptr)
    {
        if (fscanf(f, "%d", &khz) != 1)
        {
            khz = 0;
        }
        fclose(f);
    }
#endif
    return khz / 1000;
}

static void UkurFrame()
{
    static const char *const kName[kUkurCount] = {''' + names + '''};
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
        int order[kUkurCount];
        double sum = 0.0;
        for (int i = 0; i < kUkurCount; i++)
        {
            sum += g_ukur_ns[i] / per;
            int j = i;
            for (; j > 0 && g_ukur_ns[order[j - 1]] < g_ukur_ns[i]; j--)
            {
                order[j] = order[j - 1];
            }
            order[j] = i;
        }
        SDL_Log("[ukur] area %d | %.1f fps | cpu %d MHz | lampu %d | terukur %.1f ms",
                (int)GetPlyrAreaNo(), frames * 1.0e9 / (double)(now - since),
                UkurMhz(), ReiPan_RendererGetLightingMode(), sum);
        char line[2000];
        int used = 0;
        for (int k = 0; k < kUkurCount && used < (int)sizeof(line) - 64; k++)
        {
            const int i = order[k];
            if (g_ukur_ns[i] / per < 0.1)
            {
                break;
            }
            used += snprintf(line + used, sizeof(line) - used, " %s=%.1f(%u)",
                             kName[i], g_ukur_ns[i] / per,
                             g_ukur_calls[i] / (unsigned int)frames);
        }
        if (used > 0)
        {
            SDL_Log("[rinci]%s", line);
        }
    }
    since = now;
    frames = 0;
    for (int i = 0; i < kUkurCount; i++)
    {
        g_ukur_ns[i] = 0;
        g_ukur_calls[i] = 0;
    }
}

'''
    src = src.replace(anchor, body + anchor + "    UkurFrame();\n")
    write(A, '#include <SDL3/SDL_log.h>\n#include <stdio.h>\n'
             '#include "reipan/rendering/reipan_renderer.h"\n' + src)
    print("patched:", A, "ukur,", len(found), "dari", len(POINTS) - len(CALLS), "titik utama")

# ---- optimasi: tekstur font tidak dikirim ulang kalau tidak berubah ----------
# Game PS2 mengirim semua tekstur font ke VRAM tiap frame.  Di sini dilewati
# selama sumbernya DAN isi VRAM tujuannya masih persis sama (dicek lewat hash),
# jadi kalau ada yang menimpa area itu, font langsung dikirim lagi.
GS = "src/reipan/gs/reipan_gs.cpp"
FONT = "src/graphics/graph2d/font.c"
gs = read(GS)
font = read(FONT)
state_at = "void ReiPan_GsClear(void)\n{"
hook_at = "    g_first_upload_done = true;\n    if (g_upload_observer != nullptr)"
tail_at = "uint64_t ReiPan_GetTextureHash(sceGsTex0 *tex0)\n{"
send = "    PK4SendVram(ReiPan_GetHostPointer(FONT_TEX_ADRS), 0, -1, -1);\n"
if "ReiPan_GsFontCached" not in gs:
    if all(gs.count(a) == 1 for a in (state_at, hook_at, tail_at)) and font.count(send) == 1:
        gs = gs.replace(state_at, '''/* ReiPan665: area VRAM yang ditulis kiriman font. */
static std::vector<std::pair<int, int>> g_font_spans;
static bool g_font_recording = false;
static uint64_t g_font_signature = 0;

''' + state_at)
        # Area yang dicatat sengaja dilebihkan: semua halaman GS 8 KB yang
        # mungkin tersentuh oleh persegi unggahan ini.
        gs = gs.replace(hook_at, '''    if (g_font_recording)
    {
        const int psm = (int)image_load->bitbltbuf.DPSM;
        int page_w = 64;
        int page_h = 32;
        if (psm == ReiPan::GS::PSMCT16 || psm == ReiPan::GS::PSMCT16S)
        {
            page_h = 64;
        }
        else if (psm == ReiPan::GS::PSMT8)
        {
            page_w = 128;
            page_h = 64;
        }
        else if (psm == ReiPan::GS::PSMT4)
        {
            page_w = 128;
            page_h = 128;
        }
        const int across = std::max(
            1, ((int)image_load->bitbltbuf.DBW * 64 + page_w - 1) / page_w);
        const int down = ((int)image_load->trxpos.DSAY +
                          (int)image_load->trxreg.RRH + page_h - 1) / page_h;
        const int from = (int)image_load->bitbltbuf.DBP * 256;
        const int to = std::min(from + (across * down + 1) * 8192,
                                (int)ReiPan::GS::kGsVramSize);
        if (from >= 0 && from < to)
        {
            g_font_spans.push_back({from, to - from});
        }
    }

''' + hook_at)
        gs = gs.replace(tail_at, '''static uint64_t FontSignature(const void *source, int size)
{
    uint64_t hash = HashBytes(static_cast<const uint8_t *>(source), size, 0);
    for (const auto &span : g_font_spans)
    {
        hash = HashBytes(&ReiPan::GS::gsHelper.mem_[(size_t)span.first],
                         span.second, hash);
    }
    return hash;
}

int ReiPan_GsFontCached(const void *source, int size)
{
    return !g_font_spans.empty() &&
                   FontSignature(source, size) == g_font_signature
               ? 1
               : 0;
}

void ReiPan_GsFontRecord(const void *source, int size, int begin)
{
    if (begin != 0)
    {
        g_font_spans.clear();
        g_font_recording = true;
        return;
    }
    g_font_recording = false;
    g_font_signature = FontSignature(source, size);
}

''' + tail_at)
        font = font.replace(send, '''    const void *pack = ReiPan_GetHostPointer(FONT_TEX_ADRS);
    const int size = 0x703b0; /* FONT_TEX_PK4, ukuran setelah di-decode */
    if (ReiPan_GsFontCached(pack, size))
    {
        return;
    }
    ReiPan_GsFontRecord(pack, size, 1);
    PK4SendVram(ReiPan_GetHostPointer(FONT_TEX_ADRS), 0, -1, -1);
    ReiPan_GsFontRecord(pack, size, 0);
''')
        font = re.sub(r"^void FontTexSendVram\(void\)\n\{",
                      'extern "C" int ReiPan_GsFontCached(const void *source, int size);\\n'
                      'extern "C" void ReiPan_GsFontRecord(const void *source, int size,\\n'
                      '                                    int begin);\\n\\n'
                      "void FontTexSendVram(void)\\n{", font, count=1, flags=re.M)
        decl = "void ReiPan_GsClear(void)\\n{"
        gs = gs.replace(decl, decl, 1)
        write(GS, gs)
        write(FONT, font)
        print("patched: cache tekstur font")
    else:
        print("PERINGATAN: cache tekstur font dilewati")
