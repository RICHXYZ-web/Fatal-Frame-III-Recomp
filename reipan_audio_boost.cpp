/* Louder game audio on a phone.
 *
 * The game mixes at the level the PS2 produced, which a phone speaker or a pair
 * of earphones plays quietly even with the media volume at its top, voices most
 * of all.  Every playback device the game opens gets one post-mix stage: a gain,
 * then a soft limiter so the louder moments round off instead of clipping.
 *
 * The game's own audio code is untouched.  The Android link wraps the two SDL
 * calls that open a playback device (-Wl,--wrap=..., see the CMake patch in
 * apply_touch.py), so every use of them lands here first and the real call
 * follows.
 *
 * REIPAN_AUDIO_GAIN: 1.0 is the game's own level; 2.6 is about +8 dB.  Lower it
 * if loud effects sound harsh.
 *
 * Loop guard.  When the game stops feeding fresh sound (it has stalled, or a
 * streaming buffer is not refilled in time) the output replays its last block,
 * a stretch of about a sixth of a second, over and over.  That replay is exact,
 * which real sound never is, so it is easy to spot: the guard compares the last
 * ~0.15 s with the sound a replay-length earlier four times a second, and when
 * that matches almost perfectly for a full second the output is faded out until
 * fresh sound returns.  Silence beats a stuck loop.  REIPAN_AUDIO_LOOP_GUARD 0
 * switches it off. */
#ifdef __ANDROID__
#include <SDL3/SDL_audio.h>

#include <cmath>
#include <cstring>
#include <new>

#ifndef REIPAN_AUDIO_GAIN
#define REIPAN_AUDIO_GAIN 2.6f
#endif

#ifndef REIPAN_AUDIO_LOOP_GUARD
#define REIPAN_AUDIO_LOOP_GUARD 1
#endif

namespace
{

/* One per playback device. */
struct Guard
{
    static constexpr int kDecimate = 8;      // history is kept at freq / 8
    static constexpr int kHistory  = 8192;   // ~1.4 s at 48 kHz
    static constexpr int kWindow   = 1280;   // compared stretch, ~0.21 s
    static constexpr int kCheckEvery = 1500; // decimated samples, ~0.25 s

    static constexpr int kFull       = 16384; // full-rate history, ~0.34 s at 48 kHz
    static constexpr int kFullWindow = 4096;  // stretch compared at full rate

    float hist[kHistory];
    float full[kFull];
    long  full_written = 0;
    long  written     = 0;   // decimated samples ever stored
    int   acc_count   = 0;
    float acc         = 0.0f;
    int   since_check = 0;
    int   hits        = 0;   // consecutive checks that found an exact replay
    bool  muted       = false;
    float gain        = 1.0f;

    void push(float mono)
    {
        full[full_written % kFull] = mono;
        full_written++;
        acc += mono;
        if (++acc_count == kDecimate)
        {
            hist[written % kHistory] = acc / (float)kDecimate;
            written++;
            since_check++;
            acc       = 0.0f;
            acc_count = 0;
        }
    }

    float at(long index) const { return hist[index % kHistory]; }

    float full_at(long index) const { return full[index % kFull]; }

