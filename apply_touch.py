#!/usr/bin/env python3
"""Adds the on-screen DualShock to the Android build.

Run from the repo root, after android-port/apply.py:
    python3 touch/apply_touch.py
"""
import os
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
      "#ifdef __ANDROID__\n    ReiPanAdaptResolution();\n#endif\n\n"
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


# ---- Options -> Cheats ---------------------------------------------------------
# The ImGui "Assists" menu is hidden on the phone (there is no menu bar), so its
# one feature (Unlock everything) is brought into the touch menu as a page of its
# own, together with a few in-game cheats.  The in-game ones live in
# reipan_cheats.cpp, written below, and run at the top of every frame next to
# the Assists work.  Anything new for the page goes into CheatsPage().
import glob as _glob


def _only(pattern):
    found = _glob.glob(pattern, recursive=True)
    if len(found) != 1:
        sys.exit("ERROR: expected one %s, found %d" % (pattern, len(found)))
    return found[0]


CHEAT_OPT = _only("src/**/reipan_rml_options.cpp")
ASSIST_CPP = _only("src/**/reipan_assists.cpp")
CHEAT_DIR = os.path.dirname(ASSIST_CPP)

cheats_h = r"""/* ==========================================================================
 *  reipan/debug/reipan_cheats.h
 *
 *  A few in-game cheats for the Options -> Cheats page. Each one is a state the
 *  game would be in anyway, put back at the top of every frame while it is on,
 *  through the works and calls the game itself uses (player.h, item.h,
 *  ingame_wrk.h). They do nothing outside a running game.
 * ======================================================================== */
#ifndef REIPAN_CHEATS_H
#define REIPAN_CHEATS_H

enum
{
    REIPAN_CHEAT_HEALTH,        // every player at full HP, every frame
    REIPAN_CHEAT_FLASH,         // the flash count refilled
    REIPAN_CHEAT_FILM,          // every film at its most
    REIPAN_CHEAT_HEAL_ITEMS,    // every healing item at its most
    REIPAN_CHEAT_COUNT
};

void ReiPan_CheatsFrame(void);              // game thread, top of every frame
int  ReiPan_CheatGet(int which);
void ReiPan_CheatSet(int which, int on);
void ReiPan_CheatsAddPoints(int points);    // camera points, once

#endif /* REIPAN_CHEATS_H */
"""

cheats_cpp = r"""/* ==========================================================================
 *  reipan/debug/reipan_cheats.cpp  --  see reipan_cheats.h
 * ======================================================================== */
#include "reipan/debug/reipan_cheats.h"

#include "ingame/ingame_wrk.h"          // ingame_wrk, IngameWrkAddPoint
#include "ingame/item/prg/item.h"       // item_dat, ItemSetNum, ITEM_TYPE_*
#include "ingame/plyr/player.h"         // plyr_wrk, PLYR_WRK, PlyrFlashNumInit
#include "reipan/debug/reipan_warp.h"   // ReiPan_WarpInGame
#include "reipan/io/reipan_log.h"       // ReiPan_LogPrintf

namespace
{

bool g_on[REIPAN_CHEAT_COUNT];

// Full HP for every player work that is alive. A work at 0 HP or in the death
// scene is left alone: bringing it back mid-scene would only confuse the scene.
void KeepHealth()
{
    for (int i = 0; i < PLYR_NUM; i++)
    {
        PLYR_WRK *plyr = &plyr_wrk[i];
        if (plyr->hp_max <= 0 || plyr->hp <= 0 || plyr->mode == PLYR_MODE_7)
        {
            continue;
        }
        plyr->hp     = plyr->hp_max;
        plyr->hp_old = plyr->hp_max;
    }
}

// Every item of the given kinds at the most one player can hold. The films are
// ITEM_TYPE_FILM and the healing items ITEM_TYPE_HP; a limit of 0 is left as it is.
void FillItems(int type_mask)
{
    for (int i = 0; i < ITEM_NUM; i++)
    {
        if ((item_dat[i].type & type_mask) == 0 || item_dat[i].max <= 0)
        {
            continue;
        }
        ItemSetNum((short)i, item_dat[i].max, 1);
    }
}

} // namespace

void ReiPan_CheatsFrame(void)
{
    bool any = false;
    for (int i = 0; i < REIPAN_CHEAT_COUNT; i++)
    {
        any = any || g_on[i];
    }
    if (!any || !ReiPan_WarpInGame() || ingame_wrk.plyr_wrk == nullptr)
    {
        return;
    }

    if (g_on[REIPAN_CHEAT_HEALTH])
    {
        KeepHealth();
    }
    if (g_on[REIPAN_CHEAT_FLASH])
    {
        PlyrFlashNumInit();
    }
    if (g_on[REIPAN_CHEAT_FILM])
    {
        FillItems(ITEM_TYPE_FILM);
    }
    if (g_on[REIPAN_CHEAT_HEAL_ITEMS])
    {
        FillItems(ITEM_TYPE_HP);
    }
}

int ReiPan_CheatGet(int which)
{
    return (which >= 0 && which < REIPAN_CHEAT_COUNT && g_on[which]) ? 1 : 0;
}

void ReiPan_CheatSet(int which, int on)
{
    if (which < 0 || which >= REIPAN_CHEAT_COUNT || g_on[which] == (on != 0))
    {
        return;
    }
    g_on[which] = on != 0;
    ReiPan_LogPrintf("[cheats] %d %s\n", which, g_on[which] ? "on" : "off");
}

void ReiPan_CheatsAddPoints(int points)
{
    if (points > 0 && ReiPan_WarpInGame())
    {
        IngameWrkAddPoint(points);
    }
}
"""

