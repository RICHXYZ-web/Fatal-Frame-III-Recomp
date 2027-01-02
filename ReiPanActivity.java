package org.reipan.fatalframe3;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.hardware.input.InputManager;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.InputDevice;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.util.Locale;

import org.libsdl.app.SDLActivity;

/**
 * SDLActivity with an on-screen DualShock laid over the game.  Fingers that
 * land on a control are handled here and never reach SDL; a tap anywhere else
 * still goes through to SDL as usual.
 */
public class ReiPanActivity extends SDLActivity {

    // Logical PS2 pad order, the same as reipan_touch.h.
    static final int UP = 0, DOWN = 1, LEFT = 2, RIGHT = 3;
    static final int TRIANGLE = 4, CROSS = 5, SQUARE = 6, CIRCLE = 7;
    static final int L1 = 8, L2 = 9, R1 = 10, R2 = 11;
    static final int START = 12, SELECT = 13, L3 = 14, R3 = 15;

    /* Isi nama pembuat di antara tanda kutip. Kosong = tidak ditampilkan. */
    private static final String CREATOR = "AR";
    private static final String CREDIT = "Port Android oleh " + CREATOR;

    public static native void nativeTouchPad(int buttons, int lx, int ly, int rx, int ry);
    /* The renderer stops presenting while the app is in the background: the
     * window's surface is gone then and the GPU swapchain must not be touched. */
    public static native void nativeSetPaused(boolean paused);

    /* {frames, render w, render h, output w, output h, dynamic resolution %} */
    private static native void nativeStats(int[] out);

    /* The touch pad fades out after this long with no finger on the screen. */
    private static final long HIDE_AFTER_MS = 4000;

    private final Handler ui = new Handler(Looper.getMainLooper());

    private PadView pad;
    private boolean consuming;
    private final int[] loc = new int[2];

    private TextView statsView;
    private InputManager inputManager;
    private boolean gamepadConnected;
    private final int[] stats = new int[6];
    private int lastFrames;
    private long lastStatsNs;

    private final Runnable hidePad = new Runnable() {
        @Override
        public void run() {
            if (pad != null) {
                pad.animate().alpha(0f).setDuration(300);
                gear.animate().alpha(0f).setDuration(300);
            }
        }
    };

    private TextView gear;
    private android.widget.LinearLayout editor;
    private TextView editorTitle;
    private android.widget.SeekBar sizeBar;

    private static final String[] GROUPS = {"D-pad", "Tombol aksi", "Analog kiri",
            "Analog kanan", "L1", "L2", "R1", "R2", "SELECT", "START", "L3", "R3"};
    private static final String[] THEMES = {"Kamera Obscura", "Darah", "Arwah", "Klasik"};

    private android.widget.Button button(String s, View.OnClickListener l) {
        android.widget.Button b = new android.widget.Button(this);
        b.setText(tr(s));
        b.setTextSize(12);
        b.setOnClickListener(l);
        return b;
    }

