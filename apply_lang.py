#!/usr/bin/env python3
"""
Indonesian menus for ReiPan (Options and the other pages built in
reipan_rml_options.cpp).  Run from the repo root, after apply_touch.py:

    python3 apply_lang.py

It adds src/reipan/reipan_ui/reipan_ui_lang.{h,cpp} (a table of the menu text in
Indonesian) and puts the lookup where the options page writes its text out.
A "Menu language" choice at the top of Options -> Game switches between English
and Indonesian; the choice is remembered.  The game's own text (dialogue, notes,
items) is not changed by this.

It also adds a text dumper for the translation of the game itself (see
reipan_msgdump.cpp): with an empty file FatalFrame3/dump_messages.txt present,
the game writes its message data to FatalFrame3/msgdump_lang<N>.txt once per run.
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


OPT = only("src/**/reipan_rml_options.cpp")
UI_DIR = os.path.dirname(OPT)

LANG_H = r"""/* ==========================================================================
 *  reipan/reipan_ui/reipan_ui_lang.h
 *
 *  The language of ReiPan's own menus (Options and the like).  English is the
 *  text written in the code; Indonesian is looked up from a table and applied
 *  where the text is put on screen.  The game's own text (dialogue, notes,
 *  items) is not touched here.
 * ======================================================================== */
#ifndef REIPAN_UI_LANG_H
#define REIPAN_UI_LANG_H

#include <string>

namespace ReiPanUiLang
{
int  Get();                              // 0 English, 1 Indonesian
void Set(int language);                  // remembered across runs

std::string Tr(const std::string &text); // the text in the current language
const char *TrC(const char *text);       // the same, for APIs that want a char *
}

#endif /* REIPAN_UI_LANG_H */
"""

LANG_CPP = r"""/* ==========================================================================
 *  reipan/reipan_ui/reipan_ui_lang.cpp  --  see reipan_ui_lang.h
 *
 *  A string is looked up whole first.  Text the menus build out of pieces
 *  ("... Drawing with " + the name of the API + " now.") never matches whole, so
 *  longer entries, and any that begin or end in a space, are also replaced inside
 *  a string, longest first.  Answers are remembered, so a string is worked out
 *  once.
 * ======================================================================== */
#include "reipan_ui_lang.h"

#include <SDL3/SDL_filesystem.h>
#include <SDL3/SDL_stdinc.h>

#include <algorithm>
#include <fstream>
#include <mutex>
#include <unordered_map>
#include <utility>
#include <vector>

