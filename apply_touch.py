#!/usr/bin/env python3
"""Adds the on-screen DualShock to the Android build.

Run from the repo root, after android-port/apply.py:
    python3 touch/apply_touch.py
"""
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def put(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(os.path.join(HERE, src), dst)
    print("copied:", dst)


def patch(path, old, new):
    s = open(path, encoding="utf-8").read()
    if new in s:
        print("already patched:", path)
        return
    if s.count(old) != 1:
        sys.exit("ERROR: expected 1 match in %s, found %d for:\n%s" % (path, s.count(old), old))
    open(path, "w", encoding="utf-8").write(s.replace(old, new))
    print("patched:", path)


put("reipan_touch.h", "src/reipan/io/reipan_touch.h")
put("reipan_touch_android.cpp", "src/reipan/io/reipan_touch_android.cpp")
put("ReiPanActivity.java",
    "android/app/src/main/java/org/reipan/fatalframe3/ReiPanActivity.java")

I = "src/reipan/io/reipan_input.cpp"

# the header
patch(I,
      '#include "reipan_paths.h"\n',
      '#include "reipan_paths.h"\n#include "reipan_touch.h"\n')

# no keyboard on the touch build: its bindings (WASD, arrows, ...) read nothing
patch(I,
      "    case REIPAN_SRC_KEY:\n"
      "        return KeyDown(keys, src->code) ? REIPAN_SRC_FULL : 0;\n",
      "    case REIPAN_SRC_KEY:\n"
      "#ifdef __ANDROID__\n"
      "        return 0;\n"
      "#else\n"
      "        return KeyDown(keys, src->code) ? REIPAN_SRC_FULL : 0;\n"
      "#endif\n")

# the touch pad's buttons count as a held button
patch(I,
      "static int ButtonHeldRaw(int index, const bool *keys)\n{\n    int i;\n\n",
      "static int ButtonHeldRaw(int index, const bool *keys)\n{\n    int i;\n\n"
      "    if (ReiPan_TouchButtonHeld(index) != 0)\n    {\n        return 1;\n    }\n\n")

# ...at full pressure
patch(I,
      "    if (ReiPan_MenuMouseHeld(index) != 0)\n        return 255;\n    EnsureBindings();\n",
      "    if (ReiPan_MenuMouseHeld(index) != 0)\n        return 255;\n"
      "    if (ReiPan_TouchButtonHeld(index) != 0)\n        return 255;\n    EnsureBindings();\n")

# the touch sticks join the gamepad and key sticks: the biggest push wins
patch(I,
      "    return (unsigned char)((AbsInt(analog_value - 127) >= AbsInt(digital_value - 127))\n"
      "                               ? analog_value\n"
      "                               : digital_value);\n}\n",
      "    int best = (AbsInt(analog_value - 127) >= AbsInt(digital_value - 127))\n"
      "                   ? analog_value\n"
      "                   : digital_value;\n"
      "    const int touch_value = ReiPan_TouchStickValue(index);\n"
      "    if (AbsInt(touch_value - 127) > AbsInt(best - 127))\n    {\n        best = touch_value;\n    }\n"
      "    return (unsigned char)best;\n}\n")

# the RmlUi menus read SDL key events: tell the touch pad when one holds the controls
patch(I,
      "void ReiPan_InputSetMenuSuppressed(int suppressed)\n{\n"
      "    s_menu_suppressed = suppressed != 0 ? 1 : 0;\n    ApplySuppression();\n}\n",
      "void ReiPan_InputSetMenuSuppressed(int suppressed)\n{\n"
      "    s_menu_suppressed = suppressed != 0 ? 1 : 0;\n    ApplySuppression();\n}\n\n"
      "int ReiPan_InputMenuHeld(void)\n{\n    return s_menu_suppressed;\n}\n")

# ---- no PC overlay on the touch build ---------------------------------------
# The ImGui menu bar (Settings / Assists / Debug) holds the keyboard, mouse and
# PC window settings.  There is no keyboard or mouse here, so the bar never
# draws and reads as hidden.
U = "src/reipan/reipan_ui/reipan_ui.cpp"
patch(U,
      "void DrawMainMenuBar()\n{\n    if (!g_show_main_menu_bar)\n",
      "void DrawMainMenuBar()\n{\n"
      "#ifdef __ANDROID__\n    return;\n#endif\n"
      "    if (!g_show_main_menu_bar)\n")
patch(U,
      "bool MainMenuBarVisible()\n{\n    return g_show_main_menu_bar;\n}\n",
      "bool MainMenuBarVisible()\n{\n"
      "#ifdef __ANDROID__\n    return false;\n#else\n    return g_show_main_menu_bar;\n#endif\n}\n")

# Mouse look never captures the pointer on the touch build.
G = "src/reipan/io/reipan_game_mouse.cpp"
patch(G,
      "    SetCapture(g_look_requested && g_set.look && g_available &&\n"
      "               !ReiPanUi::MainMenuBarVisible());\n",
      "#ifdef __ANDROID__\n    SetCapture(0);\n#else\n"
      "    SetCapture(g_look_requested && g_set.look && g_available &&\n"
      "               !ReiPanUi::MainMenuBarVisible());\n#endif\n")

# ---- defaults for a phone (Helio G99 class), kept as defaults ----------------
# Changed in the table itself, not after the file is read: a reipan.ini, or the
# options page, still decides.  A phone panel is ~4x the PS2's pixels, so the
# picture is drawn at PS2 density x 1.5 (960x672) and upscaled; the soft-shadow
# filter and the per-pixel film grain are the two costliest extras.
C = "src/reipan/reipan_config.cpp"
patch(C,
      "        /* .render_mode       = */ REIPAN_RENDER_RES_MATCH_WINDOW,\n"
      "        /* .render_scale      = */ 1.0f,\n",
      "#ifdef __ANDROID__\n"
      "        /* .render_mode       = */ REIPAN_RENDER_RES_NATIVE_PS2,\n"
      "        /* .render_scale      = */ 1.5f,\n"
      "#else\n"
      "        /* .render_mode       = */ REIPAN_RENDER_RES_MATCH_WINDOW,\n"
      "        /* .render_scale      = */ 1.0f,\n"
      "#endif\n")
patch(C,
      "        /* .shadow_filter     = */ REIPAN_SHADOW_FILTER_SOFT,\n",
      "#ifdef __ANDROID__\n"
      "        /* .shadow_filter     = */ REIPAN_SHADOW_FILTER_NONE,\n"
      "#else\n"
      "        /* .shadow_filter     = */ REIPAN_SHADOW_FILTER_SOFT,\n"
      "#endif\n")
patch(C,
      "        /* .film_grain        = */ REIPAN_FILM_GRAIN_NATIVE,\n",
      "#ifdef __ANDROID__\n"
      "        /* .film_grain        = */ REIPAN_FILM_GRAIN_PS2,\n"
      "#else\n"
      "        /* .film_grain        = */ REIPAN_FILM_GRAIN_NATIVE,\n"
      "#endif\n")

# ---- dynamic resolution: hold the frame rate by trading pixels ---------------
# The game runs at 30 fps.  When a scene (a ghost's effects, the finder) pushes
# the frame past that, the render size is lowered a step at a time, down to 50%
# of what was chosen; it is raised again only after a long clean run, and each
# failed attempt doubles the wait before the next.
R = "src/reipan/rendering/reipan_renderer.cpp"
patch(R,
      "float g_render_res_scale = 1.0f;\n",
      "float g_render_res_scale = 1.0f;\n"
      "#ifdef __ANDROID__\n"
      "/* Multiplier on the render size, moved by ReiPanAdaptResolution(). */\n"
      "float g_dyn_res = 1.0f;\n"
      "#endif\n")
patch(R,
      "    /* SDL_GPU has no query for this; 16384 is the floor across every backend\n",
      "#ifdef __ANDROID__\n"
      "    if (g_render_res_mode != REIPAN_RENDER_RES_MATCH_WINDOW && g_dyn_res < 0.999f)\n"
      "    {\n        w *= (double)g_dyn_res;\n        h *= (double)g_dyn_res;\n    }\n"
      "#endif\n"
      "    /* SDL_GPU has no query for this; 16384 is the floor across every backend\n")

adapt = r"""#ifdef __ANDROID__
// REIPAN_FF3_DYNRES_BEGIN
static void ReiPanAdaptResolution(void)
{
    static Uint64 last_ns    = 0;
    static Uint64 hold_until = 0;
    static Uint64 last_up    = 0;
    static Uint64 hold_ns    = 20ull * 1000000000ull;
    static float  ema_ms     = 33.3f;
    static int    slow       = 0;
    static int    fast       = 0;

    const Uint64 now = SDL_GetTicksNS();
    const Uint64 prev = last_ns;
    last_ns = now;

    if (g_render_res_mode == REIPAN_RENDER_RES_MATCH_WINDOW)
    {
        g_dyn_res = 1.0f;
        return;
    }
    if (prev == 0)
    {
        return;
    }

    const float ms = (float)(now - prev) / 1.0e6f;
    if (ms > 250.0f)
    {
        /* A load, a pause or a resize is not a slow frame. */
        slow = 0;
        fast = 0;
        return;
    }
    ema_ms += (ms - ema_ms) * 0.08f;

    static int perf_frames = 0;
    if (++perf_frames >= 300)
    {
        perf_frames = 0;
        if (ema_ms > 34.5f)
        {
            SDL_Log("ReiPan perf: %.1f ms/frame, dynamic resolution %.0f%%",
                    (double)ema_ms, (double)g_dyn_res * 100.0);
        }
    }

    if (ema_ms > 36.0f)
    {
        fast = 0;
        if (++slow >= 24 && g_dyn_res > 0.501f)
        {
            if (last_up != 0 && now - last_up < 15ull * 1000000000ull)
            {
                hold_ns = std::min<Uint64>(hold_ns * 2, 240ull * 1000000000ull);
            }
            g_dyn_res  = std::max(0.50f, g_dyn_res - 0.15f);
            hold_until = now + hold_ns;
            ema_ms     = 33.3f;
            slow       = 0;
            SDL_Log("ReiPan: dynamic resolution down to %.0f%%", (double)g_dyn_res * 100.0);
        }
    }
    else if (ema_ms < 35.5f)
    {
        slow = 0;
        if (++fast >= 400 && g_dyn_res < 0.999f && now > hold_until)
        {
            g_dyn_res  = std::min(1.0f, g_dyn_res + 0.10f);
            last_up    = now;
            hold_until = now + 15ull * 1000000000ull;
            fast       = 0;
            SDL_Log("ReiPan: dynamic resolution up to %.0f%%", (double)g_dyn_res * 100.0);
        }
    }
    else
    {
        slow = 0;
        fast = 0;
    }
}
// REIPAN_FF3_DYNRES_END
#endif

"""
patch(R,
      "void ReiPan_RendererEndFrame(void)\n{\n    bool presented;\n",
      adapt + "void ReiPan_RendererEndFrame(void)\n{\n    bool presented;\n")
patch(R,
      "    ReiPan_ProfilerBeginRenderer();\n\n    /* A malformed decoder path must not leave an unpublished vertex tail in\n",
      "    ReiPan_ProfilerBeginRenderer();\n"
      "#ifdef __ANDROID__\n    ReiPanAdaptResolution();\n    ReiPan_AndroidCountFrame();\n    if (ReiPan_AndroidTakeReload())\n        ReiPan_ConfigReload();\n#endif\n\n"
      "    /* A malformed decoder path must not leave an unpublished vertex tail in\n")

# ---- renderer: no frames while the app is in the background; fast cores ------
# Backgrounding the app destroys the surface; acquiring a swapchain texture
# for it afterwards crashes inside SDL (SIGSEGV in SDL_AcquireGPUSwapchainTexture).
# The game thread is one hot thread: keep it on the fast cores (Cortex-A76).
R = "src/reipan/rendering/reipan_renderer.cpp"
patch(R,
      '#include "../io/reipan_paths.h"\n',
      '#include "../io/reipan_paths.h"\n#include "../io/reipan_touch.h"\n')
patch(R,
      "bool PresentFrame(bool repeat, float geometry_t = -1.0f, bool visibility = false)\n{\n"
      "    const uint64_t acquire_start =",
      "bool PresentFrame(bool repeat, float geometry_t = -1.0f, bool visibility = false)\n{\n"
      "#ifdef __ANDROID__\n"
      "    struct ReiPanRenderScope\n    {\n"
      "        bool ok;\n"
      "        ReiPanRenderScope() : ok(ReiPan_AndroidRenderEnter() != 0) {}\n"
      "        ~ReiPanRenderScope()\n        {\n            if (ok)\n            {\n                ReiPan_AndroidRenderLeave();\n            }\n        }\n"
      "    } reipan_render_scope;\n"
      "    if (!reipan_render_scope.ok)\n    {\n        SDL_Delay(20);\n        return false;\n    }\n"
      "#endif\n"
      "    const uint64_t acquire_start =")
patch(R,
      "void ReiPan_RendererEndFrame(void)\n{\n    bool presented;\n    bool present_due;\n\n",
      "void ReiPan_RendererEndFrame(void)\n{\n    bool presented;\n    bool present_due;\n\n"
      "#ifdef __ANDROID__\n"
      "    {\n        static thread_local bool boosted = false;\n"
      "        if (!boosted)\n        {\n            boosted = true;\n            ReiPan_AndroidBoostThread();\n        }\n    }\n"
      "#endif\n")


# ---- /storage/emulated/0/FatalFrame3: log, settings, saves and the disc ----------
# The folder is the player's own: the log (reipan.log), reipan.ini and the memory
# card live there, and a disc image dropped in it is found before anything else.
# Needs "All files access"; without it the app falls back to its private folder.
P = "src/reipan/io/reipan_paths.cpp"

patch(P, "#include <filesystem>\n",
      "#include <algorithm>\n#include <cctype>\n#include <filesystem>\n")

helpers_user = r"""#ifdef __ANDROID__
// REIPAN_FF3_FOLDER_BEGIN
const char *const kAppFolder = "/storage/emulated/0/FatalFrame3/";

/* The folder, created if need be, or an empty string when this app cannot write
 * there (no "All files access" yet).  Written to once to be sure. */
std::string WritableAppFolder()
{
    std::error_code ec;
    std::filesystem::create_directories(kAppFolder, ec);

    const std::string probe = std::string(kAppFolder) + ".write_test";
    SDL_IOStream *io = SDL_IOFromFile(probe.c_str(), "wb");
    if (io == nullptr)
    {
        return std::string();
    }
    SDL_CloseIO(io);
    std::filesystem::remove(probe, ec);
    return kAppFolder;
}

/* The settings and the card the app kept privately before, carried over the
 * one time the shared folder has none of its own. */
void CarryOverInternalData(const std::string &from_dir, const std::string &to_dir)
{
    struct Item
    {
        const char *name;
        bool        directory;
    };
    static const Item items[] = {
        {"reipan.ini", false},
        {"memcard", true},
    };

    for (const Item &item : items)
    {
        const std::filesystem::path from = std::filesystem::path(from_dir) / item.name;
        const std::filesystem::path to   = std::filesystem::path(to_dir) / item.name;
        std::error_code ec;

        if (std::filesystem::exists(to, ec) || !std::filesystem::exists(from, ec))
        {
            continue;
        }
        if (item.directory)
        {
            std::filesystem::copy(from, to, std::filesystem::copy_options::recursive, ec);
        }
        else
        {
            std::filesystem::copy_file(from, to, ec);
        }
    }
}
// REIPAN_FF3_FOLDER_END
#endif

"""
patch(P, "std::string ComputeUserDir()\n{\n", helpers_user + "std::string ComputeUserDir()\n{\n")

patch(P,
      "    std::error_code ec;\n    std::filesystem::create_directories(dir, ec);\n\n    MigrateLegacyUserData(dir);\n",
      "#ifdef __ANDROID__\n"
      "    if (!overridden)\n    {\n"
      "        const std::string shared = WritableAppFolder();\n"
      "        if (!shared.empty())\n        {\n"
      "            CarryOverInternalData(dir, shared);\n"
      "            dir = shared;\n"
      "        }\n"
      "        else\n        {\n"
      "            SDL_Log(\"ReiPan paths: %s is not writable yet (All files access?); \"\n"
      "                    \"keeping the log and settings in %s\", kAppFolder, dir.c_str());\n"
      "        }\n"
      "    }\n"
      "#endif\n\n"
      "    std::error_code ec;\n    std::filesystem::create_directories(dir, ec);\n\n    MigrateLegacyUserData(dir);\n")

finder = r"""#ifdef __ANDROID__
// REIPAN_FF3_ISO_BEGIN
/* A disc image sitting in the FatalFrame3 folder: the player's own place for
 * it, tried before anything found elsewhere. */
std::string FindAppFolderIso()
{
    std::vector<std::string> names;
    std::error_code          ec;

    for (const auto &entry : std::filesystem::directory_iterator(kAppFolder, ec))
    {
        std::error_code e2;
        if (!entry.is_regular_file(e2))
        {
            continue;
        }
        std::string ext = entry.path().extension().string();
        for (char &c : ext)
        {
            c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        }
        if (ext == ".iso" || ext == ".bin" || ext == ".img")
        {
            names.push_back(ForwardSlashes(entry.path().string()));
        }
    }
    std::sort(names.begin(), names.end());

    for (const std::string &name : names)
    {
        if (FindGameInImage(name, nullptr) == REIPAN_GAMEFILE_OK)
        {
            SDL_Log("ReiPan paths: found a disc image in %s: %s", kAppFolder, name.c_str());
            return name;
        }
    }
    return std::string();
}
// REIPAN_FF3_ISO_END
"""
patch(P,
      "#ifdef __ANDROID__\n/* A disc image kept anywhere on shared storage (Download, Documents, an SD\n",
      finder + "\n/* A disc image kept anywhere on shared storage (Download, Documents, an SD\n")

patch(P,
      "    scanned_at = now;\n    cached.clear();\n",
      "    scanned_at = now;\n    cached.clear();\n\n"
      "    cached = FindAppFolderIso();\n    if (!cached.empty())\n    {\n        return cached;\n    }\n")

patch(P,
      "    std::string sideloaded;\n    if (configured[0] == '\\0' || !HoldsGameFiles(configured))\n    {\n",
      "    std::string sideloaded = FindAppFolderIso();\n"
      "    if (!sideloaded.empty())\n    {\n        configured = sideloaded.c_str();\n    }\n"
      "    else if (configured[0] == '\\0' || !HoldsGameFiles(configured))\n    {\n")


# ---- cutscenes: the MPEG-2 decoder -------------------------------------------
# The movies are PS2 MPEG-2; without FFmpeg's decoder the picture stays black
# and only the sound plays.  The workflow builds a minimal static FFmpeg
# (mpeg2video, swscale, avutil) for arm64 and points REIPAN_ANDROID_FFMPEG_DIR
# at it; here CMake is told to use it where it would otherwise leave FFmpeg out.
K = "CMakeLists.txt"
patch(K,
      "if(REIPAN_HAVE_FFMPEG)\n    target_compile_definitions(ReiPan PRIVATE REIPAN_HAVE_FFMPEG=1)\n",
      """if(ANDROID AND DEFINED ENV{REIPAN_ANDROID_FFMPEG_DIR})
    set(_reipan_ff "$ENV{REIPAN_ANDROID_FFMPEG_DIR}")
    if(EXISTS "${_reipan_ff}/lib/libavcodec.a")
        set(REIPAN_HAVE_FFMPEG ON)
        set(FFMPEG_INCLUDE_DIR "${_reipan_ff}/include")
        foreach(_lib avcodec swscale avutil)
            if(NOT TARGET ${_lib})
                add_library(${_lib} STATIC IMPORTED GLOBAL)
                set_target_properties(${_lib} PROPERTIES
                    IMPORTED_LOCATION "${_reipan_ff}/lib/lib${_lib}.a")
            endif()
        endforeach()
        set_target_properties(avcodec swscale PROPERTIES INTERFACE_LINK_LIBRARIES avutil)
        message(STATUS "FFmpeg for Android: ${_reipan_ff}")
    endif()
endif()

# Without the decoder every cutscene is sound over a black screen: stop the
# build here instead of shipping such an APK.
if(ANDROID AND NOT REIPAN_HAVE_FFMPEG)
    message(FATAL_ERROR "FFmpeg for Android not found (REIPAN_ANDROID_FFMPEG_DIR='$ENV{REIPAN_ANDROID_FFMPEG_DIR}'); cutscenes would be black.")
endif()

if(REIPAN_HAVE_FFMPEG)
    target_compile_definitions(ReiPan PRIVATE REIPAN_HAVE_FFMPEG=1)
""")


# ---- the Options page on a phone ---------------------------------------------
# - No "Window" choice: on a phone the game always fills the screen, and a
#   windowed/borderless switch only invites the wrong answer.
# - A one-tap "Brighter picture" under the picture controls, for a dim panel.
#   It only raises Brightness (above 1.00 is brighter, 1.00 is untouched); the
#   other three sliders keep whatever they are set to.
import glob

_options = glob.glob("src/**/reipan_rml_options.cpp", recursive=True)
if len(_options) != 1:
    sys.exit("ERROR: expected one reipan_rml_options.cpp, found %d" % len(_options))
OPT = _options[0]

window_row = (
    '    rows.push_back(Choice(\n'
    '        "Window", Fixed("A window on the desktop, or the whole screen. Alt+Enter "\n'
    '                        "switches too."),\n'
    '        {"Windowed", "Borderless fullscreen"},\n'
    '        [] { return ReiPan_RendererGetWindowMode(); },\n'
    '        [](int mode) { ReiPan_RendererSetWindowMode(mode); }));\n')
patch(OPT, window_row, "#ifndef __ANDROID__\n" + window_row + "#endif\n")

reset_row = (
    '    rows.push_back(Action(\n'
    '        "Reset picture", Fixed("All four back to 1.00, which skips the pass."),\n'
    '        "Reset", [] { ReiPan_RendererSetGrade(1.0f, 1.0f, 1.0f, 1.0f); }));\n')
brighter = (
    '#ifdef __ANDROID__\n'
    '    rows.push_back(Action(\n'
    '        "Brighter picture",\n'
    '        Fixed("For a dim phone screen: sets Brightness to 1.50 and leaves the "\n'
    '              "other three as they are. Fine-tune with the sliders above."),\n'
    '        "Apply", [] {\n'
    '            float g[4] = {1.0f, 1.0f, 1.0f, 1.0f};\n'
    '            ReiPan_RendererGetGrade(&g[0], &g[1], &g[2], &g[3]);\n'
    '            ReiPan_RendererSetGrade(1.5f, g[1], g[2], g[3]);\n'
    '        }));\n'
    '#endif\n')
patch(OPT, reset_row, reset_row + brighter)


# ---- cutscenes fill the screen ------------------------------------------------
# movie.c blits the video as one 0..640 x 0..448 sprite, and the renderer then
# shrinks every 2D sprite back to 4:3 (bars on a wide phone).  A video quad that
# covers the whole frame skips that shrink, so it spans the screen.
#
# Only a quad that fills the frame and stays inside it counts: the map sky also
# plays a movie, but its geometry reaches past 640 on purpose and is mapped out
# to the window by the shrink, so it is left alone.
#
# kMovieFit picks how the picture fills the screen:
#   0  stretch to the screen's own shape (no bars; faces are widened on a 20:9 phone)
#   1  fill and crop: the picture keeps its proportions and the top and bottom
#      are trimmed
#   2  as the game draws it (4:3 with bars)
R = "src/reipan/rendering/reipan_renderer.cpp"

movie_helpers = r"""#ifdef __ANDROID__
/* How a cutscene fills a phone screen: 0 stretch, 1 fill and crop, 2 as drawn. */
constexpr int kMovieFit = 0;

/* movie.c's full-frame blit: a quad over the whole 640x448 frame and no more. */
bool MovieFillsFrame(const float *xy)
{
    if (kMovieFit == 2 || xy == nullptr)
    {
        return false;
    }

    float x0 = xy[0];
    float x1 = xy[0];
    float y0 = xy[1];
    float y1 = xy[1];
    for (int i = 1; i < 4; i++)
    {
        x0 = std::min(x0, xy[i * 2 + 0]);
        x1 = std::max(x1, xy[i * 2 + 0]);
        y0 = std::min(y0, xy[i * 2 + 1]);
        y1 = std::max(y1, xy[i * 2 + 1]);
    }

    const float w = (float)kLogicalWidth;
    const float h = (float)kLogicalHeight;
    return x0 <= 4.0f && y0 <= 4.0f && x1 >= w - 4.0f && y1 >= h - 4.0f &&
           x0 >= -4.0f && y0 >= -4.0f && x1 <= w + 4.0f && y1 <= h + 4.0f;
}

/* The quad is in frame clip space and is queued without the 4:3 shrink, so it
 * spans the whole target.  Fill-and-crop grows it about the centre until the
 * short side is covered: the picture then keeps its proportions. */
void FitMovieQuad(SpriteVertex *vertices)
{
    if (kMovieFit != 1)
    {
        return;
    }
    for (int i = 0; i < 4; i++)
    {
        vertices[i].position[0] *= g_view_extend_y;
        vertices[i].position[1] *= g_view_extend_x;
    }
}
#endif

"""
patch(R,
      "/*\n * The GS SCISSOR box, converted to swapchain pixels for one draw.",
      movie_helpers + "/*\n * The GS SCISSOR box, converted to swapchain pixels for one draw.")

quad_old = (
    "    g_quad_raw_alpha = raw_alpha;\n"
    "    QueueQuad(texture, tex_width, tex_height, vertices,\n"
    "              true, repeat_uv, min_linear, mag_linear, DRAW_SOURCE_GENERIC,\n"
    "              depth_test, depth_compare, clip_z_reversed);\n"
    "    g_quad_raw_alpha = false;\n"
    "}\n")
quad_new = (
    "    g_quad_raw_alpha = raw_alpha;\n"
    "#ifdef __ANDROID__\n"
    "    bool keep_frame_aspect = true;\n"
    "    if (video_draw && MovieFillsFrame(xy))\n"
    "    {\n"
    "        FitMovieQuad(vertices);\n"
    "        keep_frame_aspect = false;\n"
    "    }\n"
    "    QueueQuad(texture, tex_width, tex_height, vertices,\n"
    "              keep_frame_aspect, repeat_uv, min_linear, mag_linear,\n"
    "              DRAW_SOURCE_GENERIC, depth_test, depth_compare, clip_z_reversed);\n"
    "#else\n"
    "    QueueQuad(texture, tex_width, tex_height, vertices,\n"
    "              true, repeat_uv, min_linear, mag_linear, DRAW_SOURCE_GENERIC,\n"
    "              depth_test, depth_compare, clip_z_reversed);\n"
    "#endif\n"
    "    g_quad_raw_alpha = false;\n"
    "}\n")
patch(R, quad_old, quad_new)



# ---- a real fullscreen window on the phone: no notch strip, no system bars ----
# The window used to be created as a plain resizable one and only asked to go
# fullscreen afterwards, which SDL on Android answers with a window the size of
# what is left once the status bar and the camera cut-out are taken out (e.g.
# 1532x672 on a 1612x720 panel), logged as "windowed".  Created with
# SDL_WINDOW_FULLSCREEN, SDL treats it as fullscreen from the first frame: the
# bars are hidden, the cut-out mode is applied and the surface is the whole
# panel.  The window mode is borderless whatever reipan.ini says, because a
# phone has no desktop to float a window on.
R = "src/reipan/rendering/reipan_renderer.cpp"
patch(R,
      "        SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIGH_PIXEL_DENSITY);\n"
      "    if (g_window == nullptr)\n    {\n        LogSdlError(\"SDL_CreateWindow\");\n",
      "#ifdef __ANDROID__\n"
      "        SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIGH_PIXEL_DENSITY | SDL_WINDOW_FULLSCREEN);\n"
      "#else\n"
      "        SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIGH_PIXEL_DENSITY);\n"
      "#endif\n"
      "    if (g_window == nullptr)\n    {\n        LogSdlError(\"SDL_CreateWindow\");\n")
patch(R,
      "     * final size rather than at the windowed one and immediately resized. */\n"
      "    ApplyWindowMode();\n",
      "     * final size rather than at the windowed one and immediately resized. */\n"
      "#ifdef __ANDROID__\n"
      "    g_window_mode = REIPAN_WINDOW_MODE_BORDERLESS;\n"
      "#endif\n"
      "    ApplyWindowMode();\n")


# ---- louder audio, and a brighter picture without touching the phone ----------
# reipan_audio_boost.cpp puts a gain plus a soft limiter on every playback device
# the game opens.  It is reached by wrapping the two SDL calls that open one at
# link time, so no game source file changes.
put("reipan_audio_boost.cpp", "src/reipan/io/reipan_audio_boost.cpp")
patch("CMakeLists.txt",
      'else()\n    target_compile_options(ReiPan PRIVATE -include "${REIPAN_PREFIX_HEADER}")\nendif()\n',
      'else()\n    target_compile_options(ReiPan PRIVATE -include "${REIPAN_PREFIX_HEADER}")\nendif()\n'
      'if(ANDROID)\n'
      '    target_link_options(ReiPan PRIVATE\n'
      '        -Wl,--wrap=SDL_OpenAudioDeviceStream -Wl,--wrap=SDL_OpenAudioDevice)\n'
      'endif()\n')

# The game's picture is dim on a phone panel.  A picture left at its defaults
# (all four grade values at 1.0) starts 25% brighter; the output pass that this
# turns on is one full-screen draw.  Options > Display has the slider, and a
# "Brighter picture" button for more.
patch("src/reipan/reipan_config.cpp",
      '    ReadFloat("grade", "saturation", &r->grade_saturation);\n',
      '    ReadFloat("grade", "saturation", &r->grade_saturation);\n'
      '#ifdef __ANDROID__\n'
      '    if (r->grade_brightness == 1.0f && r->grade_contrast == 1.0f &&\n'
      '        r->grade_gamma == 1.0f && r->grade_saturation == 1.0f)\n    {\n'
      '        r->grade_brightness = 1.25f;\n    }\n'
      '#endif\n')


# ---- Options > Cheats -----------------------------------------------------------
# A tab in the game's own options screen.  "Unlock everything" calls what the
# Assists menu of the debug bar calls (reipan/debug/reipan_assists.cpp), which the
# Android build no longer shows.  The two buttons act once, through the game's own
# functions (player.h: PlyrSetHp / PlyrGetHpMax; item.h: ItemSetNum / item_dat), so
# nothing is held or rewritten every frame.
O = "src/reipan/reipan_ui/reipan_rml_options.cpp"
patch(O,
      '#include "outgame/option.h"             // GetOptionWrk, OptionInit, OptionApplySound\n',
      '#include "outgame/option.h"             // GetOptionWrk, OptionInit, OptionApplySound\n'
      '#include "ingame/ingame_wrk.h"          // ingame_wrk.plyr_wrk\n'
      '#include "ingame/plyr/player.h"         // PlyrSetHp, PlyrGetHpMax\n'
      '#include "ingame/item/prg/item.h"       // ItemSetNum, item_dat\n')
patch(O,
      '#include "../io/reipan_input.h"\n#include "../reipan_config.h"\n',
      '#include "../io/reipan_input.h"\n#include "../debug/reipan_assists.h"\n#include "../reipan_config.h"\n')
patch(O,
      "void BuildPages()\n{\n",
      '''Page CheatsPage()
{
    Page page{"cheats", "Cheats", {}};
    std::vector<Row> &rows = page.rows;

    rows.push_back(Toggle(
        "Unlock everything",
        Fixed("As a fully played save: every difficulty, the start menu on "
              "New Game, every bonus-shop entry bought (costumes, accessories, "
              "gallery pictures, lenses and camera functions), both gallery "
              "movies and every extra-mission group. It is put back every "
              "frame while On, since each game start wipes it; a save made "
              "meanwhile keeps it. Turning it Off leaves what is set."),
        [] { return ReiPan_AssistsUnlockAll() != 0; },
        [](bool value) { ReiPan_AssistsSetUnlockAll(value ? 1 : 0); }));

    rows.push_back(Toggle(
        "Infinite health",
        Fixed("Every player is put back to full HP at the start of every frame. Hits still play their reaction."),
        [] { return ReiPan_Cheat(kCheatHealth) != 0; },
        [](bool value) { ReiPan_SetCheat(kCheatHealth, value ? 1 : 0); }));

    rows.push_back(Toggle(
        "Infinite flashes",
        Fixed("The flash count is refilled every frame."),
        [] { return ReiPan_Cheat(kCheatFlash) != 0; },
        [](bool value) { ReiPan_SetCheat(kCheatFlash, value ? 1 : 0); }));

    rows.push_back(Toggle(
        "Infinite film",
        Fixed("Every film is kept at the most the camera can carry."),
        [] { return ReiPan_Cheat(kCheatFilm) != 0; },
        [](bool value) { ReiPan_SetCheat(kCheatFilm, value ? 1 : 0); }));

    rows.push_back(Toggle(
        "Infinite healing items",
        Fixed("The healing items are kept at the most one player can hold."),
        [] { return ReiPan_Cheat(kCheatItems) != 0; },
        [](bool value) { ReiPan_SetCheat(kCheatItems, value ? 1 : 0); }));

    rows.push_back(Toggle(
        "Sekali foto",
        Fixed("Hantu kalah dalam satu foto yang mengenainya. Matikan kalau ada adegan cerita yang macet."),
        [] { return ReiPan_Cheat(kCheatOneShot) != 0; },
        [](bool value) { ReiPan_SetCheat(kCheatOneShot, value ? 1 : 0); }));

    rows.push_back(Action(
        "Camera points",
        Fixed("Adds 100,000 points to spend on the camera upgrades (the most the game holds is 999,999). Works once a game is running."),
        "Add", [] { ReiPan_CheatAddPoints(); }));

    return page;
}

void BuildPages()
{
''')
patch(O,
      "    g_opt.pages.push_back(CameraPage());\n",
      "    g_opt.pages.push_back(CameraPage());\n    g_opt.pages.push_back(CheatsPage());\n")


# ---- cheat yang berjalan setiap frame ------------------------------------------
H = "src/reipan/debug/reipan_assists.h"
patch(H, 'void ReiPan_AssistsSetUnlockAll(int on);\n',
      'void ReiPan_AssistsSetUnlockAll(int on);\n\n'
      'enum ReiPanCheat { kCheatHealth, kCheatFlash, kCheatFilm, kCheatItems,\n'
      '                   kCheatOneShot, kCheatCount };\n'
      'int  ReiPan_Cheat(int which);\n'
      'void ReiPan_SetCheat(int which, int on);\n'
      'void ReiPan_CheatAddPoints(void);\n')

A = "src/reipan/debug/reipan_assists.cpp"
patch(A, '#include "ingame/photo/finder_photo.h"',
      '#include "ingame/plyr/player.h"\n'
      '#include "ingame/item/prg/item.h"\n'
      '#include "ingame/photo/finder_photo.h"')
patch(A, 'void ReiPan_AssistsFrame(void)\n{\n',
      '''static bool g_cheat[kCheatCount];

static void CheatsFrame()
{
    if (!ReiPan_WarpInGame())
    {
        return;
    }
    PLYR_WRK *plyr = ingame_wrk.plyr_wrk;
    if (plyr == nullptr)
    {
        return;
    }
    if (g_cheat[kCheatHealth])
    {
        PlyrSetHp(plyr, PlyrGetHpMax(plyr));
    }
    if (g_cheat[kCheatFlash])
    {
        GetPlyrWrk(0)->flash_num = PlyrFlashNumByLv(0xff);
    }
    for (short id = 0; id < ITEM_NUM; id++)
    {
        const ITEM_DAT &dat = item_dat[id];
        if ((g_cheat[kCheatFilm] && (dat.type & ITEM_TYPE_FILM)) ||
            (g_cheat[kCheatItems] && (dat.type & ITEM_TYPE_HP)))
        {
            ItemSetNum(id, dat.max, 0);
        }
    }
}

int ReiPan_Cheat(int which)
{
    return g_cheat[which];
}

void ReiPan_SetCheat(int which, int on)
{
    g_cheat[which] = on != 0;
    ReiPan_LogPrintf("[cheat] %d %s\\\\n", which, on ? "on" : "off");
}

void ReiPan_CheatAddPoints(void)
{
    if (ReiPan_WarpInGame())
    {
        IngameWrkAddPoint(100000);
    }
}

void ReiPan_AssistsFrame(void)
{
    CheatsFrame();
''')

E = "src/ingame/enemy/ene_main.c"
patch(E, 'static void EneHpCtrl(ENE_WRK *ene)\n{\n',
      'static void EneHpCtrl(ENE_WRK *ene)\n{\n'
      '    /* cheat "Sekali foto": damage yang masuk menghabiskan HP */\n'
      '    if ((ene->flags & 0x20000) != 0 && ReiPan_Cheat(kCheatOneShot))\n'
      '    {\n'
      '        ene->dmg = ene->hp;\n'
      '    }\n')
with open(E, encoding="utf-8", newline="") as f:
    t = f.read()
if 'reipan_assists.h' not in t:
    with open(E, "w", encoding="utf-8", newline="") as f:
        f.write(t.replace('#include', '#include "reipan/debug/reipan_assists.h"\n#include', 1))


# ---- tab Cheat di menu gerigi (Java) -------------------------------------------
# Dipanggil dari thread UI: nilainya atomic, dan pekerjaan di game dilakukan
# oleh thread game pada frame berikutnya.
patch(A, 'static bool g_cheat[kCheatCount];\n',
      '#include <atomic>\n'
      'static std::atomic<bool> g_cheat[kCheatCount];\n'
      'static std::atomic<int>  g_unlock_wanted{-1};\n'
      'static std::atomic<int>  g_points_wanted{0};\n')

patch(A, 'static void CheatsFrame()\n{\n',
      '''static void CheatsFrame()
{
    const int unlock = g_unlock_wanted.exchange(-1);
    if (unlock >= 0)
    {
        ReiPan_AssistsSetUnlockAll(unlock);
    }
''')

patch(A, '    PLYR_WRK *plyr = ingame_wrk.plyr_wrk;\n    if (plyr == nullptr)\n    {\n        return;\n    }\n',
      '    PLYR_WRK *plyr = ingame_wrk.plyr_wrk;\n    if (plyr == nullptr)\n    {\n        return;\n    }\n'
      '    for (int n = g_points_wanted.exchange(0); n > 0; n--)\n    {\n'
      '        IngameWrkAddPoint(100000);\n    }\n')

with open(A, encoding="utf-8", newline="") as f:
    t = f.read()
if "nativeSetCheat" not in t:
    with open(A, "w", encoding="utf-8", newline="") as f:
        f.write(t + '''
#ifdef __ANDROID__
#include <jni.h>

// 0..kCheatCount-1: the cheats; kCheatCount: unlock everything; then: points.
extern "C" JNIEXPORT jboolean JNICALL
Java_org_reipan_fatalframe3_ReiPanActivity_nativeCheat(JNIEnv *, jclass, jint which)
{
    if (which >= 0 && which < kCheatCount)
    {
        return g_cheat[which].load();
    }
    const int wanted = g_unlock_wanted.load();
    return which == kCheatCount && (wanted >= 0 ? wanted != 0 : ReiPan_AssistsUnlockAll() != 0);
}

extern "C" JNIEXPORT void JNICALL
Java_org_reipan_fatalframe3_ReiPanActivity_nativeSetCheat(JNIEnv *, jclass, jint which,
                                                          jboolean on)
{
    if (which >= 0 && which < kCheatCount)
    {
        g_cheat[which] = on != 0;
    }
    else if (which == kCheatCount)
    {
        g_unlock_wanted = on != 0;
    }
    else if (which == kCheatCount + 1)
    {
        g_points_wanted++;
    }
}
#endif
''')


# ---- mini map: posisi pemain dan garis ruangan untuk overlay Java -------------
# Dikumpulkan di thread game setiap frame, dibaca thread UI lewat JNI.
patch(A, '#include "ingame/photo/finder_photo.h"',
      '#include "ingame/map/MapLoad.h"\n'
      '#include "ingame/map/RegDat.h"\n'
      '#include <mutex>\n'
      '#include "ingame/photo/finder_photo.h"')

patch(A, 'void ReiPan_AssistsFrame(void)\n{\n',
      '''#ifdef __ANDROID__
constexpr int kMapRects = 128;
static std::mutex g_map_lock;
static float      g_map[4 + kMapRects * 8]; // x, z, heading, count, corners
static int        g_map_size;

static void MinimapFrame()
{
    float out[4 + kMapRects * 8];
    int   count = 0;
    PLYR_WRK *plyr = ReiPan_WarpInGame() ? ingame_wrk.plyr_wrk : nullptr;
    const int area = plyr != nullptr ? GetPlyrAreaNo() : -1;
    MAP_ROOM_DAT *dat =
        area >= 0 ? MapLoadGetFreeMemAddr(MapLoadGetBuffID(area)) : nullptr;

    for (int i = 0; dat != nullptr && i < REG_LIST_NUM; i++)
    {
        const int id = dat->reg_list[i];
        if (id < 0 || RegDatGetTopAddr(id) == nullptr)
        {
            continue;
        }
        MB_OUT_RECT *rec = RegDatGetVecPtr(id, RECORD_TYPE_ROOM_OUTLINE);
        const int    num = RegDatGetVecNum(id, RECORD_TYPE_ROOM_OUTLINE);
        for (int j = 0; rec != nullptr && j < num && count < kMapRects;
             j++, rec = RegDatNextVec(rec))
        {
            for (int k = 0; k < 4; k++)
            {
                out[4 + count * 8 + k * 2]     = rec->vec[k][0];
                out[4 + count * 8 + k * 2 + 1] = rec->vec[k][2];
            }
            count++;
        }
    }
    std::lock_guard<std::mutex> hold(g_map_lock);
    g_map_size = count > 0 ? 4 + count * 8 : 0;
    if (count > 0)
    {
        out[0] = plyr->pos[0];
        out[1] = plyr->pos[2];
        out[2] = plyr->rot[1];
        out[3] = (float)count;
        std::memcpy(g_map, out, g_map_size * sizeof(float));
    }
}
#endif

void ReiPan_AssistsFrame(void)
{
#ifdef __ANDROID__
    MinimapFrame();
#endif
''')

with open(A, encoding="utf-8", newline="") as f:
    t = f.read()
if "nativeMinimap" not in t:
    with open(A, "w", encoding="utf-8", newline="") as f:
        f.write(t + '''
#ifdef __ANDROID__
extern "C" JNIEXPORT jint JNICALL
Java_org_reipan_fatalframe3_ReiPanActivity_nativeMinimap(JNIEnv *env, jclass, jfloatArray out)
{
    std::lock_guard<std::mutex> hold(g_map_lock);
    if (g_map_size == 0 || env->GetArrayLength(out) < g_map_size)
    {
        return 0;
    }
    env->SetFloatArrayRegion(out, 0, g_map_size, g_map);
    return g_map_size;
}
#endif
''')


# ---- mini map: hanya saat bebas berjalan, dan ketuk untuk membuka peta --------
patch(H, 'void ReiPan_CheatAddPoints(void);\n',
      'void ReiPan_CheatAddPoints(void);\n'
      'int  ReiPan_MapTap(int can_open);   // dipanggil saat pemain bebas berjalan\n')

patch(A, 'static void MinimapFrame()\n{\n',
      'static std::atomic<bool> g_map_tap{false};\n'
      'static bool              g_map_roaming;\n\n'
      'static void MinimapFrame()\n{\n'
      '    const bool roaming = g_map_roaming; // diisi frame sebelumnya\n'
      '    g_map_roaming = false;\n')
patch(A, 'PLYR_WRK *plyr = ReiPan_WarpInGame() ? ingame_wrk.plyr_wrk : nullptr;',
      'PLYR_WRK *plyr = roaming && ReiPan_WarpInGame() ? ingame_wrk.plyr_wrk : nullptr;')
patch(A, 'void ReiPan_AssistsFrame(void)\n{\n',
      '''int ReiPan_MapTap(int can_open)
{
#ifdef __ANDROID__
    g_map_roaming = can_open != 0;
    const bool tap = g_map_tap.exchange(false);
    return tap && can_open;
#else
    (void)can_open;
    return 0;
#endif
}

void ReiPan_AssistsFrame(void)
{
''')

with open(A, encoding="utf-8", newline="") as f:
    t = f.read()
if "nativeOpenMap" not in t:
    with open(A, "w", encoding="utf-8", newline="") as f:
        f.write(t + '''
#ifdef __ANDROID__
extern "C" JNIEXPORT void JNICALL
Java_org_reipan_fatalframe3_ReiPanActivity_nativeOpenMap(JNIEnv *, jclass)
{
    g_map_tap = true;
}
#endif
''')

I = "src/ingame/ingame.c"
patch(I, '    if (IsMapEnable() && CheckPadTrgPlaySe(pad_key[PAD_KEY_MAP] | pad_key[PAD_KEY_MAP2], -1, 0))\n',
      '    if (ReiPan_MapTap(IsMapEnable()) ||\n'
      '        (IsMapEnable() && CheckPadTrgPlaySe(pad_key[PAD_KEY_MAP] | pad_key[PAD_KEY_MAP2], -1, 0)))\n')
with open(I, encoding="utf-8", newline="") as f:
    t = f.read()
if 'reipan_assists.h' not in t:
    with open(I, "w", encoding="utf-8", newline="") as f:
        f.write(t.replace('#include', '#include "reipan/debug/reipan_assists.h"\n#include', 1))


# ---- mini map: arah mengikuti kamera (analog kanan), bukan badan karakter -----
patch(A, '#include "ingame/map/MapLoad.h"\n',
      '#include "graphics/graph3d/gra3d.h"\n'
      '#include "ingame/map/MapLoad.h"\n'
      '#include <cmath>\n')
patch(A, '        out[2] = plyr->rot[1];\n',
      '        const float *eye = gra3dcamGetPosition();\n'
      '        const float *aim = gra3dcamGetTarget();\n'
      '        const float dx = aim[0] - eye[0], dz = aim[2] - eye[2];\n'
      '        out[2] = dx * dx + dz * dz > 0.01f ? std::atan2(dx, dz) : plyr->rot[1];\n')


# ---- kepadatan salju (partikel peta) ------------------------------------------
patch(H, 'int  ReiPan_MapTap(int can_open);',
      'int  ReiPan_ParticleDiv(void);\n'
      'int  ReiPan_MapTap(int can_open);')
patch(A, 'void ReiPan_AssistsFrame(void)\n{\n',
      '''static std::atomic<int> g_particle_div{1};

int ReiPan_ParticleDiv(void)
{
    return g_particle_div.load();
}

void ReiPan_AssistsFrame(void)
{
''')
with open(A, encoding="utf-8", newline="") as f:
    t = f.read()
if "nativeSetParticles" not in t:
    with open(A, "w", encoding="utf-8", newline="") as f:
        f.write(t + '''
#ifdef __ANDROID__
extern "C" JNIEXPORT void JNICALL
Java_org_reipan_fatalframe3_ReiPanActivity_nativeSetParticles(JNIEnv *, jclass, jint divisor)
{
    g_particle_div = divisor > 1 ? divisor : 1;
}
#endif
''')

S = "src/graphics/effect/effect_oth.c"
patch(S, '    if (num < 1)\n        return 0;\n    memset(mp, 0, sizeof(*mp));',
      '    if (num < 1)\n        return 0;\n'
      '    if (type < 2)\n'
      '    {\n'
      '        const int div = ReiPan_ParticleDiv();\n'
      '        num = (num + div - 1) / div;\n'
      '    }\n'
      '    memset(mp, 0, sizeof(*mp));')
with open(S, encoding="utf-8", newline="") as f:
    t = f.read()
if 'reipan_assists.h' not in t:
    with open(S, "w", encoding="utf-8", newline="") as f:
        f.write(t.replace('#include', '#include "reipan/debug/reipan_assists.h"\n#include', 1))


# ---- satu file log saja -------------------------------------------------------
# reipan.log ditimpa setiap game dibuka (juga kalau sudah mencapai 4 MB);
# tidak ada lagi reipan.1.log dan seterusnya.
patch("src/reipan/io/reipan_log.cpp",
      'constexpr std::size_t kRotateFiles = 3u;\n',
      '#ifdef __ANDROID__\n'
      'constexpr std::size_t kRotateFiles = 0u;\n'
      '#else\n'
      'constexpr std::size_t kRotateFiles = 3u;\n'
      '#endif\n')


# ---- FPS / resolution line: hand the sizes to the Java overlay -----------------
R = "src/reipan/rendering/reipan_renderer.cpp"
patch(R,
      "        static Uint32 logged_swapchain_height;\n\n"
      "        if (render_width != logged_render_width ||\n",
      "        static Uint32 logged_swapchain_height;\n\n"
      "#ifdef __ANDROID__\n"
      "        ReiPan_AndroidSetResolution((int)render_width, (int)render_height,\n"
      "                                    (int)swapchain_width, (int)swapchain_height,\n"
      "                                    (int)(g_dyn_res * 100.0f + 0.5f));\n"
      "#endif\n\n"
      "        if (render_width != logged_render_width ||\n")


# ---- cutscene diagnostics: each stage of the movie chain says so in reipan.log --
M = "src/sdk/libmpeg_video.cpp"
patch(M, '#include <string.h>\n', '#include <string.h>\n\n#include <SDL3/SDL_log.h>\n')
patch(M,
      "    if (avcodec_open2(g_video.ctx, g_video.codec, nullptr) < 0)\n        return false;\n",
      "    if (avcodec_open2(g_video.ctx, g_video.codec, nullptr) < 0)\n    {\n"
      "        SDL_Log(\"ReiPan movie: MPEG-2 decoder failed to open\");\n"
      "        return false;\n    }\n"
      "    SDL_Log(\"ReiPan movie: MPEG-2 decoder open\");\n")
patch(M,
      "        g_video.starved = true;\n        return 0;\n",
      "        if (!g_video.starved && !g_video.have_first)\n"
      "            SDL_Log(\"ReiPan movie: no picture yet, %d bytes pending\", ReiPanMpegVideoPending());\n"
      "        g_video.starved = true;\n        return 0;\n")
patch(M,
      "    mp->frameCount++;\n",
      "    mp->frameCount++;\n\n"
      "    if (!g_video.have_first)\n"
      "        SDL_Log(\"ReiPan movie: first picture %dx%d, %s path\", w, h,\n"
      "                direct != nullptr ? \"direct\" : \"GS\");\n")
patch(M,
      "    (void)mp; (void)rgb32; (void)qwc;\n    return 0;\n",
      "    (void)mp; (void)rgb32; (void)qwc;\n"
      "    static bool told = false;\n"
      "    if (!told)\n    {\n        told = true;\n"
      "        SDL_Log(\"ReiPan movie: this build has NO FFmpeg; cutscenes stay black\");\n    }\n"
      "    return 0;\n")

R = "src/reipan/rendering/reipan_renderer.cpp"
patch(R,
      "        pending.rgba = std::move(rgba);\n",
      "        pending.rgba = std::move(rgba);\n"
      "        static unsigned int shown_generation = 0;\n"
      "        if (shown_generation != generation)\n        {\n"
      "            shown_generation = generation;\n"
      "            SDL_Log(\"ReiPan movie: renderer got %dx%d for a %dx%d texture\",\n"
      "                    frame_w, frame_h, want_w, want_h);\n        }\n")


# ---- cutscene diagnostics, file side: printf never reaches reipan.log on Android --
for F, inc in (("src/reipan/io/reipan_moviestream.cpp", '#include "reipan_paths.h"\n'),
               ("src/system/playpss/my_strfile.c", '#include "system/eeiop/file_stream.h"')):
    s = open(F, encoding="utf-8").read()
    if "ReiPan movie log" not in s:
        at = s.index("\n", s.index(inc.strip())) + 1
        s = s[:at] + ("\n/* ReiPan movie log */\n#ifdef __ANDROID__\n#include <SDL3/SDL_log.h>\n"
                      "#define printf(...) SDL_Log(__VA_ARGS__)\n#endif\n") + s[at:]
        open(F, "w", encoding="utf-8").write(s)
        print("patched:", F)

V = "src/graphics/movie/movie.c"
patch(V, "int StartMovie(int file_no, int vol, int audio_flg)\n{\n",
      "#include <SDL3/SDL_log.h>\n\n"
      "int StartMovie(int file_no, int vol, int audio_flg)\n{\n"
      "    SDL_Log(\"ReiPan movie: start file %d, audio %d\", file_no, audio_flg);\n")
patch(V, "        MovieRsrcsFree(&rsrcs, movie_audio_flg);\n        return 0;\n    }\n\n    if (movie_audio_flg != 0)",
      "        SDL_Log(\"ReiPan movie: not enough memory to start\");\n"
      "        MovieRsrcsFree(&rsrcs, movie_audio_flg);\n        return 0;\n    }\n\n    if (movie_audio_flg != 0)")
patch(V, "    playPssStart(MyStrRead, &rsrcs);\n",
      "    SDL_Log(\"ReiPan movie: file opened, filling buffers\");\n"
      "    playPssStart(MyStrRead, &rsrcs);\n"
      "    SDL_Log(\"ReiPan movie: playback started\");\n")

Q = "src/system/playpss/playpss.c"
s = open(Q, encoding="utf-8").read()
if "ReiPan movie: stalled" not in s:
    s, n = re.subn(r"(while \(\(muxBuffFullness = fileRead\([^\n]*\)\) == 0\)\s*\{)",
                   r"""unsigned int spins = 0;
        \1
            if (++spins == 2000000u)
                SDL_Log("ReiPan movie: stalled, the file read returns nothing");""", s)
    if n != 1:
        sys.exit("ERROR: fillBuff read loop not found")
    first = s.index("#include")
    s = s[:first] + "#include <SDL3/SDL_log.h>\n" + s[first:]
    open(Q, "w", encoding="utf-8").write(s)
    print("patched:", Q)



# ---- font download: one refused request from GitHub must not fail the build ------
patch("cmake/rmlui.cmake",
      '    file(DOWNLOAD "${REIPAN_UI_FONT_URL}/${font_remote}"\n',
      '''    foreach(attempt RANGE 1 5)
        if(EXISTS "${REIPAN_UI_FONT_DIR}/${font_local}")
            file(SHA256 "${REIPAN_UI_FONT_DIR}/${font_local}" font_have)
            if(font_have STREQUAL font_hash)
                break()
            endif()
        endif()
        file(DOWNLOAD "${REIPAN_UI_FONT_URL}/${font_remote}"
             "${REIPAN_UI_FONT_DIR}/${font_local}" STATUS font_status TLS_VERIFY ON)
        list(GET font_status 0 font_code)
        if(NOT font_code EQUAL 0)
            message(STATUS "Font ${font_remote}, attempt ${attempt}: ${font_status}")
            execute_process(COMMAND "${CMAKE_COMMAND}" -E sleep 15)
        endif()
    endforeach()
    file(DOWNLOAD "${REIPAN_UI_FONT_URL}/${font_remote}"
''')


# ---- story movie: never wait for ever on a sound stream ----------------------------
# Scene 0080 ends, scene 0081 is a PSS movie, and phase 90 holds a black screen
# until every stream slot is free.  One that never frees would hang it there.
T = "src/graphics/movie/story_movie.c"
patch(T, '#include "system/os/system.h"',
      '#include <SDL3/SDL_log.h>\n#include "system/os/system.h"')
patch(T,
      "    story_movie_main_wait = 0;\n    return 1;\n}\n",
      "    story_movie_main_wait = 0;\n"
      "    SDL_Log(\"ReiPan movie: scene %d waiting for sound streams\", MovieReqGetSceneNo());\n"
      "    return 1;\n}\n")
patch(T,
      "        if (StreamAutoIsAllStop() != 0)\n        {\n",
      "        if (story_movie_main_wait == 90)\n        {\n"
      "            for (int i = 0; i < 2; i++)\n"
      "                if (SndStreamIsUse(i))\n"
      "                    SDL_Log(\"ReiPan movie: stream slot %d still busy, forcing stop\", i);\n"
      "            StreamAutoAllStop();\n            SndStreamAllStop();\n        }\n"
      "        if (StreamAutoIsAllStop() != 0 || story_movie_main_wait >= 150)\n        {\n"
      "            SDL_Log(\"ReiPan movie: scene %d starts after %d frames\",\n"
      "                    MovieReqGetSceneNo(), story_movie_main_wait);\n")


# ---- live settings: read reipan.ini again and apply it, on the game thread --------
patch("src/reipan/reipan_config.h", "void ReiPan_ConfigLoad(void);\n",
      "void ReiPan_ConfigLoad(void);\n/* Parse the file again and apply it. */\nvoid ReiPan_ConfigReload(void);\n")
patch("src/reipan/reipan_config.cpp", "void ReiPan_ConfigApply(void)\n{\n",
      "void ReiPan_ConfigReload(void)\n{\n    ConfigLoadOnce();\n    ReiPan_ConfigApply();\n}\n\n"
      "void ReiPan_ConfigApply(void)\n{\n")



# ---- slow-frame breakdown in reipan.log: where do the milliseconds go? -----------
patch("src/reipan/rendering/reipan_renderer.cpp",
      "    stats.mesh_cache_upload_deferred = g_mesh_cache_upload_deferred;\n",
      "    stats.mesh_cache_upload_deferred = g_mesh_cache_upload_deferred;\n"
      "#ifdef __ANDROID__\n"
      "    {\n"
      "        static int seconds = 4;\n"
      "        if (stats.game_fps < 27.0 && ++seconds >= 5)\n"
      "        {\n"
      "            const ReiPanProfilerStats &p = stats.profiler;\n"
      "            seconds = 0;\n"
      "            SDL_Log(\"ReiPan slow: %.1f fps | frame %.1f work %.1f game %.1f ms\",\n"
      "                    stats.game_fps, p.frame_ms, p.workload_ms, p.game_cpu_ms);\n"
      "            SDL_Log(\"ReiPan slow: mesh %.1f light %.1f skin %.1f billboard %.1f sgd %.1f ms\",\n"
      "                    p.mesh_cpu_ms, p.mesh_lighting_ms, p.mesh_skinning_ms,\n"
      "                    p.billboard_cpu_ms, p.sgd_cpu_ms);\n"
      "            SDL_Log(\"ReiPan slow: record %.1f upload %.1f submit %.1f acquire %.1f gpuwait %.1f vblank %.1f ms\",\n"
      "                    p.renderer_record_ms, p.renderer_upload_ms, p.renderer_submit_ms,\n"
      "                    p.renderer_acquire_ms, p.gpu_idle_wait_ms, p.vblank_wait_ms);\n"
      "            SDL_Log(\"ReiPan slow: draws %u verts %u tris %u cache miss %u\",\n"
      "                    (unsigned)stats.draw_count, (unsigned)stats.vertex_count,\n"
      "                    (unsigned)stats.mesh_triangles_submitted,\n"
      "                    (unsigned)stats.mesh_cache_misses);\n"
      "        }\n"
      "    }\n"
      "#endif\n")


# ---- late frames must not wait for one more vblank -------------------------------
# WaitVBlank always sleeps until the NEXT vblank, so a 34 ms tick lasts 50 ms and
# 30 fps falls straight to 20.  A tick that is already late now goes on at once.
Y = "src/system/os/system.c"
s = open(Y, encoding="utf-8").read()
if "reipan_released" not in s:
    start = s.index("\nvoid WaitVBlank(void)")
    end = s.index("ReiPan_ProfilerRecordVblankPacing(", start)
    body = s[start:end]
    a = body.index("    if (remain > 0)")
    b = body.rindex("    WaitSema(vblank_sema);\n") + len("    WaitSema(vblank_sema);\n")
    body = (body[:a]
            + "#ifdef __ANDROID__\n"
              "    static Uint64 reipan_released;\n"
              "    const int late = reipan_released != 0 &&\n"
              "        SDL_GetTicksNS() - reipan_released >=\n"
              "            (Uint64)target * 16666667ull - 500000ull;\n"
              "    if (!late)\n"
              "#endif\n    {\n"
            + body[a:b]
            + "    }\n#ifdef __ANDROID__\n    reipan_released = SDL_GetTicksNS();\n#endif\n"
            + body[b:])
    s = s[:start] + body + s[end:]
    at = s.index("#include")
    s = s[:at] + "#include <SDL3/SDL_timer.h>\n" + s[at:]
    open(Y, "w", encoding="utf-8").write(s)
    print("patched:", Y)


# ---- optional: skip ghost distortion and the room glow ---------------------------
DECL = "int ReiPan_AndroidDistortOn(void);\nint ReiPan_AndroidGlowOn(void);\n"
patch("src/reipan/rendering/reipan_renderer.cpp",
      "    if (glow == nullptr || !g_frame_active || !EnsureRenderer())\n",
      "    if (!ReiPan_AndroidGlowOn() ||\n        glow == nullptr || !g_frame_active || !EnsureRenderer())\n")
for F, old, new in (
    ("src/graphics/effect/effect.c", "SetPartsDeform(ec);",
     "if (ReiPan_AndroidDistortOn()) SetPartsDeform(ec);"),
    ("src/ingame/ingame_effect.c", "static void IgEffectSubFuncPDeformMain(void)\n{\n",
     "static void IgEffectSubFuncPDeformMain(void)\n{\n    if (!ReiPan_AndroidDistortOn())\n        return;\n")):
    s = open(F, encoding="utf-8").read()
    if "ReiPan_AndroidDistortOn" not in s:
        if s.count(old) != 1:
            sys.exit("ERROR: effect hook not found in " + F)
        s = s.replace(old, new)
        at = s.index("#include")
        s = s[:at] + '#include "reipan/io/reipan_touch.h"\n' + s[at:]
        open(F, "w", encoding="utf-8").write(s)
        print("patched:", F)


# ---- optional: stretch the picture over the whole screen --------------------------
FIT = (
    "        FitAspect((double)swapchain_width, (double)swapchain_height,\n"
    "                  (double)render_width / (double)render_height, &dst_x, &dst_y,\n"
    "                  &dst_w, &dst_h);\n")
patch("src/reipan/rendering/reipan_renderer.cpp", FIT, FIT + (
    "        if (ReiPan_AndroidStretchOn())\n"
    "        {\n"
    "            dst_x = 0.0;\n"
    "            dst_y = 0.0;\n"
    "            dst_w = (double)swapchain_width;\n"
    "            dst_h = (double)swapchain_height;\n"
    "        }\n"))


# ---- photo result screen: never wait for ever on the ghost's voice ---------------
# Step 8 (the hint picture) stays up while its sound stream plays.  A stream
# that never reports its end left the game on the photo for good.
P = "src/ingame/photo/photo_dat.c"
s = open(P, encoding="utf-8").read()
if "reipan_photo_wait" not in s:
    for old, new in (
        ("            photo_wrk.cnt = 0x32;\n        }\n        else\n        {\n"
         "            photo_wrk.cnt = 0;\n        }\n",
         "            photo_wrk.cnt = 0x32;\n            reipan_photo_wait = 0;\n        }\n        else\n        {\n"
         "            photo_wrk.cnt = 0;\n"
         "            if (++reipan_photo_wait >= 900)   /* 30 s at 30 ticks/s */\n"
         "            {\n"
         "                SDL_Log(\"ReiPan photo: voice stream %d never ended, stopping it\",\n"
         "                        photo_wrk.stream);\n"
         "                StreamAutoFadeOut(photo_wrk.stream, 5);\n"
         "                photo_wrk.stream = -1;\n"
         "                reipan_photo_wait = 0;\n"
         "            }\n"
         "        }\n"),
        ("        ret = row->func();\n",
         "        {\n"
         "            /* a step that lasts 5 s is written to the log */\n"
         "            static int last = -1, ticks = 0;\n"
         "            ticks = photo_wrk.mode == last ? ticks + 1 : 0;\n"
         "            last = photo_wrk.mode;\n"
         "            if (ticks > 0 && ticks % 150 == 0)\n"
         "                SDL_Log(\"ReiPan photo: step %d for %d ticks, cnt %d, stream %d playing %d\",\n"
         "                        (int)photo_wrk.mode, ticks, (int)photo_wrk.cnt, (int)photo_wrk.stream,\n"
         "                        photo_wrk.stream < 0 ? 0 : StreamAutoIsPlaying(photo_wrk.stream));\n"
         "        }\n"
         "        ret = row->func();\n"),
    ):
        if s.count(old) != 1:
            sys.exit("ERROR: photo hook not found in " + P)
        s = s.replace(old, new)
    at = s.index("#include")
    s = s[:at] + "#include <SDL3/SDL_log.h>\nstatic int reipan_photo_wait;\n" + s[at:]
    open(P, "w", encoding="utf-8").write(s)
    print("patched:", P)


# ---- save anywhere: the save point menu from the gear menu -----------------------
# Only while the player walks freely: no ghost alive, no event or pending phase.
P = "src/ingame/ingame.c"
s = open(P, encoding="utf-8").read()
if "ReiPan_AndroidTakeSaveRequest" not in s:
    old = "    if (IsMenuEnable() && CheckPadTrgPlaySe(pad_key[PAD_KEY_MENU], -1, 0))\n"
    new = ("#ifdef __ANDROID__\n"
           "    if (ReiPan_AndroidTakeSaveRequest())\n"
           "    {\n"
           "        if (GetGPhaseCtrl()->leaf->id == 0x20 && GetGPhaseCtrl()->next == -1 &&\n"
           "            AllPlyrIsReady() && IsLockTblOn(4) == 0 && IsMenuEnable() && IsPauseEnable() &&\n"
           "            EneIsAnyAlive() == 0)\n"
           "            StorySaveGameReq();\n"
           "        else\n"
           "            SDL_Log(\"ReiPan save: not possible here\");\n"
           "    }\n"
           "#endif\n" + old)
    if s.count(old) != 1:
        sys.exit("ERROR: save hook not found in " + P)
    s = s.replace(old, new)
    at = s.index("#include")
    s = (s[:at] + '#include <SDL3/SDL_log.h>\n#include "ingame/story_save.h"\n'
         '#include "reipan/io/reipan_touch.h"\n' + s[at:])
    open(P, "w", encoding="utf-8").write(s)
    print("patched:", P)


# ---- texture pack study: log PCSX2 replacement names ------------------------------
# Writes one "ReiPan tex: <name>" line to reipan.log for every new texture, named the
# way PCSX2 names replacement files, so a PS2 texture pack can be matched against it.
# Logging only; nothing on screen changes.
import hashlib
import urllib.request

XXH_URL = "https://raw.githubusercontent.com/Cyan4973/xxHash/v0.8.2/xxhash.h"
XXH_SHA = "be275e9db21a503c37f24683cdb4908f2370a3e35ab96e02c4ea73dc8e399c43"
XXH_DST = "src/reipan/gs/xxhash.h"

TEXLOG = r'''#ifdef __ANDROID__
/* PCSX2 names a replacement "<TEX0Hash>-<CLUTHash>-<bits>".  For PSMT8, PSMT4 and
 * PSMCT32 textures of at least one block it hashes the raw 256-byte GS blocks in
 * row order.  Textures smaller than a block, and the "high" formats PSMT8H, PSMT4HL
 * and PSMT4HH, are hashed as one index byte per texel, row by row.  The CLUT hash
 * covers the 16 or 256 RGBA32 entries in index order. */
static void ReiPan_TexLog(const sceGsTex0 *tex0)
{
    static std::unordered_set<uint64_t> seen;
    static int lines;

    const int psm = (int)tex0->PSM;
    const int tw = 1 << tex0->TW;
    const int th = 1 << tex0->TH;
    const int tbp = (int)tex0->TBP0;
    const int tbw = (int)tex0->TBW;
    int bw, bh, pal;

    if (psm == PSMT8) { bw = 16; bh = 16; pal = 256; }
    else if (psm == PSMT4) { bw = 32; bh = 16; pal = 16; }
    else if (psm == PSMCT32) { bw = 8; bh = 8; pal = 0; }
    else if (psm == PSMT8H) { bw = 8; bh = 8; pal = 256; }
    else if (psm == PSMT4HL || psm == PSMT4HH) { bw = 8; bh = 8; pal = 16; }
    else return;
    if (lines >= 4000 || tw > 1024 || th > 1024 || (pal && tex0->CPSM > 1) ||
        (!pal && (tw < bw || th < bh)))
        return;
    const bool high = psm == PSMT8H || psm == PSMT4HL || psm == PSMT4HH;
    const bool expand = high || tw < bw || th < bh;

    const unsigned char *mem = &ReiPan::GS::gsHelper.mem_[0];
    const size_t vram = ReiPan::GS::gsHelper.mem_.size();
    XXH3_state_t st;
    XXH3_64bits_reset(&st);
    for (int y = 0; expand && y < th; y++)
    {
        unsigned char row[1024];
        for (int x = 0; x < tw; x++)
        {
            if (high)
            {
                const int b = ReadGsByte(GetPixelAddressPSMCT32(tbp, tbw, x, y) + 3);
                row[x] = (unsigned char)(psm == PSMT8H ? b : psm == PSMT4HL ? b & 15 : b >> 4);
            }
            else if (psm == PSMT8)
                row[x] = ReadGsByte(GetPixelAddressPSMT8(tbp, tbw, x, y));
            else
            {
                const int a = GetPixelAddressPSMT4(tbp, tbw, x, y);
                row[x] = (unsigned char)((ReadGsByte(a >> 1) >> ((a & 1) << 2)) & 15);
            }
        }
        XXH3_64bits_update(&st, row, (size_t)tw);
    }
    for (int y = 0; !expand && y < th; y += bh)
    {
        for (int x = 0; x < tw; x += bw)
        {
            size_t addr;
            if (psm == PSMT8)
                addr = (size_t)GetPixelAddressPSMT8(tbp, tbw, x, y);
            else if (psm == PSMT4)
                addr = (size_t)GetPixelAddressPSMT4(tbp, tbw, x, y) >> 1;
            else
                addr = (size_t)GetPixelAddressPSMCT32(tbp, tbw, x, y);
            addr = (addr & ~(size_t)255) % vram;
            XXH3_64bits_update(&st, mem + addr, 256);
        }
    }
    const uint64_t tex_hash = XXH3_64bits_digest(&st);

    uint64_t clut_hash = 0;
    if (pal)
    {
        unsigned char clut[256 * 4];
        for (int i = 0; i < pal; i++)
        {
            int cx, cy;
            if (pal == 256)
            {
                cy = (i & 0xe0) >> 4;
                cx = i & 0x07;
                if (i & 0x08) cy++;
                if (i & 0x10) cx += 8;
            }
            else
            {
                cy = ((i >> 3) & 1) + ((int)tex0->CSA & 0x0e);
                cx = (i & 0x07) + (((int)tex0->CSA & 1) << 3);
            }
            const int p = GetPixelAddressPSMCT32((int)tex0->CBP, 1, cx, cy);
            for (int c = 0; c < 4; c++)
                clut[i * 4 + c] = ReadGsByte(p + c);
        }
        clut_hash = XXH3_64bits(clut, (size_t)pal * 4);
    }

    /* bit 14 was TCC in older PCSX2; packs made then carry it. */
    const unsigned int bits = (unsigned int)psm | ((unsigned int)tex0->TW << 6) |
                              ((unsigned int)tex0->TH << 10) |
                              ((unsigned int)tex0->TCC << 14);

    if (!seen.insert(tex_hash ^ (clut_hash * 0x9e3779b97f4a7c15ull) ^ bits).second)
        return;
    lines++;
    if (pal)
        SDL_Log("ReiPan tex: %llx-%llx-%08x", (unsigned long long)tex_hash,
                (unsigned long long)clut_hash, bits);
    else
        SDL_Log("ReiPan tex: %llx-%08x", (unsigned long long)tex_hash, bits);
}
#endif

'''

P = "src/reipan/gs/reipan_gs.cpp"
s = open(P, encoding="utf-8").read()
if "ReiPan_TexLog" not in s:
    data = urllib.request.urlopen(XXH_URL, timeout=60).read()
    if hashlib.sha256(data).hexdigest() != XXH_SHA:
        sys.exit("ERROR: xxhash.h checksum mismatch")
    open(XXH_DST, "wb").write(data)

    fn = "unsigned char *ReiPan_GsDownloadTexture(sceGsTex0 *tex0, uint64_t *hash)\n"
    call = "    const uint64_t t0 = NowNs();\n    if (hash != nullptr)\n    {\n        *hash = ReiPan_GetTextureHash(tex0);\n"
    inc = '#include "../reipan_profiler.h"\n'
    for anchor in (fn, call, inc):
        if s.count(anchor) != 1:
            sys.exit("ERROR: texture log hook not found in " + P)
    s = s.replace(call, "#ifdef __ANDROID__\n    ReiPan_TexLog(tex0);\n#endif\n" + call)
    s = s.replace(fn, TEXLOG + fn)
    s = s.replace(inc, inc + '#ifdef __ANDROID__\n#define XXH_INLINE_ALL\n#include "xxhash.h"\n'
                  '#include <SDL3/SDL_log.h>\n#include <unordered_set>\n#endif\n')
    open(P, "w", encoding="utf-8").write(s)
    print("patched:", P)

# ---- gyro ponsel untuk Camera Obscura ---------------------------------------
# Memakai jalur gyro bawaan: hanya bergerak saat kamera diangkat.  Gamepad,
# kalau tersambung, tetap memakai gyro miliknya sendiri.
G = "src/reipan/io/reipan_gyro.cpp"

patch(G, '#include <SDL3/SDL_sensor.h>\n',
      '#include <SDL3/SDL_sensor.h>\n'
      '#ifdef __ANDROID__\n'
      '#include <SDL3/SDL_init.h>\n'
      '#include <SDL3/SDL_video.h>\n'
      '#endif\n')

patch(G, '/* One gyro sample: learn the bias',
      r'''#ifdef __ANDROID__
SDL_Sensor  *g_phone;
SDL_SensorID g_phone_id;
int          g_phone_searched;

/* The phone's own gyro stands in while no gamepad is open. */
void SyncPhone()
{
    const bool want = g_gamepad == nullptr && g_set.look;

    if (!want)
    {
        if (g_phone != nullptr)
        {
            SDL_CloseSensor(g_phone);
            g_phone = nullptr;
            g_has = 0;
            g_active = 0;
            ClearMotion();
        }
        return;
    }
    if (g_phone != nullptr || g_phone_searched)
    {
        return;
    }
    if (!SDL_InitSubSystem(SDL_INIT_SENSOR))
    {
        g_phone_searched = 1;
        SDL_Log("ReiPan: no sensors: %s", SDL_GetError());
        return;
    }
    int count = 0;
    SDL_SensorID *ids = SDL_GetSensors(&count);
    for (int i = 0; ids != nullptr && i < count && g_phone == nullptr; i++)
    {
        if (SDL_GetSensorTypeForID(ids[i]) == SDL_SENSOR_GYRO)
        {
            g_phone = SDL_OpenSensor(ids[i]);
        }
    }
    SDL_free(ids);
    if (g_phone == nullptr)
    {
        g_phone_searched = 1;
        SDL_Log("ReiPan: this phone reports no gyro");
        return;
    }
    g_phone_id = SDL_GetSensorID(g_phone);
    ResetCalibration();
    g_has = 1;
    g_active = 1;
    g_rate_hz = 60.0f;
    SDL_Log("ReiPan: gyro aiming uses the phone");
}
#endif

/* One gyro sample: learn the bias''')

patch(G, '    case SDL_EVENT_WINDOW_FOCUS_LOST:\n',
      '''#ifdef __ANDROID__
    case SDL_EVENT_SENSOR_UPDATE:
        if (g_phone != nullptr && event->sensor.which == g_phone_id)
        {
            /* The sensor's axes are those of the phone held upright; turn
             * them to a pad's for the way the screen is held. */
            const float side =
                SDL_GetCurrentDisplayOrientation(SDL_GetPrimaryDisplay()) ==
                        SDL_ORIENTATION_LANDSCAPE_FLIPPED ? -1.0f : 1.0f;
            const float w[3] = {-side * event->sensor.data[1],
                                side * event->sensor.data[0],
                                event->sensor.data[2]};
            Sample(w, event->sensor.sensor_timestamp != 0
                          ? event->sensor.sensor_timestamp
                          : event->sensor.timestamp);
        }
        return;
#endif

    case SDL_EVENT_WINDOW_FOCUS_LOST:
''')

patch(G, 'void ReiPan_GyroPoll(void)\n{\n',
      'void ReiPan_GyroPoll(void)\n{\n'
      '#ifdef __ANDROID__\n'
      '    SyncPhone();\n'
      '#endif\n')