    private android.widget.SeekBar bar(int max, int value, final Runnable changed) {
        android.widget.SeekBar b = new android.widget.SeekBar(this);
        b.setMax(max);
        b.setProgress(value);
        b.setOnSeekBarChangeListener(new android.widget.SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(android.widget.SeekBar v, int p, boolean fromUser) {
                if (fromUser) {
                    changed.run();
                }
            }

            @Override
            public void onStartTrackingTouch(android.widget.SeekBar v) {
            }

            @Override
            public void onStopTrackingTouch(android.widget.SeekBar v) {
            }
        });
        return b;
    }

    private TextView caption(String s) {
        TextView t = new TextView(this);
        t.setText(tr(s));
        t.setTextColor(0xFFE8DFC8);
        t.setTextSize(12);
        return t;
    }

    /* Size slider: 50%..180%, for the picked control or else for all of them. */
    private void syncSize() {
        int g = pad.selected;
        float v = g < 0 ? pad.globalScale : pad.scale[g];
        sizeBar.setProgress(Math.round(v * 100f) - 50);
        editorTitle.setText(tr("Ukuran: ") + tr(g < 0 ? "semua tombol" : GROUPS[g])
                + tr("  (geser tombol untuk memindahkan)"));
    }

    private void openEditor() {
        if (editor != null || gamepadConnected) {
            return;
        }
        consuming = false;
        pad.releaseAll();
        showPad();
        pad.editing = true;
        pad.selected = -1;
        gear.setVisibility(View.GONE);

        editor = new android.widget.LinearLayout(this);
        editor.setOrientation(android.widget.LinearLayout.VERTICAL);
        editor.setBackgroundColor(0xE6140D0B);
        editor.setPadding(24, 12, 24, 12);
        editorTitle = caption("");
        sizeBar = bar(130, 50, new Runnable() {
            @Override
            public void run() {
                float v = (sizeBar.getProgress() + 50) / 100f;
                if (pad.selected < 0) {
                    pad.globalScale = v;
                } else {
                    pad.scale[pad.selected] = v;
                }
                pad.relayout();
            }
        });
        final android.widget.SeekBar alphaBar =
                bar(85, Math.round(pad.opacity * 100f) - 15, new Runnable() {
            @Override
            public void run() {
                pad.opacity = (((android.widget.SeekBar) editor.getChildAt(3)).getProgress() + 15) / 100f;
                pad.setAlpha(pad.opacity);
            }
        });
        editor.addView(editorTitle);
        editor.addView(sizeBar);
        editor.addView(caption("Opasitas"));
        editor.addView(alphaBar);

        android.widget.LinearLayout row = new android.widget.LinearLayout(this);
        row.addView(button(tr("Tema: ") + tr(THEMES[pad.theme]), new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                pad.theme = (pad.theme + 1) % THEMES.length;
                ((android.widget.Button) v).setText(tr("Tema: ") + tr(THEMES[pad.theme]));
                pad.invalidate();
            }
        }));
        row.addView(button("Reset", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                pad.reset();
                alphaBar.setProgress(Math.round(pad.opacity * 100f) - 15);
                pad.setAlpha(pad.opacity);
                syncSize();
            }
        }));
        row.addView(button("Selesai", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                closeEditor();
            }
        }));
        editor.addView(row);
        pad.onSelect = new Runnable() {
            @Override
            public void run() {
                syncSize();
            }
        };
        addContentView(editor, new FrameLayout.LayoutParams(
                Math.round(320 * getResources().getDisplayMetrics().density),
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.CENTER_HORIZONTAL));
        syncSize();
    }

    private void closeEditor() {
        if (editor == null) {
            return;
        }
        pad.editing = false;
        pad.selected = -1;
        pad.save();
        ((ViewGroup) editor.getParent()).removeView(editor);
        editor = null;
        gear.setVisibility(View.VISIBLE);
        pad.invalidate();
        hidePadLater();
    }

    /* ---- settings menu behind the gear ---- */
    private static native void nativeReloadConfig();
    private static native void nativeSetEffects(boolean on);
    private static native void nativeSetFx(boolean distort, boolean glow);
    private static native void nativeSetStretch(boolean on);
    private static native void nativeRequestSave();
    private static native boolean nativeCheat(int which);
    private static native int nativeMinimap(float[] out);
    private static native void nativeOpenMap();
    private static native void nativeSetParticles(int divisor);
    private static native void nativeSetCheat(int which, boolean on);

    /* True when the game started before it could read its folder. */
    private boolean startedWithoutAccess;

    private android.widget.LinearLayout menu, rows;
    private TextView[] railIcons;

    private static final String OFF_ON = "0=Mati|1=Nyala";
    /* {tab, "section.key" in reipan.ini (or ui.* for our own), label, choices} */
    private static final String[][] OPTIONS = {
            {"0", "ui.minimap", "Mini map", "1=Dekat|2=Jauh|0=Mati"},
            {"0", "ui.minimap_size", "Ukuran mini map", "m=Sedang|s=Kecil|l=Besar"},
            {"0", "ui.minimap_alpha", "Opasitas mini map", "60=60%|40=40%|85=85%"},
        {"0", "ui.fps", "Overlay FPS", "1=Nyala|0=Mati"},
        {"0", "ui.minimal", "Isi overlay", "0=Lengkap|1=Hanya FPS"},
        {"0", "ui.corner", "Letak overlay", "0=Tengah atas|1=Kanan atas|2=Kiri atas"},
        {"2", "render.mode", "Mode resolusi", "native=Native PS2|match_window=Ikut layar|window_scale=Skala layar"},
        {"2", "render.scale", "Skala resolusi", "1.0000=1x|1.2500=1.25x|1.5000=1.5x|2.0000=2x"},
        {"2", "render.aspect", "Aspek rasio", "auto=Ikut layar|original=Asli PS2|4:3=4:3|16:9=16:9"},
        {"2", "ui.stretch", "Stretch layar penuh", "0=Mati|1=Nyala"},
        {"2", "grade.brightness", "Kecerahan", "1.000=1.0|1.250=1.25|1.500=1.5|1.750=1.75"},
        {"2", "grade.contrast", "Kontras", "0.900=0.9|1.000=1.0|1.100=1.1"},
        {"3", "ui.fx_distort", "Distorsi hantu", "1=Nyala|0=Mati"},
        {"3", "ui.fx_glow", "Glow (pendar) ruangan", "1=Nyala|0=Mati"},
        {"3", "render.msaa", "Anti-aliasing", "1=Mati|2=2x|4=4x"},
        {"3", "render.anisotropy", "Anisotropic", "1=Mati|4=4x|8=8x|16=16x"},
        {"3", "render.smooth_2d", "Haluskan 2D", OFF_ON},
        {"3", "render.hd_fonts", "Font HD", OFF_ON},
        {"3", "smoothing.interpolate_motion", "Gerakan halus", OFF_ON},
        {"4", "gyro.look", "Bidik dengan gyro", OFF_ON},
        {"4", "gyro.sensitivity", "Sensitivitas gyro", "0.750=Rendah|1.500=Sedang|2.500=Tinggi"},
        {"4", "gyro.invert_x", "Balik gyro X", OFF_ON},
        {"4", "gyro.invert_y", "Balik gyro Y", OFF_ON},
        {"4", "rumble.strength", "Getaran", "0.000=Mati|0.500=50%|1.000=100%"},
        {"5", "over_shoulder_camera.enabled", "Kamera bahu", OFF_ON},
        {"5", "over_shoulder_camera.left_shoulder", "Sisi bahu", "0=Kanan|1=Kiri"},
        {"5", "over_shoulder_camera.auto_follow", "Ikuti otomatis", OFF_ON},
        {"5", "over_shoulder_camera.invert_y", "Balik sumbu Y", OFF_ON},
        {"5", "over_shoulder_camera.sensitivity", "Sensitivitas", "0.50=0.5x|1.00=1x|1.50=1.5x|2.00=2x"},
        {"5", "over_shoulder_camera.fov", "Sudut pandang", "50.0=50|60.0=60|70.0=70|80.0=80"},
    };

    /* Until it is set, each effect follows the old combined switch. */
    private boolean fx(String key) {
        return !"0".equals(uiPrefs().getString(key, uiPrefs().getString("ui.effects", "1")));
    }

    private android.content.SharedPreferences uiPrefs() {
        return getSharedPreferences("ui", Context.MODE_PRIVATE);
    }

    /* Changes wait here until the next start, so the running game cannot
     * write its old values back over them. */
    private android.content.SharedPreferences pendingPrefs() {
        return getSharedPreferences("ini", Context.MODE_PRIVATE);
    }

    private static java.io.File iniFile() {
        return new java.io.File(android.os.Environment.getExternalStorageDirectory(),
                "FatalFrame3/reipan.ini");
    }

    /* Reads reipan.ini into `values`; lines with a pending change are replaced. */
    private static String readIni(java.util.Map<String, String> values,
                                  java.util.Map<String, ?> changes) throws java.io.IOException {
        StringBuilder out = new StringBuilder();
        String section = "";
        for (String line : java.nio.file.Files.readAllLines(iniFile().toPath())) {
            String t = line.trim();
            int eq = t.indexOf('=');
            if (t.startsWith("[")) {
                section = t.replace("[", "").replace("]", "");
            } else if (eq > 0 && !t.startsWith(";")) {
                String key = section + "." + t.substring(0, eq).trim();
                values.put(key, t.substring(eq + 1).trim());
                if (changes.containsKey(key)) {
                    line = t.substring(0, eq).trim() + " = " + changes.get(key);
                }
            }
            out.append(line).append('\n');
        }
        return out.toString();
    }

    private void applyPending() {
        java.util.Map<String, ?> changes = pendingPrefs().getAll();
        if (changes.isEmpty() || android.os.Build.VERSION.SDK_INT < 26) {
            return;
        }
        try {
            String text = readIni(new java.util.HashMap<String, String>(), changes);
            java.nio.file.Files.write(iniFile().toPath(), text.getBytes("UTF-8"));
            pendingPrefs().edit().clear().apply();
        } catch (java.io.IOException e) {
            android.util.Log.w("ReiPan", "settings not applied: " + e);
        }
    }

    /* Teks sumbernya bahasa Indonesia; "en" diambil dari tabel ini. */
    private static final java.util.Map<String, String> EN =
            new java.util.HashMap<String, String>();
    static {
        String[][] pairs = {
            {"Menu", "Menu"},
            {"Layar", "Display"},
            {"Grafis", "Graphics"},
            {"Kontrol", "Controls"},
            {"Kamera", "Camera"},
            {"\u25B6  Lanjutkan", "\u25B6  Resume"},
            {"Kembali ke permainan", "Back to the game"},
            {"\uD83D\uDCBE  Simpan di mana saja", "\uD83D\uDCBE  Save anywhere"},
            {"Tidak bisa saat ada hantu atau adegan cerita", "Not available near ghosts or during story scenes"},
            {"Membuka menu simpan.", "Opening the save menu."},
            {"HP tak terbatas", "Infinite health"},
            {"Flash tak terbatas", "Infinite flashes"},
            {"Film tak terbatas", "Infinite film"},
            {"Item penyembuh tak terbatas", "Infinite healing items"},
            {"Sekali foto", "One-shot ghosts"},
            {"Buka semua", "Unlock everything"},
            {"HP diisi penuh terus-menerus. Reaksi terkena pukulan tetap muncul.", "Health is refilled all the time. Hit reactions still play."},
            {"Jumlah flash kamera diisi ulang terus.", "The camera flash count keeps being refilled."},
            {"Semua jenis film dijaga pada jumlah maksimum.", "Every film type is kept at its maximum."},
            {"Item pemulih HP dijaga pada jumlah maksimum.", "Healing items are kept at their maximum."},
            {"Hantu kalah dalam satu foto yang mengenainya. Matikan kalau adegan cerita macet.", "A ghost falls to one photo that hits it. Turn off if a story scene gets stuck."},
            {"Membuka semua kesulitan, kostum, aksesori, lensa, misi, dan galeri. Yang sudah terbuka tetap ada di save.", "Opens every difficulty, costume, accessory, lens, mission and gallery. A save keeps what was opened."},
            {"Tambah poin kamera", "Add camera points"},
            {"Menambah 100.000 poin untuk upgrade kamera (maksimum 999.999). Tekan saat sedang bermain.", "Adds 100,000 camera upgrade points (999,999 at most). Tap while a game is running."},
            {"Bekerja saat sedang bermain. Cheat nonaktif lagi setelah game ditutup.", "Works while a game is running. Cheats turn off when the game is closed."},
            {"Poin ditambahkan.", "Points added."},
            {"Mode ringan", "Light mode"},
            {"Skala 1x, tanpa anti-aliasing, anisotropic, dan efek distorsi. Gambar kurang tajam.", "1x scale, no anti-aliasing, anisotropic filtering or distortion effects. Less sharp."},
            {"Kembalikan grafis standar", "Restore standard graphics"},
            {"Distorsi hantu", "Ghost distortion"},
            {"Glow (pendar) ruangan", "Room glow"},
            {"Skala 1.5x dengan anti-aliasing dan efek menyala.", "1.5x scale with anti-aliasing and effects on."},
            {"Pengaturan game dan audio diatur dari menu bawaan game.", "Game and audio settings are in the game's own menu."},
            {"Port Android oleh ", "Android port by "},
            {"\u2725  Atur tata letak sentuh", "\u2725  Edit touch layout"},
            {"Letak, ukuran, opasitas, dan tema", "Position, size, opacity and theme"},
            {"Overlay FPS", "FPS overlay"},
            {"Isi overlay", "Overlay content"},
            {"Lengkap", "Full"},
            {"Hanya FPS", "FPS only"},
            {"Letak overlay", "Overlay position"},
            {"Tengah atas", "Top centre"},
            {"Kanan atas", "Top right"},
            {"Kiri atas", "Top left"},
            {"Mode resolusi", "Resolution mode"},
            {"Ikut layar", "Match screen"},
            {"Skala layar", "Window scale"},
            {"Skala resolusi", "Resolution scale"},
            {"Aspek rasio", "Aspect ratio"},
            {"Asli PS2", "PS2 original"},
            {"Stretch layar penuh", "Stretch to full screen"},
            {"Kecerahan", "Brightness"},
            {"Kontras", "Contrast"},
            {"Efek distorsi hantu & glow", "Ghost distortion & glow effects"},
            {"Haluskan 2D", "Smooth 2D"},
            {"Font HD", "HD fonts"},
            {"Gerakan halus", "Smooth motion"},
            {"Bidik dengan gyro", "Gyro aiming"},
            {"Sensitivitas gyro", "Gyro sensitivity"},
            {"Rendah", "Low"},
            {"Sedang", "Medium"},
            {"Tinggi", "High"},
            {"Balik gyro X", "Invert gyro X"},
            {"Balik gyro Y", "Invert gyro Y"},
            {"Getaran", "Vibration"},
            {"Mati", "Off"},
            {"Nyala", "On"},
            {"Kamera bahu", "Shoulder camera"},
            {"Sisi bahu", "Shoulder side"},
            {"Kanan", "Right"},
            {"Kiri", "Left"},
            {"Ikuti otomatis", "Auto follow"},
            {"Balik sumbu Y", "Invert Y axis"},
            {"Sensitivitas", "Sensitivity"},
            {"Sudut pandang", "Field of view"},
            {"Ukuran: ", "Size: "},
            {"semua tombol", "all buttons"},
            {"  (geser tombol untuk memindahkan)", "  (drag a button to move it)"},
            {"Tombol aksi", "Action buttons"},
            {"Analog kiri", "Left stick"},
            {"Analog kanan", "Right stick"},
            {"Opasitas", "Opacity"},
            {"Tema: ", "Theme: "},
            {"Darah", "Blood"},
            {"Arwah", "Spirit"},
            {"Klasik", "Classic"},
            {"Selesai", "Done"},
            {"Aktifkan \"Izinkan akses ke semua file\", lalu kembali ke game.", "Turn on \"Allow access to all files\", then return to the game."},
        };
        for (String[] pair : pairs) {
            EN.put(pair[0], pair[1]);
        }
    }

    private String tr(String s) {
        if (!"en".equals(uiPrefs().getString("ui.lang", "id"))) {
            return s;
        }
        String found = EN.get(s);
        return found != null ? found : s;
    }

    /* Penjelasan di bawah tiap pengaturan: {kunci, Indonesia, English}. */
    private static final String[][] HINTS = {
        {"ui.minimap_size", "Lebar kotak peta.", "Width of the map box."},
        {"ui.minimap_alpha", "Makin kecil makin tembus pandang.", "Lower is more see-through."},
        {"ui.minimap", "Denah ruangan di kanan atas. Ketuk untuk membuka peta.",
                "Room map at the top right. Tap it to open the map."},
        {"ui.lang", "Bahasa untuk menu ini.",
                "Language used by this menu."},
        {"ui.fps", "Menampilkan angka FPS di layar.",
                "Shows the FPS counter on screen."},
        {"ui.minimal", "Lengkap juga menampilkan resolusi gambar dan layar.",
                "Full also shows the render and screen resolution."},
        {"ui.corner", "Posisi overlay FPS di bagian atas layar.",
                "Where the FPS overlay sits at the top."},
        {"render.mode", "Cara menentukan ukuran gambar: asli PS2, mengikuti layar, atau mengikuti skala.",
                "How the picture size is chosen: PS2 native, the screen, or a scale."},
        {"render.scale", "Makin besar makin tajam, tetapi GPU makin berat.",
                "Higher is sharper but harder on the GPU."},
        {"render.aspect", "Makin sempit makin ringan. Selain Ikut layar, nyalakan Stretch agar penuh.",
                "Narrower is lighter. With anything but Match screen, turn on Stretch to fill."},
        {"ui.stretch", "Meregangkan gambar memenuhi layar. Gambar jadi tampak melebar.",
                "Stretches the picture to fill the screen. It looks wider."},
        {"grade.brightness", "Mencerahkan gambar game.",
                "Makes the game picture brighter."},
        {"grade.contrast", "Mengatur beda antara bagian terang dan gelap.",
                "Sets the difference between light and dark areas."},
        {"ui.fx_distort", "Mati menghilangkan efek distorsi hantu dan distorsi sejenis. Bisa membantu FPS.",
                "Off removes ghost and similar distortion effects. May help FPS."},
        {"ui.fx_glow", "Mati menghilangkan pendar cahaya ruangan. Bisa membantu FPS.",
                "Off removes the room glow. May help FPS."},
        {"render.msaa", "Menghaluskan tepi objek. Makin tinggi makin berat.",
                "Smooths object edges. Higher values cost more."},
        {"render.anisotropy", "Mempertajam lantai dan dinding yang dilihat menyamping.",
                "Sharpens floors and walls seen at an angle."},
        {"render.smooth_2d", "Menghaluskan gambar 2D seperti menu dan ikon.",
                "Smooths 2D art such as menus and icons."},
        {"render.hd_fonts", "Memakai huruf resolusi tinggi jika tersedia.",
                "Uses high resolution fonts when available."},
        {"smoothing.interpolate_motion", "Menghaluskan gerak pada frame tambahan. Tidak terasa tanpa frame tambahan.",
                "Smooths motion on extra frames. No visible effect without them."},
        {"gyro.look", "Membidik dengan memiringkan HP atau kontroler bersensor gerak.",
                "Aim by tilting a phone or controller with motion sensors."},
        {"gyro.sensitivity", "Seberapa cepat bidikan mengikuti kemiringan.",
                "How fast the aim follows your tilt."},
        {"gyro.invert_x", "Membalik arah kiri dan kanan bidikan gyro.",
                "Reverses left and right for gyro aiming."},
        {"gyro.invert_y", "Membalik arah atas dan bawah bidikan gyro.",
                "Reverses up and down for gyro aiming."},
        {"rumble.strength", "Kekuatan getaran kontroler.",
                "Strength of controller vibration."},
        {"over_shoulder_camera.enabled", "Sudut pandang dari belakang bahu karakter.",
                "Views the game from behind the character's shoulder."},
        {"over_shoulder_camera.left_shoulder", "Bahu yang dipakai kamera.",
                "Which shoulder the camera looks over."},
        {"over_shoulder_camera.auto_follow", "Kamera otomatis berputar mengikuti arah jalan.",
                "The camera turns by itself to follow your movement."},
        {"over_shoulder_camera.invert_y", "Membalik gerak kamera ke atas dan bawah.",
                "Reverses camera movement up and down."},
        {"over_shoulder_camera.sensitivity", "Kecepatan putar kamera.",
                "How fast the camera turns."},
        {"over_shoulder_camera.fov", "Makin besar, makin luas area yang terlihat.",
                "Higher values show a wider area."},
    };

    private String hint(String key) {
        boolean english = "en".equals(uiPrefs().getString("ui.lang", "id"));
        for (String[] h : HINTS) {
            if (h[0].equals(key)) {
                return h[english ? 2 : 1];
            }
        }
        return "";
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    /* ---- the panel: a light card with a tab rail on the right ---- */
    private static final int INK = 0xFF172033, MUTED = 0xFF5B667A, BLUE = 0xFF1F5AA8;
    private static final int PANEL = 0xFFF8FAFD, CARD = 0xFFEEF2F8, CHIP = 0xFFFFFFFF;
    private static final int LINE = 0xFFDCE3EE, PICKED = 0xFFD6E4FA;

    private static final String[] RAIL = {"\u2630", "\uD83D\uDDA5", "\u26A1",
            "\uD83D\uDD27", "\uD83C\uDFAE", "\u2605"};
    private static final String[] TITLES = {"Menu", "Layar", "Grafis", "Overlay", "Kontrol", "Cheat"};
    /* which OPTIONS groups each rail tab shows */
    private static final String[] LANGUAGE =
            {"9", "ui.lang", "Bahasa / Language", "id=Indonesia|en=English"};
    private static final String[][] GROUPS_OF_TAB = {{}, {"2"}, {"3"}, {"0"}, {"4", "5"}, {}};

    private android.graphics.drawable.GradientDrawable shape(int fill, int radius, int border) {
        android.graphics.drawable.GradientDrawable d =
                new android.graphics.drawable.GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radius));
        if (border != 0) {
            d.setStroke(dp(1), border);
        }
        return d;
    }

    private TextView words(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(tr(s));
        t.setTextSize(sp);
        t.setTextColor(color);
        if (bold) {
            t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        }
        return t;
    }

    private static android.widget.LinearLayout.LayoutParams spaced(int w, int h, int top) {
        android.widget.LinearLayout.LayoutParams p =
                new android.widget.LinearLayout.LayoutParams(w, h);
        p.topMargin = top;
        return p;
    }

    private android.widget.LinearLayout card() {
        android.widget.LinearLayout c = new android.widget.LinearLayout(this);
        c.setOrientation(android.widget.LinearLayout.VERTICAL);
        c.setBackground(shape(CARD, 14, LINE));
        c.setPadding(dp(12), dp(10), dp(12), dp(10));
        rows.addView(c, spaced(-1, -2, dp(8)));
        return c;
    }

    private void action(String title, String hint, View.OnClickListener l) {
        android.widget.LinearLayout c = card();
        c.addView(words(title, 14, INK, true));
        c.addView(words(hint, 11, MUTED, false));
        c.setOnClickListener(l);
    }

    private void openMenu() {
        if (menu != null || editor != null) {
            return;
        }
        consuming = false;
        pad.releaseAll();
        showPad();
        if (!gamepadConnected) {
            pad.setVisibility(View.INVISIBLE);
        }
        gear.setVisibility(View.GONE);

        menu = new android.widget.LinearLayout(this);
        menu.setPadding(dp(8), dp(8), dp(8), dp(8));
        menu.setClickable(true);
        /* a tap on the game, left of the panel, closes it */
        View outside = new View(this);
        outside.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                closeMenu();
            }
        });
        menu.addView(outside, new android.widget.LinearLayout.LayoutParams(0, -1, 1f));

        android.widget.LinearLayout panel = new android.widget.LinearLayout(this);
        panel.setOrientation(android.widget.LinearLayout.VERTICAL);
        panel.setBackground(shape(PANEL, 22, 0));
        panel.setPadding(dp(12), dp(10), dp(12), dp(10));
        panel.setClickable(true);

        android.widget.LinearLayout head = new android.widget.LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        android.widget.LinearLayout names = new android.widget.LinearLayout(this);
        names.setOrientation(android.widget.LinearLayout.VERTICAL);
        names.addView(words("Fatal Frame III", 16, INK, true));
        names.addView(words("The Tormented", 11, MUTED, false));
        head.addView(names, new android.widget.LinearLayout.LayoutParams(0, -2, 1f));
        String clock = new java.text.SimpleDateFormat("HH:mm", Locale.US)
                .format(new java.util.Date());
        android.os.BatteryManager battery =
                (android.os.BatteryManager) getSystemService(Context.BATTERY_SERVICE);
        if (battery != null) {
            clock += "\n" + battery.getIntProperty(
                    android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY) + "%";
        }
        TextView status = words(clock, 11, INK, false);
        status.setGravity(Gravity.RIGHT);
        head.addView(status);
        panel.addView(head);

        rows = new android.widget.LinearLayout(this);
        rows.setOrientation(android.widget.LinearLayout.VERTICAL);
        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        scroll.addView(rows);
        android.widget.LinearLayout.LayoutParams sp =
                new android.widget.LinearLayout.LayoutParams(-1, 0, 1f);
        sp.topMargin = dp(6);
        panel.addView(scroll, sp);

        int width = Math.min(dp(360),
                getResources().getDisplayMetrics().widthPixels - dp(90));
        menu.addView(panel, new android.widget.LinearLayout.LayoutParams(width, -1));

        android.widget.LinearLayout rail = new android.widget.LinearLayout(this);
        rail.setOrientation(android.widget.LinearLayout.VERTICAL);
        rail.setBackground(shape(PANEL, 22, 0));
        rail.setPadding(dp(6), dp(6), dp(6), dp(6));
        rail.setClickable(true);
        railIcons = new TextView[RAIL.length];
        for (int i = 0; i < RAIL.length; i++) {
            final int tab = i;
            TextView icon = words(RAIL[i], 20, INK, false);
            icon.setGravity(Gravity.CENTER);
            icon.setContentDescription(TITLES[i]);
            icon.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    showTab(tab);
                }
            });
            android.widget.LinearLayout.LayoutParams ip =
                    new android.widget.LinearLayout.LayoutParams(-1, 0, 1f);
            ip.topMargin = dp(4);
            rail.addView(icon, ip);
            railIcons[i] = icon;
        }
        android.widget.LinearLayout.LayoutParams rp =
                new android.widget.LinearLayout.LayoutParams(dp(56), -1);
        rp.leftMargin = dp(8);
        menu.addView(rail, rp);

        addContentView(menu, new FrameLayout.LayoutParams(-1, -1));
        showTab(0);
    }

    private void showTab(int tab) {
        for (int i = 0; i < railIcons.length; i++) {
            railIcons[i].setBackground(shape(i == tab ? PICKED : CARD, 14,
                    i == tab ? BLUE : 0));
        }
        rows.removeAllViews();
        ((android.widget.ScrollView) rows.getParent()).scrollTo(0, 0);
        rows.addView(words(TITLES[tab], 14, BLUE, true), spaced(-1, -2, dp(4)));

        if (tab == 0) {
            action("\u25B6  Lanjutkan", "Kembali ke permainan", new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    closeMenu();
                }
            });
            action("\uD83D\uDCBE  Simpan di mana saja",
                    "Tidak bisa saat ada hantu atau adegan cerita", new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    closeMenu();
                    try {
                        nativeRequestSave();
                        Toast.makeText(ReiPanActivity.this, tr("Membuka menu simpan."),
                                Toast.LENGTH_SHORT).show();
                    } catch (UnsatisfiedLinkError ignored) {
                        /* the native library is not loaded yet */
                    }
                }
            });
            rows.addView(words(tr("Pengaturan game dan audio diatur dari menu bawaan game.")
                    + (CREATOR.isEmpty() ? "" : "\n" + tr("Port Android oleh ") + CREATOR), 11, MUTED, false),
                    spaced(-1, -2, dp(10)));
            option(LANGUAGE, new java.util.HashMap<String, String>());
        } else if (tab == 4) {
            action("\u2725  Atur tata letak sentuh", "Letak, ukuran, opasitas, dan tema",
                    new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    closeMenu();
                    openEditor();
                }
            });
        } else if (tab == 2) {
            preset("Mode ringan",
                    "Skala 1x, tanpa anti-aliasing, anisotropic, dan efek distorsi. Gambar kurang tajam.",
                    "1.0000", "1", "0");
            preset("Kembalikan grafis standar",
                    "Skala 1.5x dengan anti-aliasing dan efek menyala.",
                    "1.5000", "2", "1");
        } else if (tab == 5) {
            rows.addView(words("Bekerja saat sedang bermain. Cheat nonaktif lagi setelah game ditutup.", 11, MUTED, false));
            cheat(0,
                    "HP tak terbatas",
                    "HP diisi penuh terus-menerus. Reaksi terkena pukulan tetap muncul.");
            cheat(1,
                    "Flash tak terbatas",
                    "Jumlah flash kamera diisi ulang terus.");
            cheat(2,
                    "Film tak terbatas",
                    "Semua jenis film dijaga pada jumlah maksimum.");
            cheat(3,
                    "Item penyembuh tak terbatas",
                    "Item pemulih HP dijaga pada jumlah maksimum.");
            cheat(4,
                    "Sekali foto",
                    "Hantu kalah dalam satu foto yang mengenainya. Matikan kalau adegan cerita macet.");
            cheat(5,
                    "Buka semua",
                    "Membuka semua kesulitan, kostum, aksesori, lensa, misi, dan galeri. Yang sudah terbuka tetap ada di save.");
            action("Tambah poin kamera",
                    "Menambah 100.000 poin untuk upgrade kamera (maksimum 999.999). Tekan saat sedang bermain.",
                    new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    try {
                        nativeSetCheat(6, true);
                        Toast.makeText(ReiPanActivity.this, tr("Poin ditambahkan."),
                                Toast.LENGTH_SHORT).show();
                    } catch (UnsatisfiedLinkError ignored) {
                        /* the native library is not loaded yet */
                    }
                }
            });
        }

        java.util.Map<String, String> current = new java.util.HashMap<String, String>();
        try {
            if (android.os.Build.VERSION.SDK_INT >= 26) {
                readIni(current, new java.util.HashMap<String, String>());
            }
        } catch (java.io.IOException ignored) {
            /* no file yet: nothing is highlighted */
        }
        for (String group : GROUPS_OF_TAB[tab]) {
            if ("5".equals(group)) {
                rows.addView(words("Kamera", 14, BLUE, true), spaced(-1, -2, dp(12)));
            }
            for (String[] o : OPTIONS) {
                if (o[0].equals(group)) {
                    option(o, current);
                }
            }
        }
    }

    private void apply(String key, String value) {
        (key.startsWith("ui.") ? uiPrefs() : pendingPrefs())
                .edit().putString(key, value).apply();
        placeStats();
        if ("ui.lang".equals(key)) {
            closeMenu(); /* rebuild every label in the new language */
            openMenu();
            return;
        }
        if (!key.startsWith("ui.")) {
            applyPending();
            try {
                nativeReloadConfig();
            } catch (UnsatisfiedLinkError ignored) {
                /* read at the next start instead */
            }
        }
    }

    /* One tap sets the graphics options that weigh most on the GPU. */
    private void preset(String title, String hint, final String scale,
            final String msaa, final String extras) {
        action(title, hint, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                apply("render.mode", "native");
                apply("render.scale", scale);
                apply("render.msaa", msaa);
                apply("render.anisotropy", "1");
                apply("smoothing.extra_presents", "0");
                apply("shadow.filter", "none");
                /* light: GPU per pixel, so the CPU no longer computes it */
                apply("lighting.spotlights", "0".equals(extras) ? "fragment-all" : "vertex");
                apply("render.smooth_2d", extras);
                apply("ui.fx_distort", extras);
                apply("ui.fx_glow", extras);
                showTab(2);
            }
        });
    }

    /* A card with a switch for one cheat; the state lives in the native side. */
    private void cheat(final int which, String title, String hint) {
        android.widget.LinearLayout c = card();
        c.setOrientation(android.widget.LinearLayout.HORIZONTAL);
        c.setGravity(Gravity.CENTER_VERTICAL);
        android.widget.LinearLayout label = new android.widget.LinearLayout(this);
        label.setOrientation(android.widget.LinearLayout.VERTICAL);
        label.addView(words(title, 13, INK, true));
        label.addView(words(hint, 11, MUTED, false));
        c.addView(label, new android.widget.LinearLayout.LayoutParams(0, -2, 1f));
        android.widget.Switch toggle = new android.widget.Switch(this);
        try {
            toggle.setChecked(nativeCheat(which));
        } catch (UnsatisfiedLinkError ignored) {
            /* the native library is not loaded yet */
        }
        toggle.setOnCheckedChangeListener(
                new android.widget.CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(android.widget.CompoundButton b, boolean on) {
                try {
                    nativeSetCheat(which, on);
                } catch (UnsatisfiedLinkError ignored) {
                    /* the native library is not loaded yet */
                }
            }
        });
        c.addView(toggle);
    }

    /* One card per setting: a switch for on/off, otherwise a row of chips. */
    private void option(final String[] o, java.util.Map<String, String> current) {
        final boolean ui = o[1].startsWith("ui.");
        final String[] choices = o[3].split("\\|");
        String now = (ui ? uiPrefs() : pendingPrefs()).getString(o[1],
                ui ? choices[0].split("=")[0] : current.get(o[1]));
        if (o[1].startsWith("ui.fx_")) {
            now = fx(o[1]) ? "1" : "0";
        }
        android.widget.LinearLayout c = card();

        if (o[3].equals(OFF_ON) || o[3].equals("1=Nyala|0=Mati")) {
            c.setOrientation(android.widget.LinearLayout.HORIZONTAL);
            c.setGravity(Gravity.CENTER_VERTICAL);
            android.widget.LinearLayout label = new android.widget.LinearLayout(this);
            label.setOrientation(android.widget.LinearLayout.VERTICAL);
            label.addView(words(o[2], 13, INK, true));
            label.addView(words(hint(o[1]), 11, MUTED, false));
            c.addView(label, new android.widget.LinearLayout.LayoutParams(0, -2, 1f));
            android.widget.Switch toggle = new android.widget.Switch(this);
            toggle.setChecked("1".equals(now));
            if (Build.VERSION.SDK_INT >= 23) {
                int[][] states = {{android.R.attr.state_checked}, {}};
                toggle.setThumbTintList(new android.content.res.ColorStateList(
                        states, new int[] {BLUE, 0xFF9AA5B8}));
                toggle.setTrackTintList(new android.content.res.ColorStateList(
                        states, new int[] {0x801F5AA8, 0x809AA5B8}));
            }
            toggle.setOnCheckedChangeListener(
                    new android.widget.CompoundButton.OnCheckedChangeListener() {
                @Override
                public void onCheckedChanged(android.widget.CompoundButton b, boolean on) {
                    apply(o[1], on ? "1" : "0");
                }
            });
            c.addView(toggle);
            return;
        }

        c.addView(words(o[2], 13, INK, true));
        c.addView(words(hint(o[1]), 11, MUTED, false));
        android.widget.LinearLayout line = new android.widget.LinearLayout(this);
        final TextView[] chips = new TextView[choices.length];
        for (int i = 0; i < choices.length; i++) {
            final String[] pair = choices[i].split("=");
            final TextView chip = words(pair[1], 12, INK, false);
            chip.setPadding(dp(14), dp(8), dp(14), dp(8));
            chip.setBackground(pair[0].equals(now)
                    ? shape(PICKED, 10, BLUE) : shape(CHIP, 10, LINE));
            chip.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    for (TextView other : chips) {
                        other.setBackground(shape(CHIP, 10, LINE));
                    }
                    chip.setBackground(shape(PICKED, 10, BLUE));
                    apply(o[1], pair[0]);
                }
            });
            android.widget.LinearLayout.LayoutParams cp =
                    new android.widget.LinearLayout.LayoutParams(-2, -2);
            cp.rightMargin = dp(6);
            line.addView(chip, cp);
            chips[i] = chip;
        }
        android.widget.HorizontalScrollView slide =
                new android.widget.HorizontalScrollView(this);
        slide.setHorizontalScrollBarEnabled(false);
        slide.addView(line);
        c.addView(slide, spaced(-1, -2, dp(6)));
    }

    private void closeMenu() {
        if (menu != null) {
            ((ViewGroup) menu.getParent()).removeView(menu);
            menu = null;
            gear.setVisibility(View.VISIBLE);
            if (!gamepadConnected) {
                pad.setVisibility(View.VISIBLE);
                showPad();
            }
            hidePadLater();
        }
    }

    private void placeStats() {
        int corner = Integer.parseInt(uiPrefs().getString("ui.corner", "0"));
        int side = corner == 1 ? Gravity.RIGHT : corner == 2 ? Gravity.LEFT
                : Gravity.CENTER_HORIZONTAL;
        statsView.setLayoutParams(new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | side));
        if ("0".equals(uiPrefs().getString("ui.fps", "1"))) {
            statsView.setVisibility(View.GONE);
        }
    }

    private void showPad() {
        ui.removeCallbacks(hidePad);
        pad.animate().cancel();
        pad.setAlpha(pad.opacity);
        gear.animate().cancel();
        gear.setAlpha(1f);
    }

    private void hidePadLater() {
        ui.removeCallbacks(hidePad);
        ui.postDelayed(hidePad, HIDE_AFTER_MS);
    }

    private static boolean hasGamepad() {
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (d == null || d.isVirtual()) {
                continue;
            }
            /* Both, so that a fingerprint reader or remote that only claims
             * gamepad keys does not take the touch pad away. */
            int s = d.getSources();
            if ((s & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                    && (s & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK) {
                return true;
            }
        }
        return false;
    }

    private void refreshGamepad() {
        if (pad == null) {
            return;
        }
        gamepadConnected = hasGamepad();
        if (gamepadConnected) {
            closeEditor();
            gear.setAlpha(0.6f);
        }
        if (gamepadConnected) {
            ui.removeCallbacks(hidePad);
            consuming = false;
            pad.releaseAll();
            pad.setVisibility(View.INVISIBLE);
        } else {
            pad.setVisibility(View.VISIBLE);
            showPad();
            hidePadLater();
        }
    }

    private final InputManager.InputDeviceListener deviceListener =
            new InputManager.InputDeviceListener() {
        @Override
        public void onInputDeviceAdded(int id) {
            refreshGamepad();
        }

        @Override
        public void onInputDeviceRemoved(int id) {
            refreshGamepad();
        }

        @Override
        public void onInputDeviceChanged(int id) {
            /* Not a plug or unplug: leave the fade timer alone. */
            if (hasGamepad() != gamepadConnected) {
                refreshGamepad();
            }
        }
    };

    private final Runnable updateStats = new Runnable() {
        @Override
        public void run() {
            try {
                nativeStats(stats);
                /* the old combined switch stays on; the two below decide */
                nativeSetEffects(true);
                nativeSetFx(fx("ui.fx_distort"), fx("ui.fx_glow"));
                nativeSetStretch("1".equals(uiPrefs().getString("ui.stretch", "0")));
                long now = SystemClock.elapsedRealtimeNanos();
                if (lastStatsNs != 0 && stats[1] > 0) {
                    double fps = (stats[0] - lastFrames) * 1e9 / (now - lastStatsNs);
                    boolean minimal = "1".equals(uiPrefs().getString("ui.minimal", "0"));
                    statsView.setText(minimal ? String.format(Locale.US, "%.0f FPS", fps)
                            : String.format(Locale.US, "%.0f FPS  |  %dx%d (%d%%)  >  %dx%d",
                            fps, stats[1], stats[2], stats[5], stats[3], stats[4]));
                    statsView.setVisibility("0".equals(uiPrefs().getString("ui.fps", "1"))
                            ? View.GONE : View.VISIBLE);
                }
                lastFrames = stats[0];
                lastStatsNs = now;
            } catch (UnsatisfiedLinkError ignored) {
                /* the native library is not loaded yet */
            }
            ui.postDelayed(this, 500);
        }
    };

    /* Settings SDL and the renderer read from the environment when they start.
     * A value the environment already holds is left alone. */
    private static void envDefault(String name, String value) {
        try {
            if (android.system.Os.getenv(name) == null) {
                android.system.Os.setenv(name, value, true);
            }
        } catch (Throwable ignored) {
            /* the renderer keeps its own default */
        }
    }

    /* The game is landscape only.  SDL asks for an orientation to match the
     * window it creates; whatever it asks, the answer is landscape (either
     * way up, following the sensor, even with auto-rotate switched off). */
    @Override
    public void setRequestedOrientation(int requestedOrientation) {
        super.setRequestedOrientation(
                android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
    }

    /* Use the whole panel.
     *  - The window reaches under the camera cut-out, so the game is as wide as
     *    the screen instead of leaving a strip beside the notch.
     *  - The phone's own brightness is left alone; the game brightens its own
     *    picture instead (Options > Display).
     *  - The screen stays on. */
    private void applyDisplayMode() {
        try {
            android.view.Window window = getWindow();
            android.view.WindowManager.LayoutParams lp = window.getAttributes();
            boolean changed = false;

            if (android.os.Build.VERSION.SDK_INT >= 28) {
                int wanted = android.os.Build.VERSION.SDK_INT >= 30
                        ? android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                        : android.view.WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
                if (lp.layoutInDisplayCutoutMode != wanted) {
                    lp.layoutInDisplayCutoutMode = wanted;
                    changed = true;
                }
            }
            if (changed) {
                window.setAttributes(lp);
            }
            window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        } catch (Throwable ignored) {
            /* the defaults are fine */
        }
    }

    /* Hide the status bar and the navigation bar (a swipe from the edge shows
     * them for a moment, then they go away again), and let the window use the
     * space they leave. */
    @SuppressWarnings("deprecation")
    private void hideSystemUi() {
        try {
            android.view.Window window = getWindow();
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                window.setDecorFitsSystemWindows(false);
                android.view.WindowInsetsController controller = window.getInsetsController();
                if (controller != null) {
                    controller.hide(android.view.WindowInsets.Type.statusBars()
                            | android.view.WindowInsets.Type.navigationBars());
                    controller.setSystemBarsBehavior(
                            android.view.WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                }
            } else {
                window.getDecorView().setSystemUiVisibility(
                        View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                                | View.SYSTEM_UI_FLAG_FULLSCREEN
                                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
            }
        } catch (Throwable ignored) {
            /* the bars stay; nothing else depends on it */
        }
    }

    /* SDL restyles the window whenever the game's window changes state (it
     * shows the bars again and drops the cut-out mode for a window it does not
     * think of as fullscreen).  Saying it once is not enough, so it is said
     * again every moment while the game is up. */
    private final Runnable keepFullscreen = new Runnable() {
        @Override
        public void run() {
            applyDisplayMode();
            hideSystemUi();
            ui.postDelayed(this, 1000);
        }
    };

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            applyDisplayMode();
            hideSystemUi();
        }
    }

    /* The log, the settings and the saves live in /storage/emulated/0/FatalFrame3,
     * which the app can write only with "All files access".  A fresh install has
     * not been given it, so it is asked for once, on the first launch; the game
     * takes the folder from the next start on. */
    private void askForAllFilesAccess() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R
                || Environment.isExternalStorageManager()) {
            return;
        }
        SharedPreferences prefs = getSharedPreferences("reipan", MODE_PRIVATE);
        if (prefs.getBoolean("asked_all_files", false)) {
            return;
        }
        prefs.edit().putBoolean("asked_all_files", true).apply();
        Toast.makeText(this,
                tr("Aktifkan \"Izinkan akses ke semua file\", lalu kembali ke game."),
                Toast.LENGTH_LONG).show();
        try {
            startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                    Uri.parse("package:" + getPackageName())));
        } catch (Throwable first) {
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
            } catch (Throwable ignored) {
                /* no settings page to open */
            }
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        startedWithoutAccess = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                && !Environment.isExternalStorageManager();
        applyPending();
        applyDisplayMode();
        super.onCreate(savedInstanceState);
        hideSystemUi();
        askForAllFilesAccess();
        try {
            getWindow().setSustainedPerformanceMode(true);
        } catch (Throwable ignored) {
            /* not every device offers it */
        }
        pad = new PadView(this);
        addContentView(pad, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        statsView = new TextView(this);
        statsView.setTextColor(0xFFFFFFFF);
        statsView.setTextSize(12);
        statsView.setShadowLayer(3f, 1f, 1f, 0xFF000000);
        statsView.setBackgroundColor(0x66000000);
        statsView.setPadding(12, 4, 12, 4);
        statsView.setVisibility(View.GONE);
        addContentView(statsView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.CENTER_HORIZONTAL));

        gear = new TextView(this);
        gear.setText("\u2699");
        gear.setTextSize(22);
        gear.setTextColor(0xCCE8DFC8);
        gear.setPadding(28, 4, 28, 4);
        gear.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                openMenu();
            }
        });
        FrameLayout.LayoutParams gp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        gp.topMargin = Math.round(24 * getResources().getDisplayMetrics().density);
        addContentView(gear, gp);
        placeStats();
        if (!CREATOR.isEmpty() && savedInstanceState == null) {
            Toast.makeText(this, CREDIT, Toast.LENGTH_LONG).show();
        }

        inputManager = (InputManager) getSystemService(Context.INPUT_SERVICE);
    }

    /* ---- mini map ---- */
    private MiniMap miniMap;

    private final Runnable miniMapTick = new Runnable() {
        @Override
        public void run() {
            try {
                nativeSetParticles(1); /* salju selalu penuh, juga bila dulu diatur lebih jarang */
            } catch (UnsatisfiedLinkError ignored) {
                /* the native library is not loaded yet */
            }
            miniMap.refresh();
            ui.postDelayed(this, 16);
        }
    };

    private void startMiniMap() {
        if (miniMap == null) {
            miniMap = new MiniMap(this);
            FrameLayout.LayoutParams p =
                    new FrameLayout.LayoutParams(1, 1, Gravity.TOP | Gravity.LEFT);
            /* ketuk: buka layar peta milik game (tutup dengan segitiga) */
            miniMap.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    try {
                        nativeOpenMap();
                    } catch (UnsatisfiedLinkError ignored) {
                        /* the native library is not loaded yet */
                    }
                }
            });
            miniMap.setVisibility(View.GONE);
            addContentView(miniMap, p);
        }
        ui.removeCallbacks(miniMapTick);
        ui.post(miniMapTick);
    }

    /* Kotak peta di kanan atas; arah hadap karakter selalu ke atas. */
    private final class MiniMap extends View {
        private final float[] data = new float[4 + 128 * 8];
        private final android.graphics.Paint paint =
                new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Path rooms = new android.graphics.Path();
        private final android.graphics.Path[] room = new android.graphics.Path[128];
        private float range = 300f;
        private int opacity = 60;
        private float shownX, shownZ, shownAngle;
        private long shownAt;

        /* Game hanya 30 fps: geser sedikit demi sedikit di tiap frame layar. */
        private void smooth() {
            long now = android.os.SystemClock.uptimeMillis();
            float dx = data[0] - shownX, dz = data[1] - shownZ;
            if (now - shownAt > 200 || dx * dx + dz * dz > 200f * 200f) {
                shownX = data[0];
                shownZ = data[1];
                shownAngle = data[2];
            } else {
                float k = 1f - (float) Math.exp(-(now - shownAt) / 50.0);
                double turn = data[2] - shownAngle;
                turn = Math.atan2(Math.sin(turn), Math.cos(turn));
                shownX += dx * k;
                shownZ += dz * k;
                shownAngle += (float) turn * k;
            }
            shownAt = now;
            data[0] = shownX;
            data[1] = shownZ;
            data[2] = shownAngle;
        }

        MiniMap(Context context) {
            super(context);
            for (int i = 0; i < room.length; i++) {
                room[i] = new android.graphics.Path();
            }
        }

        void refresh() {
            String mode = uiPrefs().getString("ui.minimap", "1");
            String size = uiPrefs().getString("ui.minimap_size", "m");
            opacity = Integer.parseInt(uiPrefs().getString("ui.minimap_alpha", "60"));
            range = "2".equals(mode) ? 600f : 300f;
            int count = 0;
            if (!"0".equals(mode) && menu == null && editor == null) {
                try {
                    count = nativeMinimap(data);
                } catch (UnsatisfiedLinkError ignored) {
                    /* the native library is not loaded yet */
                }
            }
            int screen = getResources().getDisplayMetrics().widthPixels;
            int w = (int) (screen * ("s".equals(size) ? 0.15f
                    : "l".equals(size) ? 0.23f : 0.19f));
            FrameLayout.LayoutParams p = (FrameLayout.LayoutParams) getLayoutParams();
            if (p.width != w) {
                p.width = w;
                p.height = w / 2;
                p.leftMargin = (int) (screen * 0.855f) - w;
                p.topMargin = dp(22);
                setLayoutParams(p);
            }
            setVisibility(count > 0 ? View.VISIBLE : View.GONE);
            if (count > 0) {
                smooth();
                invalidate();
            }
        }

        @Override
        protected void onDraw(android.graphics.Canvas c) {
            float cx = getWidth() / 2f, cy = getHeight() / 2f, scale = cx / range;
            float px = data[0], pz = data[1];
            float sin = (float) Math.sin(data[2]), cos = (float) Math.cos(data[2]);
            int n = (int) data[3];

            c.saveLayerAlpha(0f, 0f, getWidth(), getHeight(), opacity * 255 / 100);
            c.clipRect(0, 0, getWidth(), getHeight());
            c.drawColor(0xFF17131A);
            for (int i = 0; i < n; i++) {
                android.graphics.Path r = room[i];
                r.reset();
                for (int k = 0; k < 4; k++) {
                    float dx = data[4 + i * 8 + k * 2] - px, dz = data[5 + i * 8 + k * 2] - pz;
                    float x = cx + (dx * cos - dz * sin) * scale;
                    float y = cy - (dx * sin + dz * cos) * scale;
                    if (k == 0) {
                        r.moveTo(x, y);
                    } else {
                        r.lineTo(x, y);
                    }
                }
                r.close();
            }
            /* Garis dulu, isi belakangan: garis di dalam denah tertutup,
             * sehingga hanya dinding luarnya yang terlihat. */
            paint.setStyle(android.graphics.Paint.Style.STROKE);
            paint.setStrokeWidth(dp(3));
            paint.setColor(0xFFD2B483);
            for (int i = 0; i < n; i++) {
                c.drawPath(room[i], paint);
            }
            paint.setStyle(android.graphics.Paint.Style.FILL);
            paint.setColor(0xFF5B465C);
            for (int i = 0; i < n; i++) {
                c.drawPath(room[i], paint);
            }

            /* sorot senter, lalu titik karakter */
            rooms.reset();
            rooms.moveTo(cx, cy);
            rooms.lineTo(cx - dp(11), cy - dp(20));
            rooms.lineTo(cx + dp(11), cy - dp(20));
            rooms.close();
            paint.setColor(0x66FFE2A0);
            c.drawPath(rooms, paint);
            paint.setColor(0xFFFFD66B);
            c.drawCircle(cx, cy, dp(3), paint);
            c.restore();
        }
    }

    @Override
    protected void onPause() {
        ui.removeCallbacks(miniMapTick);
        ui.removeCallbacks(keepFullscreen);
        closeEditor();
        closeMenu();
        ui.removeCallbacks(updateStats);
        ui.removeCallbacks(hidePad);
        inputManager.unregisterInputDeviceListener(deviceListener);
        consuming = false;
        setPaused(true);
        if (pad != null) {
            pad.releaseAll();
        }
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        startMiniMap();
        ui.removeCallbacks(keepFullscreen);
        ui.post(keepFullscreen);
        /* Back from the permission page: the log, settings and saves were
         * looked for without access, so start over by ourselves. */
        if (startedWithoutAccess && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                && Environment.isExternalStorageManager()) {
            startActivity(Intent.makeRestartActivityTask(getPackageManager()
                    .getLaunchIntentForPackage(getPackageName()).getComponent()));
            Runtime.getRuntime().exit(0);
        }
        inputManager.registerInputDeviceListener(deviceListener, ui);
        refreshGamepad();
        ui.removeCallbacks(updateStats);
        lastStatsNs = 0;
        ui.post(updateStats);
        /* The surface comes back a moment after onResume. */
        ui.postDelayed(new Runnable() {
            @Override
            public void run() {
                setPaused(false);
            }
        }, 500);
    }

    private static void setPaused(boolean paused) {
        try {
            nativeSetPaused(paused);
        } catch (UnsatisfiedLinkError ignored) {
            /* the native library is not loaded yet */
        }
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent ev) {
        if (pad == null || gamepadConnected || editor != null || menu != null) {
            return super.dispatchTouchEvent(ev);
        }
        pad.getLocationInWindow(loc);
        int action = ev.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN) {
            showPad();
            consuming = pad.hitsControl(ev.getX(0) - loc[0], ev.getY(0) - loc[1]);
        }
        pad.onTouch(ev, loc[0], loc[1]);
        boolean handled = consuming;
        if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
            hidePadLater();
        }
        if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
            consuming = false;
        }
        return handled ? true : super.dispatchTouchEvent(ev);
    }

    /** The drawn pad.  It takes no touches itself; the activity feeds it. */
    static final class PadView extends View {
        private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final RectF rect = new RectF();

        private float w, h, u;
        private float lsx, lsy, lsr, rsx, rsy, rsr;
        private float dpx, dpy, dpr;
        private float fbx, fby, fbo, fbr;
        private float l3x, l3y, r3x, r3y, thr;
        private final RectF rL1 = new RectF(), rL2 = new RectF(), rR1 = new RectF(), rR2 = new RectF();
        private final RectF rStart = new RectF(), rSelect = new RectF();

        private int buttons;
        private float lsDx, lsDy, rsDx, rsDy;
        private int lsId = -1, rsId = -1;

        private static final int N = 12, CLASSIC = 3;
        final float[] scale = new float[N];
        private final float[] offX = new float[N], offY = new float[N];
        float globalScale, opacity;
        int theme, selected = -1;
        boolean editing;
        Runnable onSelect;
        private float dragX, dragY;

        PadView(Context c) {
            super(c);
            load();
            line.setStyle(Paint.Style.STROKE);
            fill.setStyle(Paint.Style.FILL);
            text.setTextAlign(Paint.Align.CENTER);
        }

        @Override
        protected void onSizeChanged(int nw, int nh, int ow, int oh) {
            w = nw;
            h = nh;
            u = nh;
            line.setStrokeWidth(Math.max(2f, 0.006f * u));
            text.setTextSize(0.05f * u);

            relayout();
        }

        private float size(int g) {
            return globalScale * scale[g];
        }

        private void place(RectF r, int g, float left, float top, float right, float bottom) {
            float cx = (left + right) / 2f + offX[g] * u, cy = (top + bottom) / 2f + offY[g] * u;
            float hw = (right - left) / 2f * size(g), hh = (bottom - top) / 2f * size(g);
            r.set(cx - hw, cy - hh, cx + hw, cy + hh);
        }

        void relayout() {
            dpx = (0.20f + offX[0]) * u;  dpy = (0.56f + offY[0]) * u;  dpr = 0.16f * u * size(0);
            fbx = w + (offX[1] - 0.20f) * u;  fby = (0.56f + offY[1]) * u;
            fbo = 0.115f * u * size(1);  fbr = 0.075f * u * size(1);
            lsx = (0.62f + offX[2]) * u;  lsy = (0.72f + offY[2]) * u;  lsr = 0.19f * u * size(2);
            rsx = w + (offX[3] - 0.62f) * u;  rsy = (0.72f + offY[3]) * u;  rsr = 0.19f * u * size(3);
            place(rL1, 4, 0.05f * u, 0.23f * u, 0.31f * u, 0.34f * u);
            place(rL2, 5, 0.05f * u, 0.10f * u, 0.31f * u, 0.21f * u);
            place(rR1, 6, w - 0.31f * u, 0.23f * u, w - 0.05f * u, 0.34f * u);
            place(rR2, 7, w - 0.31f * u, 0.10f * u, w - 0.05f * u, 0.21f * u);
            place(rSelect, 8, w / 2f - 0.27f * u, 0.86f * u, w / 2f - 0.07f * u, 0.94f * u);
            place(rStart, 9, w / 2f + 0.07f * u, 0.86f * u, w / 2f + 0.27f * u, 0.94f * u);
            l3x = (0.62f + offX[10]) * u;  l3y = (0.44f + offY[10]) * u;
            r3x = w + (offX[11] - 0.62f) * u;  r3y = (0.44f + offY[11]) * u;
            thr = 0.045f * u * size(10);
            invalidate();
        }

        /* L3 and R3 are sized on their own; thr holds L3's radius. */
        private float r3r() {
            return 0.045f * u * size(11);
        }

        private RectF bounds(int g) {
            RectF[] flat = {rL1, rL2, rR1, rR2, rSelect, rStart};
            if (g >= 4 && g <= 9) {
                return new RectF(flat[g - 4]);
            }
            float[] x = {dpx, fbx, lsx, rsx}, y = {dpy, fby, lsy, rsy}, r = {dpr, fbo + fbr, lsr, rsr};
            float cx, cy, cr;
            if (g < 4) {
                cx = x[g]; cy = y[g]; cr = r[g];
            } else {
                cx = g == 10 ? l3x : r3x; cy = g == 10 ? l3y : r3y; cr = g == 10 ? thr : r3r();
            }
            return new RectF(cx - cr, cy - cr, cx + cr, cy + cr);
        }

        @Override
        public boolean onTouchEvent(MotionEvent ev) {
            if (!editing) {
                return false;
            }
            float x = ev.getX(), y = ev.getY();
            if (ev.getActionMasked() == MotionEvent.ACTION_DOWN) {
                /* The smallest control under the finger wins where they overlap. */
                selected = -1;
                float best = Float.MAX_VALUE;
                for (int g = 0; g < N; g++) {
                    RectF r = bounds(g);
                    if (r.contains(x, y) && r.width() * r.height() < best) {
                        best = r.width() * r.height();
                        selected = g;
                    }
                }
                if (onSelect != null) {
                    onSelect.run();
                }
                invalidate();
            } else if (ev.getActionMasked() == MotionEvent.ACTION_MOVE && selected >= 0) {
                RectF r = bounds(selected);
                float nx = Math.max(0f, Math.min(w, r.centerX() + x - dragX));
                float ny = Math.max(0f, Math.min(h, r.centerY() + y - dragY));
                offX[selected] += (nx - r.centerX()) / u;
                offY[selected] += (ny - r.centerY()) / u;
                relayout();
            }
            dragX = x;
            dragY = y;
            return true;
        }

        private android.content.SharedPreferences prefs() {
            return getContext().getSharedPreferences("pad", Context.MODE_PRIVATE);
        }

        private void load() {
            android.content.SharedPreferences p = prefs();
            globalScale = p.getFloat("size", 1f);
            opacity = p.getFloat("opacity", 1f);
            theme = p.getInt("theme", 0);
            for (int g = 0; g < N; g++) {
                scale[g] = p.getFloat("s" + g, 1f);
                offX[g] = p.getFloat("x" + g, 0f);
                offY[g] = p.getFloat("y" + g, 0f);
            }
        }

        void save() {
            android.content.SharedPreferences.Editor e = prefs().edit();
            e.putFloat("size", globalScale).putFloat("opacity", opacity).putInt("theme", theme);
            for (int g = 0; g < N; g++) {
                e.putFloat("s" + g, scale[g]).putFloat("x" + g, offX[g]).putFloat("y" + g, offY[g]);
            }
            e.apply();
        }

        /* Positions and sizes back to the defaults; the theme stays. */
        void reset() {
            globalScale = opacity = 1f;
            for (int g = 0; g < N; g++) {
                scale[g] = 1f;
                offX[g] = offY[g] = 0f;
            }
            relayout();
        }

        @Override
        public boolean hasOverlappingRendering() {
            return false;
        }

        private static boolean near(float x, float y, float cx, float cy, float r) {
            float dx = x - cx, dy = y - cy;
            return dx * dx + dy * dy <= r * r;
        }

        private static boolean in(RectF r, float x, float y, float pad) {
            return x >= r.left - pad && x <= r.right + pad && y >= r.top - pad && y <= r.bottom + pad;
        }

        boolean hitsControl(float x, float y) {
            return near(x, y, lsx, lsy, lsr * 1.35f)
                    || near(x, y, rsx, rsy, rsr * 1.35f)
                    || buttonsAt(x, y) != 0;
        }

        /** The buttons a finger at (x, y) is pressing. */
        private int buttonsAt(float x, float y) {
            int b = 0;
            if (near(x, y, dpx, dpy, dpr * 1.15f)) {
                float dx = x - dpx, dy = y - dpy, t = dpr * 0.30f;
                if (dy < -t) b |= 1 << UP;
                if (dy > t) b |= 1 << DOWN;
                if (dx < -t) b |= 1 << LEFT;
                if (dx > t) b |= 1 << RIGHT;
            }
            float fr = fbr * 1.3f;
            if (near(x, y, fbx, fby - fbo, fr)) b |= 1 << TRIANGLE;
            if (near(x, y, fbx, fby + fbo, fr)) b |= 1 << CROSS;
            if (near(x, y, fbx - fbo, fby, fr)) b |= 1 << SQUARE;
            if (near(x, y, fbx + fbo, fby, fr)) b |= 1 << CIRCLE;
            float p = 0.02f * u;
            if (in(rL1, x, y, p)) b |= 1 << L1;
            if (in(rL2, x, y, p)) b |= 1 << L2;
            if (in(rR1, x, y, p)) b |= 1 << R1;
            if (in(rR2, x, y, p)) b |= 1 << R2;
            if (in(rStart, x, y, p)) b |= 1 << START;
            if (in(rSelect, x, y, p)) b |= 1 << SELECT;
            if (near(x, y, l3x, l3y, thr * 1.4f)) b |= 1 << L3;
            if (near(x, y, r3x, r3y, r3r() * 1.4f)) b |= 1 << R3;
            return b;
        }

        private void setStick(boolean left, float x, float y) {
            float cx = left ? lsx : rsx, cy = left ? lsy : rsy, r = left ? lsr : rsr;
            float dx = (x - cx) / r, dy = (y - cy) / r;
            float len = (float) Math.sqrt(dx * dx + dy * dy);
            if (len > 1f) {
                dx /= len;
                dy /= len;
            } else if (len < 0.10f) {
                dx = 0f;
                dy = 0f;
            }
            if (left) {
                lsDx = dx;
                lsDy = dy;
            } else {
                rsDx = dx;
                rsDy = dy;
            }
        }

        void onTouch(MotionEvent ev, int offX, int offY) {
            int action = ev.getActionMasked();
            if (action == MotionEvent.ACTION_CANCEL) {
                releaseAll();
                return;
            }
            boolean allUp = action == MotionEvent.ACTION_UP;
            int upIndex = action == MotionEvent.ACTION_POINTER_UP ? ev.getActionIndex() : -1;
            int downIndex = (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN)
                    ? ev.getActionIndex() : -1;

            int nb = 0;
            boolean lsSeen = false, rsSeen = false;
            if (!allUp) {
                for (int i = 0; i < ev.getPointerCount(); i++) {
                    if (i == upIndex) {
                        continue;
                    }
                    int id = ev.getPointerId(i);
                    float x = ev.getX(i) - offX, y = ev.getY(i) - offY;
                    if (id == lsId) {
                        setStick(true, x, y);
                        lsSeen = true;
                    } else if (id == rsId) {
                        setStick(false, x, y);
                        rsSeen = true;
                    } else if (i == downIndex && near(x, y, lsx, lsy, lsr * 1.35f)) {
                        lsId = id;
                        setStick(true, x, y);
                        lsSeen = true;
                    } else if (i == downIndex && near(x, y, rsx, rsy, rsr * 1.35f)) {
                        rsId = id;
                        setStick(false, x, y);
                        rsSeen = true;
                    } else {
                        nb |= buttonsAt(x, y);
                    }
                }
            }
            if (!lsSeen) {
                lsId = -1;
                lsDx = 0f;
                lsDy = 0f;
            }
            if (!rsSeen) {
                rsId = -1;
                rsDx = 0f;
                rsDy = 0f;
            }
            buttons = nb;
            push();
        }

        void releaseAll() {
            buttons = 0;
            lsId = rsId = -1;
            lsDx = lsDy = rsDx = rsDy = 0f;
            push();
        }

        private void push() {
            send();
            invalidate();
        }

        private void send() {
            /* L3 dan R3 ditukar: tiap tombol menjalankan fungsi yang satunya. */
            int out = buttons & ~((1 << L3) | (1 << R3));
            if ((buttons & (1 << L3)) != 0) {
                out |= 1 << R3;
            }
            if ((buttons & (1 << R3)) != 0) {
                out |= 1 << L3;
            }
            try {
                nativeTouchPad(out,
                        (int) (lsDx * 32767f), (int) (lsDy * 32767f),
                        (int) (rsDx * 32767f), (int) (rsDy * 32767f));
            } catch (UnsatisfiedLinkError e) {
                // the native library is not up yet
            }
        }

        // ---- drawing -------------------------------------------------------

        private boolean down(int b) {
            return (buttons & (1 << b)) != 0;
        }

        /* Theme: a lacquer-black old camera with brass rings, paper talismans
         * (ofuda) for the flat keys, and a red spirit glow under a press.
         * All drawn here; no game artwork. */
        /* lacquer, rim, bone, paper, ink, glow: one row per horror theme */
        private static final int[][] PALETTE = {
            {0x140D0B, 0xB89A62, 0xE8DFC8, 0xCDBB90, 0x2A1712, 0xB3201B},
            {0x22060A, 0x9E1B1B, 0xF0D5CE, 0x6E1014, 0xF2DCD2, 0xFF2A20},
            {0x07131C, 0x8FC6D6, 0xE4F6FA, 0xB7D3DA, 0x0C232D, 0x3FB8E0},
        };
        private int LACQUER, BRASS, BONE, PAPER, INK, BLOOD;

        private boolean classic(float cx, float cy, float r, boolean pressed) {
            if (theme != CLASSIC) {
                return false;
            }
            fill.setColor(a(0xFFFFFF, pressed ? 110 : 18));
            canvas.drawCircle(cx, cy, r, fill);
            line.setColor(a(0xFFFFFF, pressed ? 230 : 120));
            canvas.drawCircle(cx, cy, r, line);
            return true;
        }

        private Canvas canvas;

        private static int a(int rgb, int alpha) {
            return (alpha << 24) | rgb;
        }

        private void glow(float cx, float cy, float r) {
            fill.setShader(new android.graphics.RadialGradient(cx, cy, r,
                    new int[] {a(BLOOD, 230), a(BLOOD, 130), a(BLOOD, 0)},
                    new float[] {0f, 0.6f, 1f}, android.graphics.Shader.TileMode.CLAMP));
            fill.setAlpha(255);
            canvas.drawCircle(cx, cy, r, fill);
            fill.setShader(null);
        }

        private void stroke(float cx, float cy, float r, int color, float width) {
            float old = line.getStrokeWidth();
            line.setColor(color);
            line.setStrokeWidth(old * width);
            canvas.drawCircle(cx, cy, r, line);
            line.setStrokeWidth(old);
        }

        /* A camera lens seen head on: brass bezel, engraved ticks, dark glass. */
        private void lens(float cx, float cy, float r, boolean pressed, int ticks) {
            if (classic(cx, cy, r, pressed)) {
                return;
            }
            if (pressed) {
                glow(cx, cy, r * 1.45f);
            }
            fill.setColor(a(LACQUER, pressed ? 170 : 110));
            canvas.drawCircle(cx, cy, r, fill);
            stroke(cx, cy, r, a(BRASS, pressed ? 255 : 190), 1.4f);
            stroke(cx, cy, r * 0.82f, a(BRASS, 90), 0.6f);
            line.setColor(a(BRASS, 150));
            for (int i = 0; i < ticks; i++) {
                double t = 2 * Math.PI * i / ticks;
                float x = (float) Math.cos(t), y = (float) Math.sin(t);
                canvas.drawLine(cx + x * r * 0.86f, cy + y * r * 0.86f,
                        cx + x * r * 0.95f, cy + y * r * 0.95f, line);
            }
        }

        private void word(String s, float cx, float cy, int color) {
            android.graphics.Typeface old = text.getTypeface();
            text.setTypeface(android.graphics.Typeface.create(
                    android.graphics.Typeface.SERIF, android.graphics.Typeface.BOLD));
            text.setColor(color);
            canvas.drawText(s, cx, cy + text.getTextSize() * 0.35f, text);
            text.setTypeface(old);
        }

        /* A paper talisman: torn short ends, an inked frame and a red seal. */
        private void label(RectF r, String s, boolean pressed) {
            text.setTextSize(r.height() * 0.45f);
            if (theme == CLASSIC) {
                fill.setColor(a(0xFFFFFF, pressed ? 110 : 18));
                canvas.drawRoundRect(r, 0.02f * u, 0.02f * u, fill);
                line.setColor(a(0xFFFFFF, pressed ? 230 : 120));
                canvas.drawRoundRect(r, 0.02f * u, 0.02f * u, line);
                word(s, r.centerX(), r.centerY(), a(0xFFFFFF, pressed ? 255 : 170));
                return;
            }
            if (pressed) {
                glow(r.centerX(), r.centerY(), r.width() * 0.75f);
            }
            float n = r.height() * 0.12f;
            path.reset();
            path.moveTo(r.left, r.top);
            path.lineTo(r.right, r.top);
            path.lineTo(r.right - n, r.top + r.height() * 0.3f);
            path.lineTo(r.right, r.top + r.height() * 0.55f);
            path.lineTo(r.right - n * 0.7f, r.top + r.height() * 0.8f);
            path.lineTo(r.right, r.bottom);
            path.lineTo(r.left, r.bottom);
            path.lineTo(r.left + n, r.top + r.height() * 0.7f);
            path.lineTo(r.left, r.top + r.height() * 0.45f);
            path.lineTo(r.left + n * 0.8f, r.top + r.height() * 0.2f);
            path.close();
            fill.setColor(a(PAPER, pressed ? 240 : 150));
            canvas.drawPath(path, fill);
            line.setColor(a(INK, 190));
            canvas.drawRect(r.left + n * 1.6f, r.top + n, r.right - n * 1.6f,
                    r.bottom - n, line);
            fill.setColor(a(BLOOD, 220));
            canvas.drawCircle(r.right - n * 2.8f, r.bottom - n * 2.2f, n * 0.7f, fill);
            word(s, r.centerX(), r.centerY(), a(INK, 255));
        }

        /* The stick cap is an aperture: six blades around a red core. */
        private void stick(float cx, float cy, float r, float dx, float dy) {
            boolean moved = dx != 0f || dy != 0f;
            lens(cx, cy, r, false, 24);
            float x = cx + dx * r * 0.55f, y = cy + dy * r * 0.55f, k = r * 0.46f;
            if (theme == CLASSIC) {
                fill.setColor(a(0xFFFFFF, moved ? 130 : 50));
                canvas.drawCircle(x, y, k, fill);
                return;
            }
            if (moved) {
                glow(x, y, k * 1.6f);
            }
            fill.setColor(a(LACQUER, 210));
            canvas.drawCircle(x, y, k, fill);
            stroke(x, y, k, a(BRASS, 230), 1.2f);
            line.setColor(a(BRASS, 170));
            for (int i = 0; i < 6; i++) {
                double t = Math.PI * i / 3, t2 = t + Math.PI * 0.62;
                canvas.drawLine(x + (float) Math.cos(t) * k * 0.38f,
                        y + (float) Math.sin(t) * k * 0.38f,
                        x + (float) Math.cos(t2) * k * 0.9f,
                        y + (float) Math.sin(t2) * k * 0.9f, line);
            }
            fill.setColor(a(BLOOD, moved ? 255 : 170));
            canvas.drawCircle(x, y, k * 0.16f, fill);
        }

        private void arrow(float cx, float cy, float dirX, float dirY, boolean pressed) {
            float s = dpr * 0.16f;
            if (pressed && theme != CLASSIC) {
                glow(cx, cy, s * 2.6f);
            }
            path.reset();
            path.moveTo(cx + dirX * s * 1.4f, cy + dirY * s * 1.4f);
            path.lineTo(cx - dirX * s * 0.8f + dirY * s, cy - dirY * s * 0.8f + dirX * s);
            path.lineTo(cx - dirX * s * 0.3f, cy - dirY * s * 0.3f);
            path.lineTo(cx - dirX * s * 0.8f - dirY * s, cy - dirY * s * 0.8f - dirX * s);
            path.close();
            fill.setColor(a(BONE, pressed ? 255 : 170));
            canvas.drawPath(path, fill);
        }

        /* PlayStation shapes keep their hues, faded like old pigment. */
        private void symbol(int kind, float cx, float cy, float r, int color, boolean pressed) {
            lens(cx, cy, r, pressed, 12);
            float old = line.getStrokeWidth();
            line.setStrokeWidth(old * 1.8f);
            if (theme == CLASSIC) {
                color = kind == TRIANGLE ? 0x4CD964 : kind == CROSS ? 0x5AA0FF
                        : kind == CIRCLE ? 0xFF5A5A : 0xFF7FC8;
            }
            line.setColor(a(color, pressed ? 255 : 220));
            float s = r * 0.42f;
            switch (kind) {
                case TRIANGLE:
                    path.reset();
                    path.moveTo(cx, cy - s * 1.1f);
                    path.lineTo(cx + s, cy + s * 0.7f);
                    path.lineTo(cx - s, cy + s * 0.7f);
                    path.close();
                    canvas.drawPath(path, line);
                    break;
                case CIRCLE:
                    canvas.drawCircle(cx, cy, s, line);
                    break;
                case CROSS:
                    canvas.drawLine(cx - s, cy - s, cx + s, cy + s, line);
                    canvas.drawLine(cx + s, cy - s, cx - s, cy + s, line);
                    break;
                default:
                    rect.set(cx - s, cy - s, cx + s, cy + s);
                    canvas.drawRect(rect, line);
                    break;
            }
            line.setStrokeWidth(old);
        }

        @Override
        protected void onDraw(Canvas c) {
            canvas = c;
            int[] p = PALETTE[theme < CLASSIC ? theme : 0];
            LACQUER = p[0];
            BRASS = p[1];
            BONE = theme == CLASSIC ? 0xFFFFFF : p[2];
            PAPER = p[3];
            INK = p[4];
            BLOOD = p[5];
            lens(dpx, dpy, dpr, false, 32);
            float k = dpr * 0.58f;
            arrow(dpx, dpy - k, 0f, -1f, down(UP));
            arrow(dpx, dpy + k, 0f, 1f, down(DOWN));
            arrow(dpx - k, dpy, -1f, 0f, down(LEFT));
            arrow(dpx + k, dpy, 1f, 0f, down(RIGHT));

            symbol(TRIANGLE, fbx, fby - fbo, fbr, 0x8FB89A, down(TRIANGLE));
            symbol(CROSS, fbx, fby + fbo, fbr, 0x8AA6C8, down(CROSS));
            symbol(SQUARE, fbx - fbo, fby, fbr, 0xC79AAE, down(SQUARE));
            symbol(CIRCLE, fbx + fbo, fby, fbr, 0xD4574C, down(CIRCLE));

            stick(lsx, lsy, lsr, lsDx, lsDy);
            stick(rsx, rsy, rsr, rsDx, rsDy);

            label(rL1, "L1", down(L1));
            label(rL2, "L2", down(L2));
            label(rR1, "R1", down(R1));
            label(rR2, "R2", down(R2));
            label(rSelect, "SELECT", down(SELECT));
            label(rStart, "START", down(START));

            lens(l3x, l3y, thr, down(L3), 0);
            lens(r3x, r3y, r3r(), down(R3), 0);
            text.setTextSize(thr * 1.1f);
            word("L3", l3x, l3y, a(BONE, 200));
            text.setTextSize(r3r() * 1.1f);
            word("R3", r3x, r3y, a(BONE, 200));
            if (editing && selected >= 0) {
                line.setColor(0xFFFFD54A);
                canvas.drawRect(bounds(selected), line);
            }
        }
    }
}
