#!/usr/bin/env python3
"""
Performance for the Helio G99 class: a steady 30 fps tick at the resolution the
player picked.  Run from the repo root, after apply_touch.py:

    python3 apply_perf.py

 1. No more dynamic resolution.  The pixel count stays whatever Options says.
 2. Frame skip, OFF (kFrameSkip): on the phone it made the picture stutter
    without bringing the game back to 30.  The renderer already records a "logical frame" (one game tick)
    and only does the GPU work when a present is due (that is how the
    "presentation interval" option works).  When a tick comes in late -- longer
    than 42 ms against the 33.3 ms of a 30 fps game -- the next frame's present
    is skipped.  The game keeps its speed and its sound stays in step; what is
    dropped is a picture, not time.  Never two skips in a row.
 3. A line in reipan.log every five seconds with the real numbers: ticks per
    second, the slowest tick, how long the presents take, and how many frames
    were skipped.
 4. The game code is built for speed (-O3, no errno on maths functions).
"""
import glob
import re
import sys

R = "src/reipan/rendering/reipan_renderer.cpp"


def patch(path, old, new):
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    if new in text:
        print("already patched:", path)
        return
    if text.count(old) != 1:
        sys.exit("ERROR: expected 1 match in %s, found %d for:\n%s" % (path, text.count(old), old))
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(old, new))
    print("patched:", path)


# ---- 1. dynamic resolution off -----------------------------------------------
patch(R,
      "// REIPAN_FF3_DYNRES_BEGIN\nstatic void ReiPanAdaptResolution(void)\n{\n",
      "// REIPAN_FF3_DYNRES_BEGIN\n"
      "/* The resolution is the player's choice; it is no longer traded for speed. */\n"
      "static constexpr bool kAdaptResolution = false;\n"
      "static void ReiPanAdaptResolution(void)\n{\n")
patch(R,
      "        if (++slow >= 24 && g_dyn_res > 0.501f)\n",
      "        if (kAdaptResolution && ++slow >= 24 && g_dyn_res > 0.501f)\n")

# ---- 2 + 3. frame skip and the numbers ---------------------------------------
frameskip = r"""#ifdef __ANDROID__
// REIPAN_FF3_FRAMESKIP_BEGIN
/*
 * Frame skip.  A tick that took longer than kLateTickMs means the game fell
 * behind its 30 Hz; the next frame's present (all of the GPU work and the work
 * of recording it) is skipped, exactly as the presentation interval does it, so
 * the following tick starts sooner and the game catches up instead of running
 * in slow motion.  Never two in a row, so the picture never freezes.
 */
constexpr bool  kFrameSkip  = false;
constexpr float kLateTickMs = 42.0f;

Uint64 g_fs_last_ns      = 0;
Uint64 g_fs_window_ns    = 0;
bool   g_fs_skipped_last = false;
double g_fs_present_ms   = 0.0;
int    g_fs_ticks        = 0;
int    g_fs_skips        = 0;
int    g_fs_presents     = 0;
double g_fs_tick_sum     = 0.0;
double g_fs_tick_max     = 0.0;
double g_fs_present_sum  = 0.0;

void ReiPanFrameSkipResetWindow(Uint64 now)
{
    g_fs_window_ns   = now;
    g_fs_ticks       = 0;
    g_fs_skips       = 0;
    g_fs_presents    = 0;
    g_fs_tick_sum    = 0.0;
    g_fs_tick_max    = 0.0;
    g_fs_present_sum = 0.0;
}

bool ReiPanFrameSkip(bool present)
{
    const Uint64 now  = SDL_GetTicksNS();
    const Uint64 prev = g_fs_last_ns;
    g_fs_last_ns      = now;

    if (prev == 0)
    {
        ReiPanFrameSkipResetWindow(now);
        return present;
    }

    const float ms = (float)(now - prev) / 1.0e6f;
    if (ms > 250.0f)
    {
        /* A load, a pause or a resize is not a late tick. */
        g_fs_skipped_last = false;
        ReiPanFrameSkipResetWindow(now);
        return present;
    }

    g_fs_ticks++;
    g_fs_tick_sum += ms;
    if (ms > g_fs_tick_max)
    {
        g_fs_tick_max = ms;
    }

    bool out = present;
    if (kFrameSkip && present && !g_fs_skipped_last && ms > kLateTickMs)
    {
        out = false;
        g_fs_skips++;
    }
    g_fs_skipped_last = present && !out;

    if (now - g_fs_window_ns >= 5000000000ull && g_fs_ticks > 0)
    {
        const double avg = g_fs_tick_sum / g_fs_ticks;
        SDL_Log("ReiPan perf: %.1f ticks/s, tick %.1f ms avg / %.0f ms worst, "
                "present work %.1f ms, %d of %d frames skipped",
                1000.0 / avg, avg, g_fs_tick_max,
                g_fs_presents > 0 ? g_fs_present_sum / g_fs_presents : 0.0,
                g_fs_skips, g_fs_ticks);
        ReiPanFrameSkipResetWindow(now);
    }
    return out;
}

void ReiPanFrameSkipNotePresent(double ms)
{
    g_fs_present_ms = ms;
    g_fs_present_sum += ms;
    g_fs_presents++;
}
// REIPAN_FF3_FRAMESKIP_END
#endif

"""
patch(R,
      "bool ShouldPresentFrame()\n{\n    int interval = g_present_interval <= 0 ? 1 : g_present_interval;\n"
      "    bool present = (g_present_counter % interval) == 0;\n\n    g_present_counter++;\n    return present;\n}\n",
      frameskip +
      "bool ShouldPresentFrame()\n{\n    int interval = g_present_interval <= 0 ? 1 : g_present_interval;\n"
      "    bool present = (g_present_counter % interval) == 0;\n\n    g_present_counter++;\n"
      "#ifdef __ANDROID__\n    present = ReiPanFrameSkip(present);\n#endif\n"
      "    return present;\n}\n")

patch(R,
      "    if (g_frame_active && (present_due || g_pause_capture_pending))\n"
      "    {\n        presented = PresentLogicalFrame();\n    }\n",
      "    if (g_frame_active && (present_due || g_pause_capture_pending))\n    {\n"
      "#ifdef __ANDROID__\n        const Uint64 present_start_ns = SDL_GetTicksNS();\n#endif\n"
      "        presented = PresentLogicalFrame();\n"
      "#ifdef __ANDROID__\n"
      "        ReiPanFrameSkipNotePresent((double)(SDL_GetTicksNS() - present_start_ns) / 1.0e6);\n"
      "#endif\n    }\n")

# ---- 4. the game code, built for speed ---------------------------------------
with open("CMakeLists.txt", encoding="utf-8", newline="") as f:
    cmake = f.read()
if "REIPAN_ANDROID_PERF:flags" in cmake:
    print("already patched: CMakeLists.txt")
else:
    new, n = re.subn(
        r"target_link_libraries\(ReiPan PRIVATE[^)]*\)",
        lambda m: m.group(0) +
        "\n\nif(ANDROID) # REIPAN_ANDROID_PERF:flags\n"
        "    # The game code is the hot part: -O3, and no errno on sqrt and friends so\n"
        "    # they become one instruction.\n"
        "    target_compile_options(ReiPan PRIVATE -O3 -fno-math-errno -fno-trapping-math)\n"
        "endif()",
        cmake, count=1)
    if n != 1:
        sys.exit("ERROR: no target_link_libraries(ReiPan ...) in CMakeLists.txt")
    with open("CMakeLists.txt", "w", encoding="utf-8", newline="") as f:
        f.write(new)
    print("patched: CMakeLists.txt")
