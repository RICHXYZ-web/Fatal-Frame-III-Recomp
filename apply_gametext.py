#!/usr/bin/env python3
"""
The game's own text (dialogue, notes, items) for ReiPan.  Run from the repo root,
after apply_lang.py:

    python3 apply_gametext.py

It replaces the message dumper that apply_lang.py wrote (reipan_msgdump.cpp) with
a version that

  * retries until the message data is really loaded (the first dump attempt of the
    older version ran too early and gave up for the whole run),
  * writes the text readable, as well as in hex:
        /storage/emulated/0/FatalFrame3/msgtext_lang<N>.txt   (letters, {br} ...)
        /storage/emulated/0/FatalFrame3/msgdump_lang<N>.txt   (the bytes, in hex)
    when an empty dump_messages.txt exists in that folder, and
  * lets the game read its text from a file of your own instead of the disc's:
        /storage/emulated/0/FatalFrame3/messages_override.bin
    which must hold the same kind of message data (the whole language file).
"""
import glob
import os
import sys


def only(pattern):
    found = glob.glob(pattern, recursive=True)
    if len(found) != 1:
        sys.exit("ERROR: expected one %s, found %d" % (pattern, len(found)))
    return found[0]


def patch(path, old, new, count=1):
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    if new in text:
        print("already patched:", path)
        return
    if text.count(old) != count:
        sys.exit("ERROR: expected %d match(es) in %s, found %d for:\n%s"
                 % (count, path, text.count(old), old))
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(old, new))
    print("patched:", path)


MSGDUMP = only("src/**/reipan_msgdump.cpp")

