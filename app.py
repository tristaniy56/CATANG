"""
CATANG - Catatan Keuangan
=========================

Draft aplikasi web pencatatan keuangan pribadi berbasis Streamlit.

Alur aplikasi:
1. Halaman awal   : Masuk (email) atau Daftar (nama pengguna, nama pekerjaan,
                    status gaji tetap + nominal gaji, umur, email) - tanpa password.
2. Halaman Profil : seluruh data pendaftaran muncul di sini + ringkasan cepat.
3. Sidebar berisi 3 opsi halaman utama:
   - Pencatatan Harian  : 31 halaman hari per bulan (seperti slide); baris
                         pengeluaran dan pendapatan bisa ditambah / dikurangi;
                         ada kolom keterangan tanggal.
   - Ringkasan Bulanan  : catatan harian dikelompokkan per bulan (12 halaman bulan).
   - Ringkasan Tahunan  : statistik keuangan setahun (performa, pengeluaran,
                         laba rugi) dalam bentuk grafik dan tabel.

Penyimpanan data: file JSON di folder data/ (multi-pengguna, kunci = email).

Cara menjalankan:
    pip install -r requirements.txt
    streamlit run catang_app.py
"""

import calendar
import hashlib
import json
import os
import re
from datetime import datetime
from html import escape

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# KONSTANTA & KONFIGURASI
# ---------------------------------------------------------------------------
try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:  # dijalankan tanpa __file__ (mis. beberapa mode testing)
    BASE_DIR = os.getcwd()

DATA_DIR = os.path.join(BASE_DIR, "data")
FILE_PROFIL = os.path.join(DATA_DIR, "profiles.json")

NAMA_BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
              "Agustus", "September", "Oktober", "November", "Desember"]
NAMA_BULAN_SINGKAT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul",
                      "Agu", "Sep", "Okt", "Nov", "Des"]
NAMA_HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