for _name, _body in (("reipan_cheats.h", cheats_h), ("reipan_cheats.cpp", cheats_cpp)):
    with open(os.path.join(CHEAT_DIR, _name), "w", newline="\n") as _f:
        _f.write(_body)
    print("wrote", os.path.join(CHEAT_DIR, _name))

# run the cheats next to the Assists work, at the top of every frame
patch(ASSIST_CPP,
      '#include "reipan/debug/reipan_assists.h"\n',
      '#include "reipan/debug/reipan_assists.h"\n'
      '#include "reipan/debug/reipan_cheats.h"\n')
patch(ASSIST_CPP,
      "    if (g_unlock_all)\n    {\n        UnlockAll();\n    }\n}\n",
      "    if (g_unlock_all)\n    {\n        UnlockAll();\n    }\n    ReiPan_CheatsFrame();\n}\n")

patch(CHEAT_OPT,
      '#include "../gameplay/reipan_over_shoulder.h"\n',
      '#include "../gameplay/reipan_over_shoulder.h"\n'
      '#include "../debug/reipan_assists.h"\n'
      '#include "../debug/reipan_cheats.h"\n')

cheats_page = r"""Page CheatsPage()
{
    Page page{"cheats", "Cheats", {}};
    std::vector<Row> &rows = page.rows;

    rows.push_back(Heading("In the game"));
    rows.push_back(Toggle(
        "Infinite health",
        Fixed("Every player is put back to full HP at the start of every frame. "
              "Hits still play their reaction."),
        [] { return ReiPan_CheatGet(REIPAN_CHEAT_HEALTH) != 0; },
        [](bool on) { ReiPan_CheatSet(REIPAN_CHEAT_HEALTH, on ? 1 : 0); }));
    rows.push_back(Toggle(
        "Infinite flashes",
        Fixed("The flash count is refilled every frame."),
        [] { return ReiPan_CheatGet(REIPAN_CHEAT_FLASH) != 0; },
        [](bool on) { ReiPan_CheatSet(REIPAN_CHEAT_FLASH, on ? 1 : 0); }));
    rows.push_back(Toggle(
        "Infinite film",
        Fixed("Every film is kept at the most the camera can carry."),
        [] { return ReiPan_CheatGet(REIPAN_CHEAT_FILM) != 0; },
        [](bool on) { ReiPan_CheatSet(REIPAN_CHEAT_FILM, on ? 1 : 0); }));
    rows.push_back(Toggle(
        "Infinite healing items",
        Fixed("The healing items are kept at the most one player can hold."),
        [] { return ReiPan_CheatGet(REIPAN_CHEAT_HEAL_ITEMS) != 0; },
        [](bool on) { ReiPan_CheatSet(REIPAN_CHEAT_HEAL_ITEMS, on ? 1 : 0); }));
    rows.push_back(Action(
        "Camera points",
        Fixed("Adds 100,000 points to spend on the camera upgrades (the most "
              "the game holds is 999,999). Works once a game is running."),
        "Add", [] { ReiPan_CheatsAddPoints(100000); }));

    rows.push_back(Heading("Unlocks"));
    rows.push_back(Toggle(
        "Unlock everything",
        Fixed("Opens every difficulty (Hard and Nightmare), the content a cleared "
              "game has (memos, the soul list, both endings' gallery movies), "
              "every bonus-shop item and every extra-mission group. It is put "
              "back at the start of every frame while it is on, so a new game or "
              "a loaded save has it too; turning it off stops it and leaves what "
              "was set."),
        [] { return ReiPan_AssistsUnlockAll() != 0; },
        [](bool on) { ReiPan_AssistsSetUnlockAll(on ? 1 : 0); }));
    return page;
}

"""
patch(CHEAT_OPT,
      "void BuildPages()\n{\n    g_opt.pages.clear();\n",
      cheats_page + "void BuildPages()\n{\n    g_opt.pages.clear();\n")
patch(CHEAT_OPT,
      "    g_opt.pages.push_back(CameraPage());\n",
      "    g_opt.pages.push_back(CameraPage());\n"
      "    g_opt.pages.push_back(CheatsPage());\n")