namespace
{

struct Entry
{
    const char *en;
    const char *id;
    bool        fragment;   // may be replaced inside a longer string
};

const Entry kEntries[] = {
    {"Off", "Nonaktif", false},
    {"On", "Aktif", false},
    {"Type A: Triangle raises the Camera Obscura, Cross or R1 takes the picture and L1 a lens shot.", "Tipe A: Segitiga mengangkat Camera Obscura, Silang atau R1 mengambil foto, dan L1 mengambil bidikan lensa.", true},
    {"Type B: Triangle raises the Camera Obscura, Cross or R1 takes the picture and Circle a lens shot.", "Tipe B: Segitiga mengangkat Camera Obscura, Silang atau R1 mengambil foto, dan Lingkaran mengambil bidikan lensa.", true},
    {"Type C: R1 raises the Camera Obscura, Cross takes the picture and Triangle or L1 a lens shot.", "Tipe C: R1 mengangkat Camera Obscura, Silang mengambil foto, dan Segitiga atau L1 mengambil bidikan lensa.", true},
    {"The game's three button layouts. ", "Tiga susunan tombol milik game. ", true},
    {"Game", "Game", false},
    {"Use HD Fonts when available", "Pakai font HD bila tersedia", true},
    {"Use matching HD font textures when installed; otherwise use the original fonts.", "Pakai tekstur font HD yang cocok bila terpasang; jika tidak, pakai font asli.", true},
    {"Vibration", "Getaran", false},
    {"Let the controller shake when the game calls for it.", "Biarkan kontroler bergetar saat game memintanya.", true},
    {"Subtitles", "Subtitle", false},
    {"Captions under the spoken lines of the cutscenes.", "Teks di bawah dialog yang diucapkan dalam cutscene.", true},
    {"Brightness", "Kecerahan", true},
    {"The game's own brightness filter over the world, in twelve steps; it starts on 7. ", "Filter kecerahan bawaan game di atas dunia permainan, dalam dua belas tingkat; mulai di 7. ", true},
    {"It shows once play resumes.", "Terlihat setelah permainan dilanjutkan.", true},
    {"It shows once play starts.", "Terlihat setelah permainan dimulai.", true},
    {"Restore defaults", "Kembalikan bawaan", true},
    {"The game's own settings -- here and on the Audio and Controls pages -- back as the game starts them. Bindings are kept.", "Pengaturan bawaan game -- di sini dan di halaman Audio dan Kontrol -- kembali seperti saat game dimulai. Pemetaan tombol tetap.", true},
    {"Restore", "Kembalikan", false},
    {"Restore the game's default settings?", "Kembalikan pengaturan bawaan game?", true},
    {"Audio", "Audio", false},
    {"Sound output", "Keluaran suara", true},
    {"Stereo, or both speakers carrying the same mix.", "Stereo, atau kedua speaker membawa campuran suara yang sama.", true},
    {"Stereo", "Stereo", false},
    {"Mono", "Mono", false},
    {"Sound effects", "Efek suara", true},
    {"The level of the game's sound effects.", "Tingkat volume efek suara game.", true},
    {"BG music", "Musik latar", false},
    {"The level of the music.", "Tingkat volume musik.", true},
    {"Presenting in HDR.", "Menampilkan dalam HDR.", true},
    {"Presenting in SDR.", "Menampilkan dalam SDR.", true},
    {" The display reports SDR white at ", " Layar melaporkan putih SDR di ", true},
    {" nits and a ", " nit dan puncak ", true},
    {" nit peak.", " nit.", true},
    {" The scene is 8-bit; restart with HDR on for 10-bit.", " Adegan berformat 8-bit; mulai ulang dengan HDR menyala untuk 10-bit.", true},
    {"Display", "Tampilan", false},
    {"Window", "Jendela", false},
    {"A window on the desktop, or the whole screen. Alt+Enter switches too.", "Jendela di desktop, atau seluruh layar. Alt+Enter juga mengganti.", true},
    {"Windowed", "Berjendela", false},
    {"Borderless fullscreen", "Layar penuh tanpa bingkai", true},
    {"Aspect ratio", "Rasio aspek", true},
    {"Auto fills the window and shows more of the world at the sides. Original keeps the PS2's 640x448 framing.", "Auto mengisi jendela dan menampilkan lebih banyak dunia di kedua sisi. Original mempertahankan bingkai 640x448 milik PS2.", true},
    {"Auto", "Auto", false},
    {"Original (PS2)", "Asli (PS2)", true},
    {"Custom", "Kustom", false},
    {"Custom ratio", "Rasio kustom", true},
    {"Width over height, for Custom.", "Lebar dibanding tinggi, untuk Kustom.", true},
    {"Picture", "Gambar", false},
    {"Contrast", "Kontras", false},
    {"Gamma", "Gamma", false},
    {"Saturation", "Saturasi", true},
    {"Brightness of the finished picture, after the game's own filter.", "Kecerahan gambar akhir, setelah filter bawaan game.", true},
    {"Spread between the darkest and lightest tones.", "Selisih antara nada tergelap dan terterang.", true},
    {"Lifts or deepens the mid-tones without touching black or white.", "Mengangkat atau memperdalam nada menengah tanpa menyentuh hitam atau putih.", true},
    {"Strength of colour; 0 is black and white.", "Kekuatan warna; 0 berarti hitam putih.", true},
    {"Reset picture", "Reset gambar", true},
    {"All four back to 1.00, which skips the pass.", "Keempatnya kembali ke 1,00, yang melewati tahap ini.", true},
    {"Reset", "Reset", false},
    {"HDR", "HDR", false},
    {"HDR output", "Keluaran HDR", true},
    {"HDR10", "HDR10", false},
    {"Paper white", "Putih kertas", true},
    {"How bright the game's white is in HDR: the system's SDR white, or a level of your own.", "Seberapa terang putih game dalam HDR: putih SDR sistem, atau tingkat buatan Anda sendiri.", true},
    {"Follow system", "Ikuti sistem", true},
    {"Manual", "Manual", false},
    {"Paper white level", "Tingkat putih kertas", true},
    {"Nits for the game's white.", "Nit untuk putih game.", true},
    {"Peak brightness", "Kecerahan puncak", true},
    {"The brightest the picture may go: what the display reports, or a level of your own.", "Titik tercerah yang boleh dicapai gambar: sesuai laporan layar, atau tingkat buatan Anda sendiri.", true},
    {"Follow display", "Ikuti layar", true},
    {"Peak level", "Tingkat puncak", true},
    {"Nits at the top of the range.", "Nit di ujung atas rentang.", true},
    {"Highlight expansion", "Perluasan sorotan", true},
    {"Stretches the brightest tones into the HDR headroom. 0 invents nothing -- the faithful setting.", "Meregangkan nada tercerah ke ruang HDR. 0 tidak menciptakan apa pun -- pengaturan yang setia pada aslinya.", true},
    {"Expansion knee", "Titik tekuk perluasan", true},
    {"Where in the range the stretch begins.", "Di bagian mana dari rentang peregangan dimulai.", true},
    {"Which graphics API draws the game. Auto suits most systems. Drawing with ", "API grafis yang menggambar game. Auto cocok untuk kebanyakan sistem. Menggambar dengan ", true},
    {" now.", " sekarang.", true},
    {" Restart ReiPan to switch to ", " Mulai ulang ReiPan untuk beralih ke ", true},
    {" could not be started.", " tidak dapat dijalankan.", true},
    {" SDL_GPU_DRIVER is set and overrides this setting.", " SDL_GPU_DRIVER diatur dan menimpa pengaturan ini.", true},
    {"Graphics", "Grafis", false},
    {"Graphics API", "API grafis", true},
    {"Render resolution", "Resolusi render", true},
    {"Match the window, the PS2's own 640x448 times a scale, or the window times a scale.", "Sesuai jendela, 640x448 asli PS2 dikali skala, atau jendela dikali skala.", true},
    {"Match window", "Sesuai jendela", true},
    {"Native PS2", "PS2 asli", true},
    {"Window scale", "Skala jendela", true},
    {"Resolution scale", "Skala resolusi", true},
    {"The multiplier for the mode above. The game is drawn at ", "Pengali untuk mode di atas. Game digambar pada ", true},
    {"Upscaling", "Penskalaan", false},
    {"How a smaller picture is enlarged to the window.", "Cara gambar yang lebih kecil diperbesar ke jendela.", true},
    {"Sharp", "Tajam", false},
    {"Smooth", "Halus", false},
    {"Smooth sprites", "Sprite halus", true},
    {"Bilinear filtering on text, sprites and effects. Off samples them as the PS2 did.", "Filter bilinear pada teks, sprite, dan efek. Jika mati, diambil sampelnya seperti di PS2.", true},
    {"Anti-aliasing", "Anti-aliasing", true},
    {"Multisampling smooths the edges of the world. Costly in scenes full of effects, which read the frame back.", "Multisampling menghaluskan tepi dunia. Mahal di adegan penuh efek, karena efek membaca ulang frame.", true},
    {"Texture filtering", "Filter tekstur", true},
    {"Anisotropic filtering keeps floors sharp at grazing angles. Close to free.", "Filter anisotropik menjaga lantai tetap tajam pada sudut miring. Hampir gratis.", true},
    {"Motion", "Gerakan", false},
    {"Extra frames", "Frame tambahan", true},
    {"Frames shown between the game's own, the camera moved to each one's moment. The game still runs at its own pace.", "Frame yang ditampilkan di antara frame asli game, dengan kamera digerakkan ke momen masing-masing. Game tetap berjalan pada kecepatannya sendiri.", true},
    {"1 extra", "1 tambahan", false},
    {"2 extra", "2 tambahan", false},
    {"3 extra", "3 tambahan", false},
    {"Interpolate camera", "Interpolasi kamera", true},
    {"Move the camera between the game's frames. Off repeats the same picture.", "Gerakkan kamera di antara frame game. Jika mati, gambar yang sama diulang.", true},
    {"Interpolate motion", "Interpolasi gerakan", true},
    {"Move characters and objects between the game's frames too, not only the camera.", "Gerakkan juga karakter dan objek di antara frame game, bukan hanya kamera.", true},
    {"Lighting and effects", "Pencahayaan dan efek", true},
    {"Lighting", "Pencahayaan", false},
    {"Vertex lights every vertex on the CPU, as the PS2 did. The per-pixel modes light spotlights, or everything, per pixel.", "Vertex menerangi setiap vertex di CPU, seperti di PS2. Mode per-piksel menerangi lampu sorot, atau semuanya, per piksel.", true},
    {"Vertex (PS2)", "Vertex (PS2)", true},
    {"Per-pixel spotlights", "Lampu sorot per piksel", true},
    {"Per-pixel, all lights", "Per piksel, semua lampu", true},
    {"Shadows", "Bayangan", false},
    {"Hard is the PS2's one-tap edge; soft averages it.", "Keras adalah tepi sekali ambil milik PS2; lembut merata-ratakannya.", true},
    {"Hard (PS2)", "Keras (PS2)", true},
    {"Soft", "Lembut", false},
    {"Film grain", "Butiran film", true},
    {"The grain over the picture: off, the PS2's sheet at its own size, or one grain per screen pixel.", "Butiran di atas gambar: mati, lembar PS2 pada ukurannya sendiri, atau satu butir per piksel layar.", true},
    {"PS2", "PS2", false},
    {"Native resolution", "Resolusi asli", true},
    {"Cut-out sharpening", "Penajaman potongan", true},
    {"Restores the crisp alpha edge on foliage, fences and hair when the picture is drawn above the PS2's size.", "Mengembalikan tepi alfa yang tajam pada dedaunan, pagar, dan rambut saat gambar digambar di atas ukuran PS2.", true},
    {"Cut-out threshold", "Ambang potongan", true},
    {"Discards any texel fainter than this. A blunter tool; 0 is off.", "Membuang texel yang lebih samar dari ini. Alat yang lebih kasar; 0 berarti mati.", true},
    {"Viewfinder surround", "Sekeliling bidikan", true},
    {"Surround", "Sekeliling", false},
    {"Treat the world beyond the PS2's 640x448 while the Camera Obscura is raised -- a port addition. Nothing to treat in a 4:3 window.", "Olah dunia di luar 640x448 milik PS2 saat Camera Obscura diangkat -- tambahan dari port ini. Tidak ada yang diolah pada jendela 4:3.", true},
    {"Blur", "Buram", false},
    {"Darken", "Gelap", false},
    {"Indigo", "Nila", false},
    {"Frame size", "Ukuran bingkai", true},
    {"How far out of focus the surround falls.", "Seberapa jauh sekeliling keluar dari fokus.", true},
    {"How dark it is; full with no blur is plain black.", "Seberapa gelap; penuh tanpa buram berarti hitam polos.", true},
    {"How far it drains toward ink indigo and a cold, moonlit blue-white.", "Seberapa jauh ia memudar menuju nila tinta dan putih-biru dingin cahaya bulan.", true},
    {"1.00 is the original frame; smaller covers part of the picture.", "1,00 adalah bingkai asli; yang lebih kecil menutupi sebagian gambar.", true},
    {"Aim the raised Camera Obscura by moving the controller, alongside the stick. ", "Bidik Camera Obscura yang diangkat dengan menggerakkan kontroler, bersama stik. ", true},
    {"No controller is connected.", "Tidak ada kontroler yang terhubung.", true},
    {"This controller has no gyro.", "Kontroler ini tidak punya gyro.", true},
    {"Learning its drift: set it down and keep it still.", "Mempelajari penyimpangannya: letakkan dan jaga tetap diam.", true},
    {"Its drift is learned whenever it lies still.", "Penyimpangannya dipelajari setiap kali ia diam.", true},
    {"Vibration is off on the Game page.", "Getaran mati di halaman Game.", true},
    {"How hard the controller shakes. 100% is as hard as the game asks.", "Seberapa keras kontroler bergetar. 100% sekeras yang diminta game.", true},
    {"Feel heartbeats, blows, a ghost's grip, thunder and the cutscenes in the triggers as well. ", "Rasakan juga detak jantung, pukulan, cengkeraman hantu, petir, dan cutscene di trigger. ", true},
    {"Looking for this controller's trigger motors: press a button on it.", "Mencari motor trigger kontroler ini: tekan tombol pada kontroler.", true},
    {"For a controller with motors behind its triggers: Xbox One and later.", "Untuk kontroler dengan motor di balik trigger: Xbox One dan yang lebih baru.", true},
    {"This controller has no motors there.", "Kontroler ini tidak punya motor di sana.", true},
    {"On for this controller.", "Menyala untuk kontroler ini.", true},
    {"Controls", "Kontrol", false},
    {"Player controls", "Kontrol pemain", true},
    {"3rd person: push where to go, as the camera sees it. 1st person: forward and back walk, left and right turn.", "Orang ketiga: dorong ke arah tujuan, seperti yang dilihat kamera. Orang pertama: maju dan mundur berjalan, kiri dan kanan berputar.", true},
    {"3rd person", "Orang ketiga", true},
    {"1st person", "Orang pertama", true},
    {"Change film", "Ganti film", true},
    {"What changes the film with the Camera Obscura raised: the d-pad, or a stick. The other one aims.", "Yang mengganti film saat Camera Obscura diangkat: D-pad, atau sebuah stik. Yang lain untuk membidik.", true},
    {"D-pad", "D-pad", false},
    {"Analog stick", "Stik analog", true},
    {"Point of view", "Sudut pandang", true},
    {"Which way up and down turn the Camera Obscura.", "Ke arah mana atas dan bawah memutar Camera Obscura.", true},
    {"Normal", "Normal", false},
    {"Reverse", "Terbalik", false},
    {"With the Camera Obscura raised: which stick aims it and which walks. Without it, the left stick always walks.", "Saat Camera Obscura diangkat: stik mana yang membidik dan mana yang berjalan. Tanpa itu, stik kiri selalu berjalan.", true},
    {"Left aims, right walks", "Kiri membidik, kanan berjalan", true},
    {"Right aims, left walks", "Kanan membidik, kiri berjalan", true},
    {"Button layout", "Susunan tombol", true},
    {"Type A", "Tipe A", false},
    {"Type B", "Tipe B", false},
    {"Type C", "Tipe C", false},
    {"Mouse", "Mouse", false},
    {"Mouse look", "Mouse untuk melihat", true},
    {"The mouse turns the over-the-shoulder camera and aims the Camera Obscura. The pointer is captured while it does and free in every menu, and while the overlay's bar is up: F1 hides it.", "Mouse memutar kamera di atas bahu dan membidik Camera Obscura. Penunjuk ditangkap saat melakukannya dan bebas di setiap menu, dan saat bar overlay terbuka: F1 menyembunyikannya.", true},
    {"Mouse sensitivity", "Sensitivitas mouse", true},
    {"How far the mouse turns.", "Seberapa jauh mouse memutar.", true},
    {"Camera Obscura button", "Tombol Camera Obscura", true},
    {"The mouse button that raises the Camera Obscura (right, unless the overlay's Settings > Controls > Mouse moves it): held to keep it up, or clicked once to raise it and again to lower it.", "Tombol mouse yang mengangkat Camera Obscura (kanan, kecuali Pengaturan > Kontrol > Mouse di overlay memindahkannya): ditahan agar tetap terangkat, atau diklik sekali untuk mengangkat dan sekali lagi untuk menurunkan.", true},
    {"Hold", "Tahan", false},
    {"Toggle", "Alih", false},
    {"Gyro", "Gyro", false},
    {"Gyro aiming", "Bidik dengan gyro", true},
    {"Gyro sensitivity", "Sensitivitas gyro", true},
    {"1.00x turns the view as far as the controller turns.", "1,00x memutar tampilan sejauh kontroler diputar.", true},
    {"Turn with", "Putar dengan", false},
    {"Yaw: point the controller left and right. Roll: tip it sideways like a wheel.", "Yaw: arahkan kontroler ke kiri dan kanan. Roll: miringkan ke samping seperti roda.", true},
    {"Yaw", "Yaw", false},
    {"Roll", "Roll", false},
    {"Invert gyro X", "Balik gyro X", true},
    {"Swap left and right.", "Tukar kiri dan kanan.", true},
    {"Invert gyro Y", "Balik gyro Y", true},
    {"Swap up and down.", "Tukar atas dan bawah.", true},
    {"Recalibrate gyro", "Kalibrasi ulang gyro", true},
    {"Forget the learned drift; set the controller down and keep it still to learn it again.", "Lupakan penyimpangan yang dipelajari; letakkan kontroler dan jaga tetap diam untuk mempelajarinya lagi.", true},
    {"Recalibrate", "Kalibrasi ulang", true},
    {"Reset gyro", "Reset gyro", true},
    {"Gyro aiming back to its defaults.", "Bidikan gyro kembali ke bawaannya.", true},
    {"Rumble", "Getaran", false},
    {"Rumble strength", "Kekuatan getaran", true},
    {"Trigger rumble", "Getaran trigger", true},
    {"Trigger strength", "Kekuatan trigger", true},
    {"The triggers alone, on top of the rumble strength.", "Trigger saja, di atas kekuatan getaran.", true},
    {"Camera Obscura rumble", "Getaran Camera Obscura", true},
    {"Feel the shutter, the charge and a shutter chance in the triggers. The original does not shake for these.", "Rasakan rana, pengisian, dan peluang bidikan di trigger. Game asli tidak bergetar untuk ini.", true},
    {"Test rumble", "Uji getaran", true},
    {"Each motor in turn: the left grip, the right grip, and with trigger rumble the left and right triggers.", "Setiap motor bergantian: pegangan kiri, pegangan kanan, dan dengan getaran trigger, trigger kiri dan kanan.", true},
    {"Test", "Uji", false},
    {"Reset rumble", "Reset getaran", true},
    {"The rumble settings above back to their defaults.", "Pengaturan getaran di atas kembali ke bawaannya.", true},
    {"Bindings", "Pemetaan tombol", false},
    {"Reset all bindings", "Reset semua pemetaan", true},
    {"Every key, mouse button and controller button back to the defaults. F1 opens the overlay, whose Settings > Controls rebinds them one by one.", "Setiap tombol, tombol mouse, dan tombol kontroler kembali ke bawaan. F1 membuka overlay, yang Pengaturan > Kontrol-nya memetakan ulang satu per satu.", true},
    {"Reset every binding to its default?", "Kembalikan setiap pemetaan ke bawaannya?", true},
    {"Camera", "Kamera", false},
    {"Camera view", "Tampilan kamera", true},
    {"Fixed: the game's own camera angles. Over the shoulder: a camera behind and beside her that the right stick turns and R3 puts back behind her; the left stick walks the way it is pushed, as the camera sees it. Events, the Camera Obscura and ladders keep their own cameras.", "Tetap: sudut kamera bawaan game. Di atas bahu: kamera di belakang dan di samping karakter yang diputar stik kanan dan dikembalikan ke belakangnya oleh R3; stik kiri berjalan ke arah dorongan, seperti yang dilihat kamera. Event, Camera Obscura, dan tangga memakai kameranya sendiri.", true},
    {"Fixed", "Tetap", false},
    {"Over the shoulder", "Di atas bahu", true},
    {"Shoulder", "Bahu", false},
    {"Which shoulder the camera looks over.", "Bahu mana yang dilihat kamera.", true},
    {"Right", "Kanan", false},
    {"Left", "Kiri", false},
    {"Collision", "Tabrakan", false},
    {"Pull in against the rooms and furniture as they are drawn: over a low table, short of a wall or a closed door.", "Merapat ke ruangan dan perabot seperti yang digambar: di atas meja rendah, sebelum dinding atau pintu tertutup.", true},
    {"Scare camera", "Kamera kejut", true},
    {"When the game cuts to an event camera while you can still walk -- a ghost appearing, something to look at, the dream's graveyard path. Guided: stay over the shoulder and turn once towards what the shot frames; the right stick or mouse takes over at once. Original: the game's own shot. Off: stay over the shoulder. Moments that take control away always play their own shot.", "Saat game beralih ke kamera event selagi Anda masih bisa berjalan -- hantu muncul, sesuatu untuk dilihat, jalan pemakaman dalam mimpi. Terarah: tetap di atas bahu dan berputar sekali ke arah yang dibingkai bidikan; stik kanan atau mouse langsung mengambil alih. Asli: bidikan bawaan game. Mati: tetap di atas bahu. Momen yang mengambil kendali selalu memainkan bidikannya sendiri.", true},
    {"Guided", "Terarah", false},
    {"Original", "Asli", false},
    {"Follow behind", "Ikuti dari belakang", true},
    {"Drift back behind her while she walks and the right stick is idle.", "Bergeser kembali ke belakangnya saat ia berjalan dan stik kanan diam.", true},
    {"Vertical look", "Lihat vertikal", true},
    {"Which way up and down turn the camera, on top of the Controls page's Point of view.", "Ke arah mana atas dan bawah memutar kamera, selain Sudut pandang di halaman Kontrol.", true},
    {"Framing", "Pembingkaian", false},
    {"Distance", "Jarak", false},
    {"How far behind her the camera hangs.", "Seberapa jauh di belakangnya kamera menggantung.", true},
    {"Height", "Tinggi", false},
    {"How high above her feet it looks from.", "Setinggi apa di atas kakinya kamera memandang.", true},
    {"Shoulder offset", "Offset bahu", true},
    {"How far to the side of her it sits.", "Seberapa jauh ke samping dari karakter kamera berada.", true},
    {"Field of view", "Bidang pandang", true},
    {"Vertical, in degrees.", "Vertikal, dalam derajat.", true},
    {"Look speed", "Kecepatan melihat", true},
    {"How fast the right stick turns it.", "Seberapa cepat stik kanan memutarnya.", true},
    {"Smoothing", "Penghalusan", false},
    {"How far the camera lags her movement.", "Seberapa jauh kamera tertinggal dari gerakannya.", true},
    {"Reset camera", "Reset kamera", true},
    {"The framing and options above back to their defaults; the camera stays on.", "Pembingkaian dan opsi di atas kembali ke bawaan; kamera tetap menyala.", true},
    {" (Not available with the current settings.)", " (Tidak tersedia dengan pengaturan saat ini.)", true},
    {"Section", "Bagian", false},
    {"Select", "Pilih", false},
    {"Back", "Kembali", false},
    {"Menu language", "Bahasa menu", true},
    {"The language of ReiPan's own menus (Options and the like). The game's own text is not changed. Takes effect when the menu is opened again.", "Bahasa untuk menu bawaan ReiPan (Options dan sejenisnya). Teks game sendiri tidak diubah. Berlaku saat menu dibuka lagi.", true},
    {"Brighter picture", "Gambar lebih terang", true},
    {"For a dim phone screen: sets Brightness to 1.50 and leaves the other three as they are. Fine-tune with the sliders above.", "Untuk layar HP yang redup: mengatur Kecerahan ke 1,50 dan membiarkan tiga lainnya. Sesuaikan dengan slider di atas.", true},
    {"Apply", "Terapkan", false},
    {"Cheats", "Cheat", false},
    {"In the game", "Dalam game", true},
    {"Infinite health", "HP tak terbatas", true},
    {"Every player is put back to full HP at the start of every frame. Hits still play their reaction.", "Setiap pemain dipulihkan ke HP penuh di awal setiap frame. Pukulan tetap memainkan reaksinya.", true},
    {"Infinite flashes", "Flash tak terbatas", true},
    {"The flash count is refilled every frame.", "Jumlah flash diisi ulang setiap frame.", true},
    {"Infinite film", "Film tak terbatas", true},
    {"Every film is kept at the most the camera can carry.", "Setiap film dijaga pada jumlah maksimum yang bisa dibawa kamera.", true},
    {"Infinite healing items", "Item penyembuh tak terbatas", true},
    {"The healing items are kept at the most one player can hold.", "Item penyembuh dijaga pada jumlah maksimum yang bisa dibawa satu pemain.", true},
    {"Camera points", "Poin kamera", true},
    {"Adds 100,000 points to spend on the camera upgrades (the most the game holds is 999,999). Works once a game is running.", "Menambah 100.000 poin untuk upgrade kamera (batas game 999.999). Bekerja setelah game berjalan.", true},
    {"Add", "Tambah", false},
    {"Unlocks", "Buka kunci", false},
    {"Unlock everything", "Buka semua", true},
    {"Opens every difficulty (Hard and Nightmare), the content a cleared game has (memos, the soul list, both endings' gallery movies), every bonus-shop item and every extra-mission group. It is put back at the start of every frame while it is on, so a new game or a loaded save has it too; turning it off stops it and leaves what was set.", "Membuka setiap tingkat kesulitan (Hard dan Nightmare), isi game yang sudah tamat (memo, daftar jiwa, film galeri kedua ending), setiap item toko bonus, dan setiap grup misi ekstra. Diterapkan ulang di awal setiap frame selama menyala, jadi game baru atau save yang dimuat juga memilikinya; mematikannya menghentikan penerapan dan membiarkan apa yang sudah diatur.", true},
    {"Resident Evil 4 view", "Tampilan Resident Evil 4", true},
    {"Turns the over-the-shoulder camera on and frames it the way Resident Evil 4 does: closer behind her, over the right shoulder, a slightly narrower view, no drifting back on its own. Every slider below can still be changed.", "Menyalakan kamera di atas bahu dan membingkainya seperti Resident Evil 4: lebih dekat di belakang karakter, di atas bahu kanan, pandangan sedikit lebih sempit, tidak bergeser kembali sendiri. Setiap slider di bawah tetap bisa diubah.", true},
};

struct Tables
{
    std::unordered_map<std::string, std::string>   exact;
    std::vector<std::pair<std::string, std::string>> fragments;