st.set_page_config(
    page_title="Catang - Catatan Keuangan",
    page_icon=":material/account_balance_wallet:",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# UTILITAS UMUM
# ---------------------------------------------------------------------------
def rupiah(nilai):
    """Format angka menjadi format mata uang Rupiah, contoh: Rp 1.250.000."""
    try:
        nilai = int(nilai)
    except (TypeError, ValueError):
        nilai = 0
    tanda = "-" if nilai < 0 else ""
    return f"{tanda}Rp {abs(nilai):,}".replace(",", ".")


def tanggal_indo(iso_teks):
    """Ubah 'YYYY-MM-DD HH:MM' menjadi '18 Desember 2026'."""
    try:
        t = datetime.strptime(iso_teks, "%Y-%m-%d %H:%M")
        return f"{t.day} {NAMA_BULAN[t.month - 1]} {t.year}"
    except (TypeError, ValueError):
        return iso_teks or "-"


def muat_json(path, bawaan):
    """Muat isi file JSON; jika tidak ada / rusak, kembalikan nilai bawaan."""
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as berkas:
                return json.load(berkas)
    except (OSError, json.JSONDecodeError):
        pass
    return bawaan() if callable(bawaan) else bawaan


def simpan_json(path, data):
    """Simpan data ke file JSON (folder data/ dibuat otomatis)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as berkas:
        json.dump(data, berkas, ensure_ascii=False, indent=2)


def path_catatan(email):
    """Path file catatan milik satu pengguna (aman untuk nama file)."""
    aman = re.sub(r"[^A-Za-z0-9]+", "_", email).strip("_")[:40] or "pengguna"
    sidik = hashlib.md5(email.encode("utf-8")).hexdigest()[:8]
    return os.path.join(DATA_DIR, f"catatan_{aman}_{sidik}.json")


def set_flash(pesan):
    """Simpan pesan notifikasi untuk ditampilkan sekali setelah rerun."""
    st.session_state["flash"] = {"pesan": pesan}


def tampilkan_flash():
    """Tampilkan (lalu hapus) pesan notifikasi dari aksi sebelumnya."""
    info = st.session_state.get("flash")
    if info:
        st.success(info["pesan"])
        st.session_state["flash"] = None


def init_state():
    """Nilai awal session state."""
    ss = st.session_state
    ss.setdefault("logged_in", False)
    ss.setdefault("email", "")
    ss.setdefault("profil", None)
    ss.setdefault("catatan", {})
    ss.setdefault("flash", None)
    ss.setdefault("baris", {})        # baris dinamis per tanggal: {kdate: {...}}
    ss.setdefault("init_hari", set())  # tanggal yang barisnya sudah diinisialisasi


def masuk_akun(email, profil):
    """Set session state setelah berhasil masuk / mendaftar."""
    ss = st.session_state
    ss["logged_in"] = True
    ss["email"] = email
    ss["profil"] = profil
    ss["catatan"] = muat_json(path_catatan(email), dict)
    ss["baris"] = {}
    ss["init_hari"] = set()
    ss["flash"] = None
    # Radio navigasi belum dibuat pada putaran ini, jadi aman disetel di sini.
    ss["nav"] = "Profil"


def keluar():
    """Keluar dari akun: reset state, form pendaftaran ikut dibersihkan."""
    for kunci in ("logged_in", "email", "profil", "catatan", "flash",
                  "baris", "init_hari", "ingin_pindah",
                  "reg_nama", "reg_pekerjaan", "reg_status", "reg_gaji",
                  "reg_umur", "reg_email"):
        st.session_state.pop(kunci, None)
    init_state()
    st.rerun()


# ---------------------------------------------------------------------------
# KOMPONEN TAMPILAN
# ---------------------------------------------------------------------------
def tampilkan_css():
    """Tema hijau 'dompet digital': kartu metrik, hero, tombol."""
    st.markdown(
        """
        <style>
          /* ---- kartu metrik ---- */
          .kartu { background:#ffffff; border:1px solid #e6eef4; border-radius:14px;
                   padding:14px 18px; box-shadow:0 1px 3px rgba(15,23,42,.07);
                   margin-bottom:8px; }
          .kartu .lbl { font-size:.68rem; font-weight:700; letter-spacing:.09em;
                        text-transform:uppercase; color:#64748b; }
          .kartu .val { font-size:1.38rem; font-weight:800; color:#0f172a;
                        margin-top:3px; line-height:1.3; }
          .kartu .val.pos { color:#047857; }
          .kartu .val.neg { color:#dc2626; }
          .kartu .val.net { color:#1d4ed8; }
          .kartu .val.amb { color:#b45309; }
          .kartu .sub { font-size:.75rem; color:#94a3b8; margin-top:2px; }
          /* ---- logo & hero ---- */
          .logo-catang { font-size:1.35rem; font-weight:900; letter-spacing:.22em;
                         background:linear-gradient(90deg,#047857,#34d399);
                         -webkit-background-clip:text; background-clip:text;
                         color:transparent; }
          .hero-catang { background:linear-gradient(120deg,#064e3b 0%,#059669 60%,#34d399 100%);
                         border-radius:18px; padding:30px 34px; color:#ffffff;
                         margin-bottom:18px; }
          .hero-catang h1 { font-size:2.6rem; font-weight:900; letter-spacing:.24em;
                            margin:0; color:#ffffff; }
          .hero-catang p { font-size:1rem; opacity:.93; margin:6px 0 0; }
          .hero-chip { display:inline-block; background:rgba(255,255,255,.16);
                       border:1px solid rgba(255,255,255,.4); border-radius:999px;
                       padding:4px 12px; font-size:.78rem; margin:12px 8px 0 0; }
          /* ---- cadangan tombol hijau (kalau config.toml tidak ikut tersalin) ---- */
          .stButton > button[kind="primary"] {
              background-color:#059669; border-color:#059669; color:#ffffff; }
          .stButton > button[kind="primary"]:hover {
              background-color:#047857; border-color:#047857; color:#ffffff; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def html_kartu(isi):
    """Satu kartu metrik (label kecil di atas, nilai besar di bawah)."""
    warna = {"hijau": "pos", "merah": "neg", "biru": "net", "kuning": "amb"}.get(
        isi.get("warna", ""), "")
    sub = f"<div class='sub'>{escape(str(isi['sub']))}</div>" if isi.get("sub") else ""
    return (
        f"<div class='kartu'>"
        f"<div class='lbl'>{escape(str(isi['label']))}</div>"
        f"<div class='val {warna}'>{escape(str(isi['nilai']))}</div>"
        f"{sub}</div>"
    )


def baris_kartu(daftar_kartu, jumlah_kolom=None):
    """Render deretan kartu metrik dalam beberapa kolom."""
    if not daftar_kartu:
        return
    jumlah_kolom = jumlah_kolom or len(daftar_kartu)
    for mulai in range(0, len(daftar_kartu), jumlah_kolom):
        potongan = daftar_kartu[mulai:mulai + jumlah_kolom]
        kolom = st.columns(len(potongan))
        for satu_kolom, isi in zip(kolom, potongan):
            satu_kolom.markdown(html_kartu(isi), unsafe_allow_html=True)


def ringkas_bulan(tahun, nomor_bulan):
    """Kumpulkan seluruh catatan harian satu bulan menjadi list ringkasan."""
    awalan = f"{tahun}-{nomor_bulan:02d}-"
    hasil = []
    for kunci, isi in st.session_state["catatan"].items():
        if isinstance(kunci, str) and kunci.startswith(awalan):
            masuk = sum(int(p["nominal"]) for p in isi.get("pendapatan", []))
            keluar = sum(int(p["nominal"]) for p in isi.get("pengeluaran", []))
            hasil.append({
                "hari": int(kunci[-2:]),
                "keterangan": isi.get("keterangan", ""),
                "masuk": masuk,
                "keluar": keluar,
            })
    hasil.sort(key=lambda baris: baris["hari"])
    return hasil


# ---------------------------------------------------------------------------
# HALAMAN AWAL: MASUK / DAFTAR
# ---------------------------------------------------------------------------
def halaman_awal():
    st.markdown(
        """
        <div class='hero-catang'>
          <h1>CATANG</h1>
          <p>Catatan keuangan harian, rekap bulanan, dan statistik tahunan dalam satu aplikasi.</p>
          <span class='hero-chip'>Pencatatan harian 31 halaman</span>
          <span class='hero-chip'>Ringkasan 12 bulan</span>
          <span class='hero-chip'>Statistik satu tahun</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_masuk, tab_daftar = st.tabs(["Masuk", "Daftar"])

    # ------------------------- MASUK -------------------------
    with tab_masuk:
        st.markdown("### Masuk")
        st.caption("Sudah punya akun? Cukup ketik email yang kamu pakai saat mendaftar.")
        email = st.text_input("Email", key="login_email", placeholder="nama@email.com")
        if st.button("Masuk", key="btn_masuk", type="primary"):
            email_bersih = email.strip().lower()
            profil_semua = muat_json(FILE_PROFIL, dict)
            profil = profil_semua.get(email_bersih)
            if profil:
                masuk_akun(email_bersih, profil)
                set_flash(f"Selamat datang kembali, {profil['nama']}!")
                st.rerun()
            else:
                st.error("Email belum terdaftar. Silakan daftar lewat tab Daftar.")

    # ------------------------- DAFTAR -------------------------
    with tab_daftar:
        st.markdown("### Daftar")
        st.caption("Isi data berikut sekali saja. Semua data ini akan muncul di halaman Profilmu.")

        nama = st.text_input("Nama pengguna", key="reg_nama", placeholder="Nama lengkapmu")
        pekerjaan = st.text_input("Nama pekerjaan", key="reg_pekerjaan",
                                  placeholder="Contoh: Karyawan, Pelajar, Pedagang")
        status_gaji = st.radio("Apakah gajimu tetap setiap bulan?",
                               ["Gaji Tetap", "Gaji Tidak Tetap"],
                               key="reg_status", horizontal=True)

        # Opsi nominal gaji hanya muncul jika gaji tetap
        if status_gaji == "Gaji Tetap":
            st.number_input("Nominal gaji tetap per bulan (Rp)", min_value=0,
                            value=0, step=100000, key="reg_gaji", format="%d",
                            help="Kolom ini hanya muncul karena kamu memilih gaji tetap.")

        umur = st.number_input("Umur (tahun)", min_value=10, max_value=100,
                               value=17, key="reg_umur", format="%d")
        email_baru = st.text_input("Email", key="reg_email", placeholder="nama@email.com")

        if st.button("Daftar dan Masuk", key="btn_daftar", type="primary"):
            email_bersih = email_baru.strip().lower()
            profil_semua = muat_json(FILE_PROFIL, dict)
            kesalahan = []

            if not nama.strip():
                kesalahan.append("Nama pengguna wajib diisi.")
            if not pekerjaan.strip():
                kesalahan.append("Nama pekerjaan wajib diisi.")
            if status_gaji == "Gaji Tetap" and int(st.session_state.get("reg_gaji") or 0) <= 0:
                kesalahan.append("Nominal gaji tetap wajib diisi (lebih dari 0).")
            if not email_bersih:
                kesalahan.append("Email wajib diisi.")
            elif "@" not in email_bersih or "." not in email_bersih.split("@")[-1]:
                kesalahan.append("Format email tidak valid.")
            elif email_bersih in profil_semua:
                kesalahan.append("Email sudah terdaftar. Silakan lewat tab Masuk.")

            if kesalahan:
                st.error("\n".join(f"- {pesan}" for pesan in kesalahan))
            else:
                profil = {
                    "nama": nama.strip(),
                    "pekerjaan": pekerjaan.strip(),
                    "gaji_tetap": status_gaji == "Gaji Tetap",
                    "gaji": int(st.session_state.get("reg_gaji") or 0)
                            if status_gaji == "Gaji Tetap" else 0,
                    "umur": int(umur),
                    "email": email_bersih,
                    "dibuat": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
                profil_semua[email_bersih] = profil
                simpan_json(FILE_PROFIL, profil_semua)
                masuk_akun(email_bersih, profil)
                set_flash(f"Akun berhasil dibuat. Selamat datang, {profil['nama']}!")
                st.rerun()


# ---------------------------------------------------------------------------
# SIDEBAR NAVIGASI
# ---------------------------------------------------------------------------
def sidebar():
    with st.sidebar:
        st.markdown("<div class='logo-catang'>CATANG</div>", unsafe_allow_html=True)
        profil = st.session_state["profil"]
        st.markdown(f"**{escape(profil['nama'])}**  \n{escape(profil['email'])}")
        st.caption(f"{escape(profil['pekerjaan'])} · "
                   f"{'Gaji tetap' if profil['gaji_tetap'] else 'Gaji tidak tetap'}")
        st.divider()

        halaman = st.radio(
            "Menu Navigasi",
            ["Profil", "Pencatatan Harian", "Ringkasan Bulanan", "Ringkasan Tahunan"],
            key="nav",
        )

        st.divider()
        if st.button("Keluar", key="btn_keluar"):
            keluar()
        st.caption("Data tersimpan otomatis di folder data/")
        st.caption("Aplikasi Di buat oleh Dedi Tristandi Jaya")

    return halaman


# ---------------------------------------------------------------------------
# HALAMAN PROFIL
# ---------------------------------------------------------------------------
def halaman_profil():
    ss = st.session_state
    profil = ss["profil"]

    st.markdown(f"## Halo, {escape(profil['nama'])}!")
    st.caption("Berikut seluruh data yang kamu isi saat mendaftar. "
               "Gunakan menu di sidebar untuk berpindah halaman.")

    status = (f"Gaji Tetap - {rupiah(profil['gaji'])} / bulan"
              if profil["gaji_tetap"] else "Gaji Tidak Tetap")
    baris_kartu([
        {"label": "Nama Pengguna", "nilai": profil["nama"]},
        {"label": "Nama Pekerjaan", "nilai": profil["pekerjaan"]},
        {"label": "Status Gaji", "nilai": status,
         "warna": "hijau" if profil["gaji_tetap"] else "kuning",
         "sub": f"Nominal gaji: {rupiah(profil['gaji'])} / bulan"
                if profil["gaji_tetap"] else "Pemasukan bervariasi tiap bulan"},
    ], 3)
    baris_kartu([
        {"label": "Umur", "nilai": f"{profil['umur']} tahun"},
        {"label": "Email", "nilai": profil["email"]},
        {"label": "Bergabung Sejak", "nilai": tanggal_indo(profil.get("dibuat", ""))},
    ], 3)

    st.divider()
    st.markdown("### Ringkasan Cepat Seluruh Catatan")

    total_masuk = 0
    total_keluar = 0
    for isi in ss["catatan"].values():
        total_masuk += sum(int(p["nominal"]) for p in isi.get("pendapatan", []))
        total_keluar += sum(int(p["nominal"]) for p in isi.get("pengeluaran", []))
    saldo = total_masuk - total_keluar

    baris_kartu([
        {"label": "Total Pemasukan", "nilai": rupiah(total_masuk), "warna": "hijau"},
        {"label": "Total Pengeluaran", "nilai": rupiah(total_keluar), "warna": "merah"},
        {"label": "Saldo Bersih (Laba/Rugi)", "nilai": rupiah(saldo),
         "warna": "hijau" if saldo >= 0 else "merah"},
        {"label": "Hari Tercatat", "nilai": f"{len(ss['catatan'])} hari",
         "sub": "seluruh bulan dan tahun"},
    ], 4)

    if st.button("Mulai Mencatat Sekarang", type="primary"):
        ss["ingin_pindah"] = "Pencatatan Harian"
        st.rerun()


# ---------------------------------------------------------------------------
# HALAMAN 1: PENCATATAN HARIAN (31 halaman hari)
# ---------------------------------------------------------------------------
def halaman_hari(tahun, nomor_bulan, nomor_hari):
    """Satu halaman hari: pengeluaran, pendapatan, keterangan tanggal."""
    ss = st.session_state
    pengguna = ss["email"]
    kdate = f"{tahun}-{nomor_bulan:02d}-{nomor_hari:02d}"

    st.markdown(f"#### Hari ke-{nomor_hari}")
    jumlah_hari_bulan = calendar.monthrange(tahun, nomor_bulan)[1]
    if nomor_hari > jumlah_hari_bulan:
        st.info(f"Tanggal {nomor_hari} {NAMA_BULAN[nomor_bulan - 1]} {tahun} "
                f"tidak tersedia. Bulan ini hanya memiliki {jumlah_hari_bulan} hari.")
        return

    st.caption(f"{NAMA_HARI[datetime(tahun, nomor_bulan, nomor_hari).weekday()]}, "
               f"{nomor_hari} {NAMA_BULAN[nomor_bulan - 1]} {tahun}")

    catat = ss["catatan"].get(kdate)

    # Ringkasan kecil hari ini (jika sudah pernah disimpan)
    if catat:
        masuk = sum(int(p["nominal"]) for p in catat.get("pendapatan", []))
        keluar = sum(int(p["nominal"]) for p in catat.get("pengeluaran", []))
        baris_kartu([
            {"label": "Pemasukan hari ini", "nilai": rupiah(masuk), "warna": "hijau"},
            {"label": "Pengeluaran hari ini", "nilai": rupiah(keluar), "warna": "merah"},
            {"label": "Selisih hari ini", "nilai": rupiah(masuk - keluar),
             "warna": "hijau" if masuk - keluar >= 0 else "merah"},
        ], 3)
        if catat.get("keterangan"):
            st.caption(f"Keterangan: {escape(catat['keterangan'])}")

    # ---- inisialisasi baris dinamis (sekali per tanggal per sesi) ----
    if kdate not in ss["init_hari"]:
        n_exp = max(1, len(catat.get("pengeluaran", []))) if catat else 1
        n_inc = max(1, len(catat.get("pendapatan", []))) if catat else 1
        ss["baris"][kdate] = {
            "v": 0,  # versi kunci widget; dinaikkan saat hari dikosongkan
            "exp": {"ids": list(range(n_exp)), "next": n_exp},
            "inc": {"ids": list(range(n_inc)), "next": n_inc},
        }
        ss["init_hari"].add(kdate)

    info = ss["baris"][kdate]
    versi = info["v"]
    simpan_exp = catat.get("pengeluaran", []) if catat else []
    simpan_inc = catat.get("pendapatan", []) if catat else []

    # ---------------------- PENGELUARAN ----------------------
    st.markdown("**Pengurangan Kas (Pengeluaran)**")
    st.caption("Kolom kiri: hal / barang yang dibeli (penyebab kas berkurang). "
               "Kolom kanan: nominal. Tambah baris bila pengeluarannya lebih dari satu.")

    col_a, col_b = st.columns(2)
    if col_a.button("Tambah baris pengeluaran", key=f"tambah_exp|{kdate}"):
        info["exp"]["ids"].append(info["exp"]["next"])
        info["exp"]["next"] += 1
    if col_b.button("Hapus baris terakhir", key=f"kurang_exp|{kdate}",
                    disabled=len(info["exp"]["ids"]) <= 1):
        info["exp"]["ids"].pop()

    nilai_exp = []
    for posisi, rid in enumerate(info["exp"]["ids"]):
        k1, k2 = st.columns([3, 2])
        isi_awal = simpan_exp[posisi]["hal"] if posisi < len(simpan_exp) else ""
        nom_awal = int(simpan_exp[posisi]["nominal"]) if posisi < len(simpan_exp) else 0
        hal = k1.text_input(
            "Hal yang dibeli / penyebab pengeluaran",
            value=isi_awal,
            key=f"{pengguna}|{kdate}|{versi}|exp|{rid}|hal",
            placeholder="Contoh: belanja bulanan, bensin, ongkos ojek",
            label_visibility="collapsed")
        nominal = k2.number_input(
            "Nominal (Rp)", min_value=0, value=nom_awal, step=1000, format="%d",
            key=f"{pengguna}|{kdate}|{versi}|exp|{rid}|nom",
            label_visibility="collapsed")
        nilai_exp.append((hal, nominal))

    # ---------------------- PENDAPATAN ----------------------
    st.markdown("**Pendapatan**")
    st.caption("Kolom kiri: alasan / sumber masuknya uang. Kolom kanan: nominal. "
               "Tambah baris bila pendapatannya lebih dari satu jenis.")

    col_c, col_d = st.columns(2)
    if col_c.button("Tambah baris pendapatan", key=f"tambah_inc|{kdate}"):
        info["inc"]["ids"].append(info["inc"]["next"])
        info["inc"]["next"] += 1
    if col_d.button("Hapus baris terakhir", key=f"kurang_inc|{kdate}",
                    disabled=len(info["inc"]["ids"]) <= 1):
        info["inc"]["ids"].pop()

    nilai_inc = []
    for posisi, rid in enumerate(info["inc"]["ids"]):
        k1, k2 = st.columns([3, 2])
        isi_awal = simpan_inc[posisi]["alasan"] if posisi < len(simpan_inc) else ""
        nom_awal = int(simpan_inc[posisi]["nominal"]) if posisi < len(simpan_inc) else 0
        alasan = k1.text_input(
            "Alasan / sumber pendapatan",
            value=isi_awal,
            key=f"{pengguna}|{kdate}|{versi}|inc|{rid}|alasan",
            placeholder="Contoh: gaji, bonus, hasil jual barang",
            label_visibility="collapsed")
        nominal = k2.number_input(
            "Nominal (Rp)", min_value=0, value=nom_awal, step=1000, format="%d",
            key=f"{pengguna}|{kdate}|{versi}|inc|{rid}|nom",
            label_visibility="collapsed")
        nilai_inc.append((alasan, nominal))

    # ---------------------- KETERANGAN TANGGAL ----------------------
    keterangan = st.text_input(
        "Keterangan tanggal",
        value=(catat or {}).get("keterangan", ""),
        key=f"{pengguna}|{kdate}|{versi}|ket",
        placeholder="Contoh: gajian, tanggal muda, tanggal tua")

    # ---------------------- SIMPAN / KOSONGKAN ----------------------
    col_simpan, col_hapus = st.columns(2)
    if col_simpan.button("Simpan Catatan Hari Ini",
                         key=f"simpan|{kdate}", type="primary"):
        pengeluaran = [{"hal": (hal or "").strip() or "-", "nominal": int(nom)}
                       for hal, nom in nilai_exp if int(nom) > 0]
        pendapatan = [{"alasan": (alasan or "").strip() or "-", "nominal": int(nom)}
                      for alasan, nom in nilai_inc if int(nom) > 0]
        ket = (keterangan or "").strip()
        if pengeluaran or pendapatan or ket:
            ss["catatan"][kdate] = {
                "keterangan": ket,
                "pengeluaran": pengeluaran,
                "pendapatan": pendapatan,
            }
            set_flash(f"Catatan hari ke-{nomor_hari} "
                      f"{NAMA_BULAN[nomor_bulan - 1]} {tahun} tersimpan.")
        else:
            ss["catatan"].pop(kdate, None)
            set_flash("Semua kolom kosong, tidak ada data yang disimpan.")
        simpan_json(path_catatan(pengguna), ss["catatan"])
        st.rerun()

    if col_hapus.button("Hapus Catatan Hari Ini", key=f"kosongkan|{kdate}",
                        disabled=not catat):
        ss["catatan"].pop(kdate, None)
        simpan_json(path_catatan(pengguna), ss["catatan"])
        # Versi dinaikkan supaya semua kolom tampil kosong kembali
        info["v"] += 1
        info["exp"] = {"ids": [0], "next": 1}
        info["inc"] = {"ids": [0], "next": 1}
        set_flash(f"Catatan hari ke-{nomor_hari} "
                  f"{NAMA_BULAN[nomor_bulan - 1]} {tahun} dihapus.")
        st.rerun()


def halaman_harian():
    st.markdown("## Pencatatan Harian")
    st.caption("Pilih bulan dan tahun, lalu klik nomor hari di bawah untuk membuka "
               "halaman hari tersebut (sistem slide). Setiap halaman bisa diisi "
               "lebih dari satu pengeluaran dan lebih dari satu pendapatan.")

    sekarang = datetime.now()
    daftar_tahun = list(range(sekarang.year - 3, sekarang.year + 5))

    kol_tahun, kol_bulan, _ = st.columns([1, 1, 3])
    tahun = kol_tahun.selectbox("Tahun", daftar_tahun, index=3, key="tahun_harian")
    nomor_bulan = kol_bulan.selectbox(
        "Bulan", list(range(12)), index=sekarang.month - 1,
        format_func=lambda i: NAMA_BULAN[i], key="bulan_harian") + 1

    # Ringkasan bulan yang sedang dipilih
    hari_data = ringkas_bulan(tahun, nomor_bulan)
    total_masuk = sum(baris["masuk"] for baris in hari_data)
    total_keluar = sum(baris["keluar"] for baris in hari_data)
    baris_kartu([
        {"label": f"Pemasukan {NAMA_BULAN[nomor_bulan - 1]} {tahun}",
         "nilai": rupiah(total_masuk), "warna": "hijau"},
        {"label": f"Pengeluaran {NAMA_BULAN[nomor_bulan - 1]} {tahun}",
         "nilai": rupiah(total_keluar), "warna": "merah"},
        {"label": "Laba / Rugi Bulan Ini", "nilai": rupiah(total_masuk - total_keluar),
         "warna": "hijau" if total_masuk - total_keluar >= 0 else "merah",
         "sub": f"{len(hari_data)} hari sudah tercatat"},
    ], 3)

    st.markdown(f"**Halaman hari - {NAMA_BULAN[nomor_bulan - 1]} {tahun}** "
               f"(31 halaman, klik nomor untuk pindah hari)")
    tab_hari = st.tabs([str(h) for h in range(1, 32)])
    for nomor_hari, tab in zip(range(1, 32), tab_hari):
        with tab:
            halaman_hari(tahun, nomor_bulan, nomor_hari)


# ---------------------------------------------------------------------------
# HALAMAN 2: RINGKASAN BULANAN (12 halaman bulan)
# ---------------------------------------------------------------------------
def konten_bulanan(tahun, nomor_bulan):
    ss = st.session_state
    hari_data = ringkas_bulan(tahun, nomor_bulan)

    if not hari_data:
        st.info(f"Belum ada catatan pada {NAMA_BULAN[nomor_bulan - 1]} {tahun}. "
                f"Isi dulu di menu Pencatatan Harian.")
        return

    total_masuk = sum(baris["masuk"] for baris in hari_data)
    total_keluar = sum(baris["keluar"] for baris in hari_data)
    laba = total_masuk - total_keluar

    baris_kartu([
        {"label": "Total Pemasukan", "nilai": rupiah(total_masuk), "warna": "hijau"},
        {"label": "Total Pengeluaran", "nilai": rupiah(total_keluar), "warna": "merah"},
        {"label": "Laba / Rugi", "nilai": rupiah(laba),
         "warna": "hijau" if laba >= 0 else "merah"},
        {"label": "Hari Tercatat", "nilai": f"{len(hari_data)} hari",
         "sub": f"{NAMA_BULAN[nomor_bulan - 1]} {tahun}"},
    ], 4)

    profil = ss["profil"]
    if profil.get("gaji_tetap"):
        st.caption(f"Referensi gaji tetap bulanan: {rupiah(profil['gaji'])} "
                   f"(tidak otomatis dihitung sebagai pendapatan).")

    st.markdown("**Grafik pemasukan vs pengeluaran per hari**")
    df_grafik = pd.DataFrame({
        "Hari": [str(baris["hari"]) for baris in hari_data],
        "Pemasukan": [baris["masuk"] for baris in hari_data],
        "Pengeluaran": [baris["keluar"] for baris in hari_data],
    })
    st.bar_chart(df_grafik.set_index("Hari"))

    st.markdown("**Rincian harian**")
    df_harian = pd.DataFrame([{
        "Hari": baris["hari"],
        "Keterangan": baris["keterangan"] or "-",
        "Pemasukan": rupiah(baris["masuk"]),
        "Pengeluaran": rupiah(baris["keluar"]),
        "Laba / Rugi": rupiah(baris["masuk"] - baris["keluar"]),
    } for baris in hari_data])
    st.dataframe(df_harian, hide_index=True)

    # Rincian seluruh transaksi bulan ini
    awalan = f"{tahun}-{nomor_bulan:02d}-"
    rincian_keluar, rincian_masuk = [], []
    for kunci, isi in ss["catatan"].items():
        if isinstance(kunci, str) and kunci.startswith(awalan):
            hari_ke = int(kunci[-2:])
            for p in isi.get("pengeluaran", []):
                rincian_keluar.append({"Hari": hari_ke, "Hal yang Dibeli": p["hal"],
                                       "Nominal": rupiah(p["nominal"])})
            for p in isi.get("pendapatan", []):
                rincian_masuk.append({"Hari": hari_ke, "Sumber / Alasan": p["alasan"],
                                      "Nominal": rupiah(p["nominal"])})

    with st.expander(f"Rincian pengeluaran ({len(rincian_keluar)} transaksi)"):
        if rincian_keluar:
            st.dataframe(pd.DataFrame(rincian_keluar), hide_index=True)
        else:
            st.write("Tidak ada transaksi pengeluaran bulan ini.")
    with st.expander(f"Rincian pendapatan ({len(rincian_masuk)} transaksi)"):
        if rincian_masuk:
            st.dataframe(pd.DataFrame(rincian_masuk), hide_index=True)
        else:
            st.write("Tidak ada transaksi pendapatan bulan ini.")


def halaman_bulanan():
    st.markdown("## Ringkasan Bulanan")
    st.caption("Seluruh catatan harian dikelompokkan menjadi ringkasan pemasukan "
               "dan pengeluaran per bulan (12 halaman bulan).")

    sekarang = datetime.now()
    daftar_tahun = list(range(sekarang.year - 3, sekarang.year + 5))
    tahun = st.selectbox("Tahun", daftar_tahun, index=3, key="tahun_bulanan")

    tab_bulan = st.tabs(NAMA_BULAN_SINGKAT)
    for indeks, tab in enumerate(tab_bulan):
        with tab:
            konten_bulanan(tahun, indeks + 1)


# ---------------------------------------------------------------------------
# HALAMAN 3: RINGKASAN TAHUNAN (STATISTIK)
# ---------------------------------------------------------------------------
def halaman_tahunan():
    ss = st.session_state
    st.markdown("## Ringkasan Keuangan Tahunan")
    st.caption("Performa keuangan, total pengurangan (pengeluaran), dan laba rugi "
               "selama satu tahun dalam bentuk statistik.")

    sekarang = datetime.now()
    daftar_tahun = list(range(sekarang.year - 3, sekarang.year + 5))
    tahun = st.selectbox("Tahun", daftar_tahun, index=3, key="tahun_tahunan")

    # ---- agregasi 12 bulan ----
    baris_bulan = []
    for nomor_bulan in range(1, 13):
        hari_data = ringkas_bulan(tahun, nomor_bulan)
        masuk = sum(baris["masuk"] for baris in hari_data)
        keluar = sum(baris["keluar"] for baris in hari_data)
        baris_bulan.append({
            "nomor": nomor_bulan,
            "masuk": masuk,
            "keluar": keluar,
            "laba": masuk - keluar,
            "hari": len(hari_data),
        })

    total_masuk = sum(b["masuk"] for b in baris_bulan)
    total_keluar = sum(b["keluar"] for b in baris_bulan)
    laba = total_masuk - total_keluar
    hari_tercatat = sum(b["hari"] for b in baris_bulan)

    if total_masuk == 0 and total_keluar == 0:
        st.info(f"Belum ada catatan apa pun pada tahun {tahun}. "
                f"Isi dulu di menu Pencatatan Harian.")
        return

    # ---- kartu statistik utama ----
    baris_kartu([
        {"label": "Total Pemasukan Setahun", "nilai": rupiah(total_masuk), "warna": "hijau"},
        {"label": "Total Pengeluaran Setahun", "nilai": rupiah(total_keluar), "warna": "merah"},
        {"label": "Laba / Rugi Bersih", "nilai": rupiah(laba),
         "warna": "hijau" if laba >= 0 else "merah",
         "sub": f"rata-rata {rupiah(laba / 12)} / bulan"},
        {"label": "Rata-rata Pengeluaran / Bulan", "nilai": rupiah(total_keluar / 12),
         "warna": "biru", "sub": f"{hari_tercatat} hari tercatat"},
    ], 4)

    # ---- performa keuangan ----
    st.markdown("### Performa Keuangan")
    if total_masuk > 0:
        rasio = laba / total_masuk
        if rasio < 0:
            status, warna, deskripsi = ("Merugi", "merah",
                "Pengeluaran lebih besar dari pemasukan. Perlu menekan pengeluaran.")
        elif rasio < 0.10:
            status, warna, deskripsi = ("Waspada", "kuning",
                "Sisa uang sangat tipis. Hati-hati dalam membelanjakan uang.")
        elif rasio < 0.20:
            status, warna, deskripsi = ("Cukup", "biru",
                "Ada sisa uang, tapi masih belum optimal.")
        elif rasio < 0.30:
            status, warna, deskripsi = ("Sehat", "hijau",
                "Keuangan stabil, tabungan mulai terbentuk.")
        else:
            status, warna, deskripsi = ("Sangat Sehat", "hijau",
                "Tabungan tumbuh cepat. Pertahankan!")
        st.progress(min(max(rasio, 0.0), 1.0),
                    text=f"Rasio tabungan: {rasio * 100:.1f}% dari total pemasukan")
        baris_kartu([
            {"label": "Status Performa", "nilai": status, "warna": warna, "sub": deskripsi},
            {"label": "Pemasukan vs Pengeluaran",
             "nilai": f"{rupiah(total_masuk)} vs {rupiah(total_keluar)}",
             "sub": f"selisih {rupiah(laba)}"},
        ], 2)
    else:
        st.warning("Tidak ada pemasukan yang tercatat tahun ini, "
                   "performa belum bisa dinilai.")

    df_bulan = pd.DataFrame([{
        "Bulan": NAMA_BULAN_SINGKAT[b["nomor"] - 1],
        "Pemasukan": b["masuk"],
        "Pengeluaran": b["keluar"],
        "Laba": b["laba"],
    } for b in baris_bulan]).set_index("Bulan")

    st.markdown("### Statistik Bulanan")
    st.markdown("**Tren pemasukan vs pengeluaran per bulan**")
    st.line_chart(df_bulan[["Pemasukan", "Pengeluaran"]])

    st.markdown("**Laba / rugi per bulan**")
    st.bar_chart(df_bulan[["Laba"]])

    # ---- top pengeluaran setahun ----
    awalan = f"{tahun}-"
    agregat = {}
    for kunci, isi in ss["catatan"].items():
        if isinstance(kunci, str) and kunci.startswith(awalan):
            for p in isi.get("pengeluaran", []):
                nama_item = p["hal"].strip()
                agregat[nama_item] = agregat.get(nama_item, 0) + int(p["nominal"])
    if agregat:
        top = sorted(agregat.items(), key=lambda x: x[1], reverse=True)[:10]
        st.markdown("**Top 10 pengeluaran terbesar setahun**")
        df_top = pd.DataFrame({"Nominal": [nilai for _, nilai in top]},
                              index=[nama for nama, _ in top])
        st.bar_chart(df_top, horizontal=True)

    # ---- tabel ringkas bulanan ----
    st.markdown("### Tabel Ringkas 12 Bulan")
    df_tabel = pd.DataFrame([{
        "Bulan": NAMA_BULAN[b["nomor"] - 1],
        "Pemasukan": rupiah(b["masuk"]),
        "Pengeluaran": rupiah(b["keluar"]),
        "Laba / Rugi": rupiah(b["laba"]),
        "Hari Tercatat": b["hari"],
        "Status": ("Untung" if b["laba"] > 0 else "Rugi" if b["laba"] < 0
                   else "Seimbang" if (b["masuk"] or b["keluar"]) else "Tidak ada catatan"),
    } for b in baris_bulan])
    st.dataframe(df_tabel, hide_index=True)

    # ---- sorotan ----
    terbaik = max(baris_bulan, key=lambda b: b["laba"])
    boros = max(baris_bulan, key=lambda b: b["keluar"])
    kartu_sorotan = []
    if terbaik["laba"] > 0:
        kartu_sorotan.append({
            "label": "Bulan Terbaik (Laba Tertinggi)",
            "nilai": NAMA_BULAN[terbaik["nomor"] - 1],
            "warna": "hijau", "sub": f"laba {rupiah(terbaik['laba'])}"})
    if boros["keluar"] > 0:
        kartu_sorotan.append({
            "label": "Pengeluaran Terbesar",
            "nilai": NAMA_BULAN[boros["nomor"] - 1],
            "warna": "kuning", "sub": f"total {rupiah(boros['keluar'])}"})
    if kartu_sorotan:
        st.markdown("### Sorotan Tahun Ini")
        baris_kartu(kartu_sorotan, len(kartu_sorotan))


# ---------------------------------------------------------------------------
# ALUR UTAMA
# ---------------------------------------------------------------------------
def main():
    init_state()
    ss = st.session_state

    # Pindah halaman lewat tombol (disetel sebelum widget radio dibuat -> aman)
    if ss.get("ingin_pindah"):
        ss["nav"] = ss.pop("ingin_pindah")

    tampilkan_css()

    if not ss["logged_in"]:
        halaman_awal()
        return

    halaman = sidebar()
    tampilkan_flash()

    if halaman == "Profil":
        halaman_profil()
    elif halaman == "Pencatatan Harian":
        halaman_harian()
    elif halaman == "Ringkasan Bulanan":
        halaman_bulanan()
    else:
        halaman_tahunan()


main()