    /* Does the output of the last ~0.1 s repeat sound from one replay length
     * earlier (0.06 .. 0.2 s)?  A coarse search over the thinned-out history
     * finds the likely length, then the full-rate samples around it decide.  A
     * replay may start at any sample, so the coarse match only has to be the
     * best of its lot, not a perfect one.  False when it is too quiet to say. */
    bool check(int freq, float *best_out)
    {
        const int lag_lo = (int)(0.06f * (float)freq / kDecimate);
        const int lag_hi = (int)(0.20f * (float)freq / kDecimate);
        if (written < kWindow + lag_hi + 1 || lag_hi + kWindow >= kHistory ||
            full_written < kFullWindow + (lag_hi + 2) * kDecimate)
        {
            return false;
        }

        const long end = written;             // window is [end - kWindow, end)
        double     ea  = 0.0;
        for (int i = 0; i < kWindow; i++)
        {
            const float v = at(end - kWindow + i);
            ea += (double)v * v;
        }
        if (std::sqrt(ea / kWindow) < 0.002)
        {
            return false;                     // silence repeats trivially; ignore it
        }

        float best     = 0.0f;
        int   best_lag = lag_lo;
        for (int lag = lag_lo; lag <= lag_hi; lag++)
        {
            double dot = 0.0, eb = 0.0;
            for (int i = 0; i < kWindow; i++)
            {
                const float a = at(end - kWindow + i);
                const float b = at(end - kWindow + i - lag);
                dot += (double)a * b;
                eb += (double)b * b;
            }
            if (eb > 1e-12)
            {
                const float c = (float)(dot / std::sqrt(ea * eb));
                if (c > best)
                {
                    best     = c;
                    best_lag = lag;
                }
            }
        }
        if (best < 0.5f)
        {
            *best_out = best;                 // nothing close: no need to look closer
            return true;
        }

        const long fend = full_written;       // window is [fend - kFullWindow, fend)
        double     fa   = 0.0;
        for (int i = 0; i < kFullWindow; i++)
        {
            const float v = full_at(fend - kFullWindow + i);
            fa += (double)v * v;
        }
        float fbest = 0.0f;
        for (int lag = best_lag * kDecimate - kDecimate; lag <= best_lag * kDecimate + kDecimate; lag++)
        {
            double dot = 0.0, fb = 0.0;
            for (int i = 0; i < kFullWindow; i++)
            {
                const float a = full_at(fend - kFullWindow + i);
                const float b = full_at(fend - kFullWindow + i - lag);
                dot += (double)a * b;
                fb += (double)b * b;
            }
            if (fb > 1e-12 && fa > 1e-12)
            {
                const float c = (float)(dot / std::sqrt(fa * fb));
                if (c > fbest)
                {
                    fbest = c;
                }
            }
        }
        *best_out = fbest;
        return true;
    }
};

void SDLCALL AudioBoost(void *userdata, const SDL_AudioSpec *spec, float *buffer, int buflen)
{
    if (spec == nullptr || spec->format != SDL_AUDIO_F32)
    {
        return;
    }

    const int count    = buflen / (int)sizeof(float);
    const int channels = spec->channels > 0 ? spec->channels : 1;

#if REIPAN_AUDIO_LOOP_GUARD
    Guard *guard = static_cast<Guard *>(userdata);
    if (guard != nullptr)
    {
        for (int i = 0; i + channels <= count; i += channels)
        {
            float mono = 0.0f;
            for (int c = 0; c < channels; c++)
            {
                mono += buffer[i + c];
            }
            guard->push(mono / (float)channels);
        }

        if (guard->since_check >= Guard::kCheckEvery)
        {
            guard->since_check = 0;
            float best         = 0.0f;
            if (guard->check(spec->freq, &best))
            {
                if (best >= 0.985f)
                {
                    if (guard->hits < 1000)
                    {
                        guard->hits++;
                    }
                }
                else if (best < 0.95f)
                {
                    guard->hits = 0;
                }
            }
            else
            {
                guard->hits = 0;
            }
            guard->muted = guard->hits >= 4;
        }

        /* A 50 ms fade either way, so it never clicks. */
        const float step   = 1.0f / (0.05f * (float)(spec->freq > 0 ? spec->freq : 48000));
        const float target = guard->muted ? 0.0f : 1.0f;
        for (int i = 0; i + channels <= count; i += channels)
        {
            if (guard->gain < target)
            {
                guard->gain = guard->gain + step > target ? target : guard->gain + step;
            }
            else if (guard->gain > target)
            {
                guard->gain = guard->gain - step < target ? target : guard->gain - step;
            }
            for (int c = 0; c < channels; c++)
            {
                buffer[i + c] *= guard->gain;
            }
        }
    }
#else
    (void)userdata;
#endif

    /* tanh(x) as x (27 + x^2) / (27 + 9 x^2): exact at 0 and at +-3 (1.0), so
     * small sounds are scaled almost linearly and big ones flatten out below
     * full scale. */
    for (int i = 0; i < count; i++)
    {
        float x = buffer[i] * REIPAN_AUDIO_GAIN;
        if (x > 3.0f)
        {
            x = 3.0f;
        }
        else if (x < -3.0f)
        {
            x = -3.0f;
        }
        const float x2 = x * x;
        buffer[i]      = x * (27.0f + x2) / (27.0f + 9.0f * x2);
    }
}

void Attach(SDL_AudioDeviceID device)
{
    if (device != 0)
    {
        Guard *guard = new (std::nothrow) Guard();   // lives as long as the device
        if (guard != nullptr)
        {
            std::memset(guard->hist, 0, sizeof(guard->hist));
            std::memset(guard->full, 0, sizeof(guard->full));
        }
        SDL_SetAudioPostmixCallback(device, AudioBoost, guard);
    }
}

} // namespace

extern "C"
{
SDL_AudioStream *__real_SDL_OpenAudioDeviceStream(SDL_AudioDeviceID devid,
                                                  const SDL_AudioSpec *spec,
                                                  SDL_AudioStreamCallback callback,
                                                  void *userdata);
SDL_AudioDeviceID __real_SDL_OpenAudioDevice(SDL_AudioDeviceID devid, const SDL_AudioSpec *spec);

SDL_AudioStream *__wrap_SDL_OpenAudioDeviceStream(SDL_AudioDeviceID devid,
                                                  const SDL_AudioSpec *spec,
                                                  SDL_AudioStreamCallback callback,
                                                  void *userdata)
{
    SDL_AudioStream *stream = __real_SDL_OpenAudioDeviceStream(devid, spec, callback, userdata);
    if (stream != nullptr)
    {
        Attach(SDL_GetAudioStreamDevice(stream));
    }
    return stream;
}

SDL_AudioDeviceID __wrap_SDL_OpenAudioDevice(SDL_AudioDeviceID devid, const SDL_AudioSpec *spec)
{
    const SDL_AudioDeviceID device = __real_SDL_OpenAudioDevice(devid, spec);
    Attach(device);
    return device;
}
}
#endif
