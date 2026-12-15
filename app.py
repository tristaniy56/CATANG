import streamlit as st


st.set_page_config(
    page_title = "Catang",
    page_icon = "📍"
)

with st.sidebar:
    st.title("Catang, Catatan Keuangan")
    pilihan = st.selectbox("Menu", ["Daftar Pengisian","Profil Pribadi", "Catatan Harian", "Catatan Bulanan"])
    st.caption("Anda bisa mencatat keuangan Anda perbulan dengan Catang")

match pilihan:
    case "Daftar Pengisian":
        st.title("Perlu Login")

        Name = st.text_input("Nama Anda")
        umur = st.date_input("Tanggal Lahir")
        namaus = st.text_input ("Pekerjaan")
        pendapatan = st.number_input("Pendapatan Perhari",0)
    case "Profil Pribadi":
        st.title("PROFIL PRIBADI")
    case "Catatan Harian":
        pass
    case "Catatan Bulanan":
        pass
    case _ :
        st.error("Terjadi Kesalahan")