    Tables()
    {
        for (const Entry &entry : kEntries)
        {
            exact[entry.en] = entry.id;
            if (entry.fragment)
            {
                fragments.emplace_back(entry.en, entry.id);
            }
        }
        std::sort(fragments.begin(), fragments.end(),
                  [](const auto &a, const auto &b) { return a.first.size() > b.first.size(); });
    }
};

const Tables &Lookup()
{
    static const Tables tables;
    return tables;
}

std::mutex                                   g_mutex;
int                                          g_language = -1;
std::unordered_map<std::string, std::string> g_cache;

std::string PrefFile()
{
    std::string path;
    if (char *dir = SDL_GetPrefPath("Mikompilation", "ReiPan"))
    {
        path = std::string(dir) + "ui_language.txt";
        SDL_free(dir);
    }
    return path;
}

// Caller holds g_mutex.
void LoadLocked()
{
    if (g_language >= 0)
    {
        return;
    }
    g_language = 0;
    const std::string path = PrefFile();
    if (!path.empty())
    {
        std::ifstream file(path);
        std::string   word;
        if (file >> word && word == "id")
        {
            g_language = 1;
        }
    }
}

} // namespace

namespace ReiPanUiLang
{

int Get()
{
    std::lock_guard<std::mutex> lock(g_mutex);
    LoadLocked();
    return g_language;
}

void Set(int language)
{
    std::lock_guard<std::mutex> lock(g_mutex);
    g_language = language != 0 ? 1 : 0;
    g_cache.clear();

    const std::string path = PrefFile();
    if (!path.empty())
    {
        std::ofstream file(path, std::ios::trunc);
        file << (g_language == 1 ? "id" : "en") << "\n";
    }
}

std::string Tr(const std::string &text)
{
    std::lock_guard<std::mutex> lock(g_mutex);
    LoadLocked();
    if (g_language != 1 || text.empty())
    {
        return text;
    }

    const auto cached = g_cache.find(text);
    if (cached != g_cache.end())
    {
        return cached->second;
    }

    const Tables &tables = Lookup();
    std::string   out;
    const auto    exact = tables.exact.find(text);
    if (exact != tables.exact.end())
    {
        out = exact->second;
    }
    else
    {
        out = text;
        for (const auto &fragment : tables.fragments)
        {
            std::size_t at = 0;
            while ((at = out.find(fragment.first, at)) != std::string::npos)
            {
                out.replace(at, fragment.first.size(), fragment.second);
                at += fragment.second.size();
            }
        }
    }
    g_cache[text] = out;
    return out;
}

const char *TrC(const char *text)
{
    static std::mutex                                   mutex;
    static std::unordered_map<std::string, std::string> kept;

    const std::string key   = text != nullptr ? text : "";
    const std::string value = Tr(key);

    std::lock_guard<std::mutex> lock(mutex);
    std::string &slot = kept[key];
    slot = value;
    return slot.c_str();
}

} // namespace ReiPanUiLang
"""

for name, body in (("reipan_ui_lang.h", LANG_H), ("reipan_ui_lang.cpp", LANG_CPP)):
    with open(os.path.join(UI_DIR, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    print("wrote", os.path.join(UI_DIR, name))

patch(OPT,
      '#include "reipan_rml_common.h"\n',
      '#include "reipan_rml_common.h"\n#include "reipan_ui_lang.h"\n')

# text written out to the page
patch(OPT, "Escape(row.label)", "Escape(ReiPanUiLang::Tr(row.label))", count=2)
patch(OPT, "Escape(row.action)", "Escape(ReiPanUiLang::Tr(row.action))")
patch(OPT, "Escape(page.name)", "Escape(ReiPanUiLang::Tr(page.name))")
patch(OPT,
      "row.value->SetInnerRML(ReiPanRmlCommon::Escape(text));",
      "row.value->SetInnerRML(ReiPanRmlCommon::Escape(ReiPanUiLang::Tr(text)));")

# the help line under the list
patch(OPT,
      '        help = row->help ? row->help() : "";\n'
      "        if (!row->IsEnabled() && !help.empty())\n"
      "        {\n"
      '            help += " (Not available with the current settings.)";\n'
      "        }\n",
      "        help = ReiPanUiLang::Tr(row->help ? row->help() : std::string());\n"
      "        if (!row->IsEnabled() && !help.empty())\n"
      "        {\n"
      '            help += ReiPanUiLang::Tr(" (Not available with the current settings.)");\n'
      "        }\n")

# the key prompts at the bottom: rebuilt each time so a language change shows
patch(OPT,
      "    static const ReiPanRmlCommon::Prompt kPrompts[] = {\n"
      '        {"Q / E", SDL_GAMEPAD_BUTTON_LEFT_SHOULDER, "Section", "prompt-next",\n'
      "         SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER},\n"
      '        {"Enter", SDL_GAMEPAD_BUTTON_SOUTH, "Select", nullptr},\n'
      '        {"Esc", SDL_GAMEPAD_BUTTON_NORTH, "Back", "prompt-back"},\n'
      "    };\n",
      "    const ReiPanRmlCommon::Prompt kPrompts[] = {\n"
      '        {"Q / E", SDL_GAMEPAD_BUTTON_LEFT_SHOULDER, ReiPanUiLang::TrC("Section"),\n'
      '         "prompt-next", SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER},\n'
      '        {"Enter", SDL_GAMEPAD_BUTTON_SOUTH, ReiPanUiLang::TrC("Select"), nullptr},\n'
      '        {"Esc", SDL_GAMEPAD_BUTTON_NORTH, ReiPanUiLang::TrC("Back"), "prompt-back"},\n'
      "    };\n")

# the choice itself, first row of the Game page
patch(OPT,
      'Page GamePage()\n{\n    Page page{"game", "Game", {}};\n'
      "    std::vector<Row> &rows = page.rows;\n\n",
      'Page GamePage()\n{\n    Page page{"game", "Game", {}};\n'
      "    std::vector<Row> &rows = page.rows;\n\n"
      "    rows.push_back(Choice(\n"
      '        "Menu language",\n'
      '        Fixed("The language of ReiPan\'s own menus (Options and the like). The "\n'
      '              "game\'s own text is not changed. Takes effect when the menu is "\n'
      '              "opened again."),\n'
      '        {"English", "Bahasa Indonesia"},\n'
      "        [] { return ReiPanUiLang::Get(); },\n"
      "        [](int value) { ReiPanUiLang::Set(value); }));\n")


# ---- the game's own text, written out once for the translation ---------------
MSGDUMP_CPP = r"""/* ==========================================================================
 *  reipan/reipan_ui/reipan_msgdump.cpp  --  the game's text, written out once
 *
 *  Needed for a translation: the message data of the current language, as the
 *  game holds it.  message.c calls ReiPan_MsgDumpOnce() from GetMsgDataAddr();
 *  the first call per run, and only if the file
 *
 *      /storage/emulated/0/FatalFrame3/dump_messages.txt
 *
 *  exists (make an empty one), writes
 *
 *      /storage/emulated/0/FatalFrame3/msgdump_lang<N>.txt
 *
 *  with one line per message:   T<type> I<id> : <bytes in hex>
 *
 *  and, whether or not the layout below is right, the raw data itself:
 *
 *      /storage/emulated/0/FatalFrame3/msgraw_lang<N>.bin   (256 KB)
 *
 *  The data is two levels of offset tables from its start (see GetMsgDataAddr):
 *  a table of tables by type, then each table's messages by id.  A message is
 *  a byte stream ended by 0xff; 0xf0..0xf8, 0xfa, 0xfc and 0xfd carry one more
 *  byte (message.h lists the codes).
 * ======================================================================== */
