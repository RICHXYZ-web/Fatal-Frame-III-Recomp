#!/usr/bin/env python3
"""
Android: use a PCSX2 style KTX1/ASTC texture pack.

Put the .ktx files in /sdcard/FatalFrame3/TextureHD/replacements/ (sub-folders
are read too).  Without that folder nothing changes.

Run from the repo root AFTER apply_touch.py (it needs the texture name code):

    python3 apply_texhd.py
"""
import sys

GS = "src/reipan/gs/reipan_gs.cpp"
R = "src/reipan/rendering/reipan_renderer.cpp"


def patch(path, old, new):
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    eol = "\r\n" if "\r\n" in text else "\n"
    old = old.replace("\r\n", "\n").replace("\n", eol)
    new = new.replace("\r\n", "\n").replace("\n", eol)
    if new in text:
        return
    if text.count(old) != 1:
        sys.exit("ERROR: expected 1 match in %s, found %d for:\n%s"
                 % (path, text.count(old), old))
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(old, new))
    print("patched:", path)


# ---- GS side: keep the name of the texture being downloaded ---------------------
patch(GS, "static void ReiPan_TexLog(const sceGsTex0 *tex0)\n{\n",
      'static char reipan_tex_name[64];\n\n'
      'extern "C" const char *ReiPan_AndroidTexName(void)\n'
      '{\n    return reipan_tex_name;\n}\n\n'
      "static void ReiPan_TexLog(const sceGsTex0 *tex0)\n{\n"
      "    reipan_tex_name[0] = '\\0';\n")
patch(GS, "if (lines >= 4000 || tw > 1024", "if (tw > 1024")
patch(GS,
      "    if (!seen.insert(tex_hash ^ (clut_hash * 0x9e3779b97f4a7c15ull) ^ bits).second)\n",
      '    if (pal)\n'
      '        snprintf(reipan_tex_name, sizeof(reipan_tex_name), "%llx-%llx-%08x",\n'
      '                 (unsigned long long)tex_hash, (unsigned long long)clut_hash, bits);\n'
      '    else\n'
      '        snprintf(reipan_tex_name, sizeof(reipan_tex_name), "%llx-%08x",\n'
      '                 (unsigned long long)tex_hash, bits);\n'
      '    if (lines >= 4000)\n'
      '        return;\n'
      "    if (!seen.insert(tex_hash ^ (clut_hash * 0x9e3779b97f4a7c15ull) ^ bits).second)\n")