CPP = r'''/* ==========================================================================
 *  reipan/reipan_ui/reipan_msgdump.cpp  --  the game's message data
 *
 *  message.c asks ReiPan_MsgData() for the start of the message data every time
 *  it looks a message up (GetMsgDataAddr).  This returns it unchanged, with two
 *  additions that exist for translating the game:
 *
 *  1. If the file
 *         /storage/emulated/0/FatalFrame3/messages_override.bin
 *     exists, its contents are returned instead of the disc's data.  It has to be
 *     a whole message data file of the same kind: two levels of offset tables,
 *     then byte streams of glyph numbers.
 *
 *  2. If an empty file
 *         /storage/emulated/0/FatalFrame3/dump_messages.txt
 *     exists, the data in use is written out once, as soon as it looks like
 *     message data (it is not there yet when the game first asks):
 *         msgtext_lang<N>.txt   T<type> I<id> : <text>
 *         msgdump_lang<N>.txt   T<type> I<id> : <bytes in hex>
 *     (with "_override" in the name when the override file is the data in use).
 *
 *  Text: bank 0 of the font, in the order of its picture (font page 0, 21 glyphs
 *  to a row): 1-26 A-Z, 27-52 a-z, 53-62 and 63-72 the digits, then punctuation,
 *  accented letters and the four button symbols.  Codes: {br} line break, {page}
 *  page end, {cur} back to the usual colour, {col:xx} {arr:xx} {num:xx} their one
 *  byte, {bank<K>:<glyph>} a glyph of another bank, {g:<glyph>} a glyph this
 *  table has no letter for.
 * ======================================================================== */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <string>
#include <vector>

#ifndef REIPAN_MSGDUMP_DIR
#define REIPAN_MSGDUMP_DIR "/storage/emulated/0/FatalFrame3/"
#endif

#ifdef __ANDROID__
#include <SDL3/SDL_log.h>
#define MSGDUMP_LOG(...) SDL_Log(__VA_ARGS__)
#else
#define MSGDUMP_LOG(...) ((void)0)
#endif

namespace
{
std::vector<unsigned char> g_override;
bool g_override_tried = false;
bool g_flag_checked   = false;
bool g_flag_present   = false;
bool g_dumped         = false;
int  g_attempts       = 0;

const char *g_glyph[256];
bool g_glyph_ready = false;

void BuildGlyphTable()
{
    static char letters[52][2];
    static char digits[10][2];
    for (int i = 0; i < 26; i++)
    {
        letters[i][0]      = (char)('A' + i);
        letters[26 + i][0] = (char)('a' + i);
        g_glyph[1 + i]     = letters[i];
        g_glyph[27 + i]    = letters[26 + i];
    }
    for (int i = 0; i < 10; i++)
    {
        digits[i][0]    = (char)('0' + i);
        g_glyph[53 + i] = digits[i];
        g_glyph[63 + i] = digits[i];
    }
    g_glyph[0]  = " ";
    g_glyph[73] = "{circle}";
    g_glyph[74] = "{cross}";
    g_glyph[75] = "{triangle}";
    g_glyph[76] = "{square}";
    g_glyph[77] = "(";
    g_glyph[78] = ")";
    g_glyph[79] = ",";
    g_glyph[80] = "?";
    g_glyph[81] = "!";
    g_glyph[82] = "/";
    g_glyph[83] = "\xc2\xb7";          // middle dot
    g_glyph[84] = ":";
    g_glyph[85] = "\xe2\x89\xa0";      // not equal
    g_glyph[86] = "~";
    g_glyph[87] = "-";
    g_glyph[88] = "\xe2\x80\x99";      // right single quote
    g_glyph[89] = ".";
    g_glyph[109] = "&";
    g_glyph[111] = "\xe2\x80\x9c";     // left double quote
    static const char *upper[] = {"\xc3\x80", "\xc3\x81", "\xc3\x82", "\xc3\x84", "\xc3\x88", "\xc3\x89",
                                  "\xc3\x8a", "\xc3\x8b", "\xc3\x8c", "\xc3\x8d", "\xc3\x8e", "\xc3\x8f",
                                  "\xc3\x92", "\xc3\x93", "\xc3\x94", "\xc3\x96", "\xc3\x99", "\xc3\x9a",
                                  "\xc3\x9b", "\xc3\x9c", "\xc3\x91", "\xc3\x9f"};   // A` A' A^ A: E` ... U: N~ ss
    for (int i = 0; i < 22; i++)
    {
        g_glyph[113 + i] = upper[i];
    }
    static const char *lower[] = {"\xc3\xa0", "\xc3\xa1", "\xc3\xa2", "\xc3\xa4", "\xc3\xa8", "\xc3\xa9",
                                  "\xc3\xaa", "\xc3\xab", "\xc3\xac", "\xc3\xad", "\xc3\xae", "\xc3\xaf",
                                  "\xc3\xb2", "\xc3\xb3", "\xc3\xb4", "\xc3\xb6", "\xc3\xb9", "\xc3\xba",
                                  "\xc3\xbb", "\xc3\xbc"};
    for (int i = 0; i < 20; i++)
    {
        g_glyph[138 + i] = lower[i];
    }
    g_glyph[159] = "(";
    g_glyph[160] = ")";
    g_glyph[161] = "\xc2\xa1";         // inverted !
    g_glyph[162] = "\xc2\xbf";         // inverted ?
    g_glyph[164] = ";";
    g_glyph[165] = "\xe3\x80\x8c";
    g_glyph[166] = "\xe3\x80\x8d";
    g_glyph[170] = "\xc3\xa7";         // c cedilla
    g_glyph[171] = "\xc2\xb0";
    g_glyph[172] = "\xc5\x93";         // oe
    g_glyph[175] = "\xe2\x80\x9e";
    g_glyph[176] = "\xc2\xae";
    g_glyph[177] = "\xc3\xb1";         // n tilde
    g_glyph[178] = "\xc3\x87";         // C cedilla
    g_glyph[179] = "+";
    g_glyph[180] = "\xe2\x80\x9c";
    g_glyph[181] = "\xe2\x80\x9d";
    g_glyph[182] = "\xc2\xb0";
    g_glyph[183] = "%";
    g_glyph[184] = "_";
    g_glyph_ready = true;
}

unsigned Read32(const unsigned char *p)
{
    return (unsigned)p[0] | ((unsigned)p[1] << 8) | ((unsigned)p[2] << 16) | ((unsigned)p[3] << 24);
}

// Length of the stream at p including its 0xff, or 0 if it does not end soon.
unsigned StreamLength(const unsigned char *p)
{
    unsigned i = 0;
    while (i < 8192)
    {
        const unsigned char b = p[i];
        if (b == 0xff)
        {
            return i + 1;
        }
        const bool has_arg = (b >= 0xf0 && b <= 0xf8) || b == 0xfa || b == 0xfc || b == 0xfd;
        i += has_arg ? 2 : 1;
    }
    return 0;
}

std::string Decode(const unsigned char *p, unsigned length)
{
    std::string out;
    char        tmp[48];
    for (unsigned i = 0; i < length; i++)
    {
        const unsigned char b = p[i];
        if (b == 0xff)
        {
            break;
        }
        if (b >= 0xf0 && b <= 0xf8)
        {
            snprintf(tmp, sizeof(tmp), "{bank%u:%u}", (unsigned)(b - 0xf0), (unsigned)p[i + 1]);
            out += tmp;
            i++;
        }
        else if (b == 0xf9)
        {
            out += "{cur}";
        }
        else if (b == 0xfa || b == 0xfc || b == 0xfd)
        {
            snprintf(tmp, sizeof(tmp), "{%s:%02x}", b == 0xfa ? "arr" : (b == 0xfc ? "num" : "col"),
                     (unsigned)p[i + 1]);
            out += tmp;
            i++;
        }
        else if (b == 0xfb)
        {
            out += "{page}";
        }
        else if (b == 0xfe)
        {
            out += "{br}";
        }
        else if (g_glyph[b] != nullptr)
        {
            out += g_glyph[b];
        }
        else
        {
            snprintf(tmp, sizeof(tmp), "{g:%u}", (unsigned)b);
            out += tmp;
        }
    }
    return out;
}

// Does this look like the start of message data?  On success: the number of types.
bool Looks(const unsigned char *top, unsigned *types_out)
{
    /* The header is one offset per message type.  Tables need not follow it in
     * order or be aligned (this disc's first one is at 0x1fbff), so the header
     * ends at the lowest table, or at the first word that cannot be an offset. */
    const unsigned kMaxOffset = 0x400000;
    unsigned       limit      = 256 * 4;
    unsigned       types = 0, good = 0;
    while (types * 4 < limit)
    {
        const unsigned table = Read32(top + types * 4);
        if (table >= kMaxOffset)
        {
            break;
        }
        if (table != 0)
        {
            if (table < limit)
            {
                limit = table;
            }
            if (Read32(top + table) < kMaxOffset)
            {
                good++;
            }
        }
        types++;
    }
    *types_out = types;
    return types >= 4 && good * 4 >= types * 3;
}

bool DumpData(const unsigned char *top, const char *tag, int language)
{
    unsigned types = 0;
    if (!Looks(top, &types))
    {
        return false;
    }

    char hex_path[200], text_path[200];
    snprintf(hex_path, sizeof(hex_path), REIPAN_MSGDUMP_DIR "msgdump_lang%d%s.txt", language, tag);
    snprintf(text_path, sizeof(text_path), REIPAN_MSGDUMP_DIR "msgtext_lang%d%s.txt", language, tag);
    FILE *hex  = fopen(hex_path, "wb");
    FILE *text = fopen(text_path, "wb");
    if (hex == nullptr || text == nullptr)
    {
        MSGDUMP_LOG("ReiPan msgdump: cannot write in %s", REIPAN_MSGDUMP_DIR);
        if (hex != nullptr)
        {
            fclose(hex);
        }
        if (text != nullptr)
        {
            fclose(text);
        }
        return true;  // a folder problem, not a data problem: do not keep trying
    }

    const unsigned kMaxOffset = 0x400000;
    int            messages   = 0;
    for (unsigned t = 0; t < types; t++)
    {
        const unsigned table = Read32(top + t * 4);
        if (table == 0 || table >= kMaxOffset)
        {
            continue;
        }

        // A table ends at the next table, or where a message placed after it begins.
        unsigned limit = table + 8192 * 4;
        for (unsigned other = 0; other < types; other++)
        {
            const unsigned start = Read32(top + other * 4);
            if (start > table && start < limit)
            {
                limit = start;
            }
        }
        unsigned count = 0;
        while (table + count * 4 < limit)
        {
            const unsigned value = Read32(top + table + count * 4);
            if (value >= kMaxOffset)
            {
                break;
            }
            if (value > table && value < limit)
            {
                limit = value;
            }
            count++;
        }

        for (unsigned id = 0; id < count; id++)
        {
            const unsigned offset = Read32(top + table + id * 4);
            if (offset == 0 || offset >= kMaxOffset)
            {
                continue;
            }
            const unsigned length = StreamLength(top + offset);
            if (length == 0)
            {
                continue;
            }
            fprintf(hex, "T%u I%u :", t, id);
            for (unsigned i = 0; i < length; i++)
            {
                fprintf(hex, " %02x", top[offset + i]);
            }
            fputc('\n', hex);
            fprintf(text, "T%u I%u : %s\n", t, id, Decode(top + offset, length).c_str());
            messages++;
        }
    }
    fclose(hex);
    fclose(text);
    MSGDUMP_LOG("ReiPan msgdump: %d messages of language %d written to %s", messages, language, text_path);
    return true;
}

void LoadOverride()
{
    g_override_tried = true;
    FILE *f          = fopen(REIPAN_MSGDUMP_DIR "messages_override.bin", "rb");
    if (f == nullptr)
    {
        return;
    }
    fseek(f, 0, SEEK_END);
    const long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size > 16 && size < 16 * 1024 * 1024)
    {
        g_override.assign((size_t)size + 16, 0xff);  // a stream that runs off the end still ends
        if (fread(g_override.data(), 1, (size_t)size, f) != (size_t)size)
        {
            g_override.clear();
        }
    }
    fclose(f);
    if (g_override.empty())
    {
        MSGDUMP_LOG("ReiPan messages: messages_override.bin is unreadable or the wrong size");
        return;
    }
    unsigned types = 0;
    if (Looks(g_override.data(), &types))
    {
        MSGDUMP_LOG("ReiPan messages: using messages_override.bin (%ld bytes, %u message types) "
                    "instead of the disc's text",
                    size, types);
    }
    else
    {
        MSGDUMP_LOG("ReiPan messages: messages_override.bin does not look like message data "
                    "(first words %08x %08x); using it anyway",
                    Read32(g_override.data()), Read32(g_override.data() + 4));
    }
}
} // namespace

// The message data message.c reads: the override file's, or the disc's.
const unsigned char *ReiPan_MsgData(const unsigned char *top, int language)
{
    if (!g_override_tried)
    {
        LoadOverride();
    }
    const unsigned char *use = g_override.empty() ? top : g_override.data();
    if (use == nullptr)
    {
        return top;
    }

    if (!g_dumped && g_attempts < 20000)
    {
        if (!g_flag_checked)
        {
            g_flag_checked = true;
            FILE *flag     = fopen(REIPAN_MSGDUMP_DIR "dump_messages.txt", "rb");
            if (flag != nullptr)
            {
                fclose(flag);
                g_flag_present = true;
                BuildGlyphTable();
            }
        }
        if (g_flag_present)
        {
            g_attempts++;
            if (DumpData(use, g_override.empty() ? "" : "_override", language))
            {
                g_dumped = true;
            }
            else if (g_attempts == 1 || g_attempts == 200 || g_attempts == 5000)
            {
                MSGDUMP_LOG("ReiPan msgdump: not message data (yet?), attempt %d; first words "
                            "%08x %08x %08x %08x",
                            g_attempts, Read32(use), Read32(use + 4), Read32(use + 8), Read32(use + 12));
            }
        }
    }
    return use;
}
'''

with open(MSGDUMP, "w", encoding="utf-8", newline="\n") as f:
    f.write(CPP)
print("wrote", MSGDUMP)

MSG_C = only("src/**/graph2d/message.c")
patch(MSG_C,
      "void ReiPan_MsgDumpOnce(const unsigned char *top, int language);\n",
      "const unsigned char *ReiPan_MsgData(const unsigned char *top, int language);\n")
patch(MSG_C,
      "    ReiPan_MsgDumpOnce(top, GetSysWrk()->GetLanguage());\n",
      "    top = (u_char *)ReiPan_MsgData(top, GetSysWrk()->GetLanguage());\n")