#include <stdio.h>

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
bool g_checked = false;

// Little-endian word, as the PS2 stored it.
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
} // namespace

void ReiPan_MsgDumpOnce(const unsigned char *top, int language)
{
    if (g_checked || top == nullptr)
    {
        return;
    }
    g_checked = true;

    FILE *flag = fopen(REIPAN_MSGDUMP_DIR "dump_messages.txt", "rb");
    if (flag == nullptr)
    {
        return;
    }
    fclose(flag);

    // First the data itself, untouched: 256 KB from its start, more than any
    // language file holds.  Whatever the layout turns out to be, it can be
    // read from this.
    char raw_path[160];
    snprintf(raw_path, sizeof(raw_path), REIPAN_MSGDUMP_DIR "msgraw_lang%d.bin", language);
    if (FILE *raw = fopen(raw_path, "wb"))
    {
        fwrite(top, 1, 0x40000, raw);
        fclose(raw);
        MSGDUMP_LOG("ReiPan msgdump: raw data of language %d written to %s", language, raw_path);
    }
    MSGDUMP_LOG("ReiPan msgdump: first bytes %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x",
                top[0], top[1], top[2], top[3], top[4], top[5], top[6], top[7],
                top[8], top[9], top[10], top[11]);

    char path[160];
    snprintf(path, sizeof(path), REIPAN_MSGDUMP_DIR "msgdump_lang%d.txt", language);
    FILE *out = fopen(path, "wb");
    if (out == nullptr)
    {
        MSGDUMP_LOG("ReiPan msgdump: cannot write %s", path);
        return;
    }

    const unsigned kMaxOffset = 0x400000;  // nothing in the data is further than this
    const unsigned type_table = Read32(top);
    const unsigned types      = type_table / 4;
    if (types == 0 || types > 256)
    {
        MSGDUMP_LOG("ReiPan msgdump: the data does not look like message tables (first word %u)", type_table);
        fclose(out);
        return;
    }

    int messages = 0;
    for (unsigned t = 0; t < types; t++)
    {
        const unsigned table = Read32(top + t * 4);
        if (table == 0 || table >= kMaxOffset)
        {
            continue;
        }

        // The table ends where its lowest message begins.
        unsigned limit = 0xffffffffu;
        unsigned count = 0;
        while (count < 8192 && table + count * 4 < limit)
        {
            const unsigned value = Read32(top + table + count * 4);
            if (value != 0 && value < limit)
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
            fprintf(out, "T%u I%u :", t, id);
            for (unsigned i = 0; i < length; i++)
            {
                fprintf(out, " %02x", top[offset + i]);
            }
            fputc('\n', out);
            messages++;
        }
    }
    fclose(out);
    MSGDUMP_LOG("ReiPan msgdump: %d messages of language %d written to %s", messages, language, path);
}
"""

with open(os.path.join(UI_DIR, "reipan_msgdump.cpp"), "w", encoding="utf-8", newline="\n") as f:
    f.write(MSGDUMP_CPP)
print("wrote", os.path.join(UI_DIR, "reipan_msgdump.cpp"))

MSG_C = only("src/**/graph2d/message.c")
patch(MSG_C,
      '#include "ingame/event/prg/ev_get.h"    // EvBinChangeAddr4\n',
      '#include "ingame/event/prg/ev_get.h"    // EvBinChangeAddr4\n'
      "\n"
      "// reipan_msgdump.cpp: the loaded message data, written out once when asked for.\n"
      "void ReiPan_MsgDumpOnce(const unsigned char *top, int language);\n")
patch(MSG_C,
      "    u_char *top = (u_char *)ReiPan_GetHostPointer(MSG_DATA_ADRS);\n"
      "    u_char *addr;\n\n"
      "    addr = EvBinChangeAddr4(top, top + msg_type * 4);\n",
      "    u_char *top = (u_char *)ReiPan_GetHostPointer(MSG_DATA_ADRS);\n"
      "    u_char *addr;\n\n"
      "    ReiPan_MsgDumpOnce(top, GetSysWrk()->GetLanguage());\n"
      "    addr = EvBinChangeAddr4(top, top + msg_type * 4);\n")