# ---- renderer side: load the KTX file instead of the PS2 picture ----------------
LOADER = r'''#ifdef __ANDROID__
constexpr const char *kHdFolder = "/sdcard/FatalFrame3/TextureHD/replacements";
constexpr size_t kHdBudget = 384u * 1024u * 1024u; /* GPU bytes; then originals */

/* "hash-clut-bits_anything.ktx" -> "hash-clut-bits" */
std::string ReiPanHdKey(const std::string &stem)
{
    const size_t dash = stem.rfind('-');
    if (dash == std::string::npos)
        return stem;
    const size_t tail = stem.find('_', dash);
    return tail == std::string::npos ? stem : stem.substr(0, tail);
}

const std::unordered_map<std::string, std::string> &ReiPanHdIndex()
{
    static std::unordered_map<std::string, std::string> index;
    static bool scanned = false;
    if (scanned)
        return index;
    scanned = true;
    std::error_code ec;
    std::filesystem::recursive_directory_iterator it(kHdFolder, ec), end;
    for (; !ec && it != end; it.increment(ec))
    {
        if (it->path().extension() != ".ktx")
            continue;
        const std::string stem = it->path().stem().string();
        const std::string key = ReiPanHdKey(stem);
        if (stem == key)
            index[key] = it->path().string(); /* the exact name wins */
        else
            index.emplace(key, it->path().string());
    }
    SDL_Log("ReiPan hd: %d files indexed", (int)index.size());
    return index;
}

SDL_GPUTexture *ReiPanHdLoad(const std::string &path, size_t &gpu_bytes)
{
    size_t size = 0;
    unsigned char *data = (unsigned char *)SDL_LoadFile(path.c_str(), &size);
    if (data == nullptr)
        return nullptr;
    struct Free { void *p; ~Free() { SDL_free(p); } } guard{data};

    static const unsigned char magic[12] =
        {0xAB, 'K', 'T', 'X', ' ', '1', '1', 0xBB, '\r', '\n', 0x1A, '\n'};
    uint32_t h[13];
    if (size < 64 || std::memcmp(data, magic, 12) != 0)
        return nullptr;
    std::memcpy(h, data + 12, sizeof(h));
    const uint32_t width = h[6], height = h[7], levels = h[11], kv = h[12];
    SDL_GPUTextureFormat format;
    uint32_t block;
    switch (h[4])
    {
    case 0x93B0: format = SDL_GPU_TEXTUREFORMAT_ASTC_4x4_UNORM; block = 4; break;
    case 0x93B2: format = SDL_GPU_TEXTUREFORMAT_ASTC_5x5_UNORM; block = 5; break;
    case 0x93B4: format = SDL_GPU_TEXTUREFORMAT_ASTC_6x6_UNORM; block = 6; break;
    case 0x93B7: format = SDL_GPU_TEXTUREFORMAT_ASTC_8x8_UNORM; block = 8; break;
    default: return nullptr;
    }
    if (h[0] != 0x04030201u || width == 0 || height == 0 || width > 4096 ||
        height > 4096 || levels == 0 || levels > 13 || kv > size - 64 ||
        !SDL_GPUTextureSupportsFormat(g_device, format, SDL_GPU_TEXTURETYPE_2D,
                                      SDL_GPU_TEXTUREUSAGE_SAMPLER))
        return nullptr;

    size_t at = 64 + (size_t)kv, total = 0;
    size_t offset[13], bytes[13];
    for (uint32_t i = 0; i < levels; i++)
    {
        const uint32_t w = SDL_max(1u, width >> i), ht = SDL_max(1u, height >> i);
        uint32_t n = 0;
        if (at + 4 > size)
            return nullptr;
        std::memcpy(&n, data + at, 4);
        at += 4;
        if (n != ((w + block - 1) / block) * ((ht + block - 1) / block) * 16u ||
            n > size - at)
            return nullptr;
        offset[i] = at;
        bytes[i] = n;
        total += n;
        at += (n + 3u) & ~3u;
    }

    SDL_GPUTextureCreateInfo info{};
    info.type = SDL_GPU_TEXTURETYPE_2D;
    info.format = format;
    info.usage = SDL_GPU_TEXTUREUSAGE_SAMPLER;
    info.width = width;
    info.height = height;
    info.layer_count_or_depth = 1;
    info.num_levels = levels;
    info.sample_count = SDL_GPU_SAMPLECOUNT_1;
    SDL_GPUTexture *texture = SDL_CreateGPUTexture(g_device, &info);
    if (texture == nullptr)
        return nullptr;

    SDL_GPUTransferBufferCreateInfo transfer_info{};
    transfer_info.usage = SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD;
    transfer_info.size = (Uint32)total;
    SDL_GPUTransferBuffer *transfer =
        SDL_CreateGPUTransferBuffer(g_device, &transfer_info);
    unsigned char *mapped = transfer == nullptr ? nullptr :
        (unsigned char *)SDL_MapGPUTransferBuffer(g_device, transfer, false);
    SDL_GPUCommandBuffer *cmd =
        mapped == nullptr ? nullptr : SDL_AcquireGPUCommandBuffer(g_device);
    bool ok = false;
    if (cmd != nullptr)
    {
        for (size_t i = 0, to = 0; i < levels; to += bytes[i], i++)
            std::memcpy(mapped + to, data + offset[i], bytes[i]);
        SDL_UnmapGPUTransferBuffer(g_device, transfer);
        SDL_GPUCopyPass *copy = SDL_BeginGPUCopyPass(cmd);
        Uint32 from = 0;
        for (uint32_t i = 0; i < levels; i++)
        {
            SDL_GPUTextureTransferInfo src{};
            src.transfer_buffer = transfer;
            src.offset = from;
            SDL_GPUTextureRegion dst{};
            dst.texture = texture;
            dst.mip_level = i;
            dst.w = SDL_max(1u, width >> i);
            dst.h = SDL_max(1u, height >> i);
            dst.d = 1;
            SDL_UploadToGPUTexture(copy, &src, &dst, false);
            from += (Uint32)bytes[i];
        }
        SDL_EndGPUCopyPass(copy);
        ok = SDL_SubmitGPUCommandBuffer(cmd);
    }
    if (transfer != nullptr)
        SDL_ReleaseGPUTransferBuffer(g_device, transfer);
    if (!ok)
    {
        LogSdlError("ReiPan hd upload");
        SDL_ReleaseGPUTexture(g_device, texture);
        return nullptr;
    }
    gpu_bytes = total;
    return texture;
}

/* width/height stay the PS2 size: texture coordinates are worked out from it. */
TextureEntry *ReiPanHdTexture(uint64_t hash, int width, int height)
{
    static size_t used;
    static int replaced;
    const auto &index = ReiPanHdIndex();
    const auto found = index.find(ReiPan_AndroidTexName());
    if (found == index.end() || used >= kHdBudget)
        return nullptr;
    size_t bytes = 0;
    SDL_GPUTexture *texture = ReiPanHdLoad(found->second, bytes);
    if (texture == nullptr)
    {
        SDL_Log("ReiPan hd: cannot use %s", found->second.c_str());
        return nullptr;
    }
    used += bytes;
    if (++replaced % 25 == 1)
        SDL_Log("ReiPan hd: %d textures replaced, %d MB", replaced,
                (int)(used >> 20));
    TextureEntry entry{texture, width, height, hash, true};
    return &g_texture_cache.emplace(hash, entry).first->second;
}
#endif

'''

patch(R, '#include "reipan_renderer.h"\n',
      '#include "reipan_renderer.h"\n'
      '#ifdef __ANDROID__\n'
      '#include <filesystem>\n'
      '#include <string>\n'
      '#include <unordered_map>\n'
      'extern "C" const char *ReiPan_AndroidTexName(void);\n'
      '#endif\n')
patch(R, "TextureEntry *GetTexture(const sceGsTex0 *tex0)\n{\n",
      LOADER + "TextureEntry *GetTexture(const sceGsTex0 *tex0)\n{\n")
# GetTextureRawAlpha() has the same call; the trailing lines pick GetTexture().
CREATE = ("    TextureEntry *entry = CreatePendingTexture(\n"
          "        hash, 1 << tex0->TW, 1 << tex0->TH, std::move(rgba));\n")
AFTER = ("    if (entry == nullptr)\n    {\n        return nullptr;\n    }\n\n"
         "    g_texture_creates++;\n    RegisterTex0CacheEntry(tex0_value, tex0, entry);\n")
patch(R, CREATE + AFTER,
      "    TextureEntry *entry = nullptr;\n"
      "#ifdef __ANDROID__\n"
      "    entry = ReiPanHdTexture(hash, 1 << tex0->TW, 1 << tex0->TH);\n"
      "#endif\n"
      "    if (entry == nullptr)\n"
      "        entry = CreatePendingTexture(\n"
      "            hash, 1 << tex0->TW, 1 << tex0->TH, std::move(rgba));\n" + AFTER)
