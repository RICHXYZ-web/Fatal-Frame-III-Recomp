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
 * if loud effects sound harsh. */
#ifdef __ANDROID__
#include <SDL3/SDL_audio.h>

#ifndef REIPAN_AUDIO_GAIN
#define REIPAN_AUDIO_GAIN 2.6f
#endif

namespace
{

/* tanh(x) as x (27 + x^2) / (27 + 9 x^2): exact at 0 and at +-3 (1.0), so small
 * sounds are scaled almost linearly and big ones flatten out below full scale. */
void SDLCALL AudioBoost(void *, const SDL_AudioSpec *spec, float *buffer, int buflen)
{
    if (spec == nullptr || spec->format != SDL_AUDIO_F32)
    {
        return;
    }

    const int count = buflen / (int)sizeof(float);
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
        SDL_SetAudioPostmixCallback(device, AudioBoost, nullptr);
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
