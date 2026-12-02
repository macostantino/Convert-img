"""convert-img · by margarita.dev
Convertidor de imágenes en Streamlit: HEIC to JPG y PNG to CMYK.
Ejecutar:  streamlit run app.py
"""
from __future__ import annotations

import io
import os
import time
import zipfile
from datetime import datetime
from pathlib import Path

import streamlit as st

import converters as cv
import licensing as lic

ROOT = Path(__file__).parent
FAVICON = ROOT / "assets" / "favicon.png"
LOGO = ROOT / "assets" / "logo.png"
ICONS = {"heic": ":material/image:", "png": ":material/palette:", "jpg": ":material/photo_camera:", "jpgk": ":material/contrast:", "verify": ":material/fact_check:",
         "wm": ":material/branding_watermark:"}
TICS = ("220", "200", "180")        # perfiles WAN-IFRA; el primero (220) es el recomendado
# Tope de MB por lote según el modo (pensado para ~16 GB de RAM), al 80% de lo calculado:
#   marca de agua / HEIC: 1000 MB -> 800 MB.  CMYK: cada TIFF pesa ~40 MB por foto de 12 MP, 300 MB -> 240 MB.
MAX_MB_DEFAULT = int(os.getenv("CONVERT_IMG_MAX_MB", "800"))
MAX_MB_CMYK = int(os.getenv("CONVERT_IMG_MAX_MB_CMYK", "240"))
WARN_RATIO = 0.8                    # aviso al llegar al 80% del tope
MAX_ROWS_WITH_BUTTON = 100          # filas con botón de descarga individual

st.set_page_config(page_title="convert-img · by margarita.dev", page_icon=str(FAVICON), layout="wide",
                   initial_sidebar_state="collapsed")

# ------------------------------------------------------------------ estilos
st.markdown(
    """
<style>
:root{--navy:#0f2b46;--teal:#1f9bb0;--green:#1e8a4c;--mu:#64748b;--bd:#e2e8f0;
      --grad:linear-gradient(135deg,#1f9bb0 0%,#1e8a4c 100%)}
.stApp{background:radial-gradient(900px 300px at 85% -60px,rgba(31,155,176,.12),transparent),
       radial-gradient(700px 260px at 0% -40px,rgba(30,138,76,.08),transparent),#f3f6f9}
header[data-testid="stHeader"]{background:transparent}
#MainMenu,footer{visibility:hidden}
.block-container{max-width:980px;padding-top:1.4rem;padding-bottom:2rem}
h1,h2,h3{color:var(--navy);letter-spacing:-.02em}
.hero h1{font-size:3rem;line-height:1.15;margin:.2rem 0 .3rem;padding:0}
.hero h1 span{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero .ver{font-size:.72rem;color:var(--mu);margin:-.15rem 0 .5rem;letter-spacing:.04em}
.hero h2{font-size:1.35rem;margin:.1rem 0 .25rem;padding:0}
.hero h2 span{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero p{color:var(--mu);margin:0 0 1.1rem;max-width:660px}
/* tarjetas */
div[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border-radius:16px;border-color:var(--bd);
  box-shadow:0 1px 2px rgba(15,43,70,.05),0 8px 24px -12px rgba(15,43,70,.12)}
/* botones de modo */
[class*="st-key-mode_"] button{height:auto;min-height:74px;padding:14px 18px;border-radius:16px;
  justify-content:flex-start;text-align:left;white-space:normal;border:2px solid var(--bd);background:#fff;color:var(--navy);
  box-shadow:0 1px 2px rgba(15,43,70,.05),0 8px 24px -14px rgba(15,43,70,.12)}
[class*="st-key-mode_"] button:hover{border-color:var(--teal);color:var(--navy)}
[class*="st-key-mode_"] button p{font-size:.86rem;color:var(--mu);margin:0;line-height:1.35}
[class*="st-key-mode_"] button p strong{font-size:1.12rem;color:var(--navy)}
[class*="st-key-mode_"] button[kind="primary"]{border:2px solid transparent;
  background:linear-gradient(#fff,#fff) padding-box,var(--grad) border-box;color:var(--navy);
  box-shadow:0 10px 26px -14px rgba(30,138,76,.55)}
/* botones primarios (acciones) */
.st-key-go button,.st-key-dl_zip button,.st-key-dlg_ok button{background:var(--grad);border:0;color:#fff;font-weight:700;
  border-radius:12px;padding:.65rem 1.4rem;box-shadow:0 8px 20px -8px rgba(30,138,76,.6)}
.st-key-go button:hover,.st-key-dl_zip button:hover,.st-key-dlg_ok button:hover{filter:brightness(1.06);color:#fff;border:0}
.st-key-go button:disabled{background:#d5dde6;color:#7b8794;box-shadow:none;opacity:1}
.st-key-go button:disabled p{color:#7b8794}
.st-key-go button p,.st-key-dl_zip button p{font-size:1.02rem}
/* uploader */
section[data-testid="stFileUploaderDropzone"]{border:2px dashed #b9c6d3;border-radius:14px;background:#fbfcfd}
section[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--teal)}
/* medidor de licencia */
.lic{display:flex;align-items:center;gap:12px;padding:12px 14px;border:1px solid var(--bd);border-radius:12px;background:#fbfcfd;font-size:.9rem;color:var(--mu)}
.lic .t{flex:1;min-width:0}.lic b{color:var(--navy)}
.lic .mt{height:6px;background:#e9eef3;border-radius:999px;overflow:hidden;margin-top:6px}
.lic .mt div{height:100%;background:var(--grad);border-radius:999px}
.lic.warn .mt div{background:#d97706}.lic.full{border-color:#fecaca;background:#fef2f2}.lic.full .mt div{background:#dc2626}
.tag{font-size:.72rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:3px 9px;border-radius:999px;background:#e8f6f8;color:#127184;white-space:nowrap}
.lic.full .tag{background:#fee2e2;color:#dc2626}
/* tiles */
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:.6rem 0 .2rem}
.tile{border:1px solid var(--bd);border-radius:12px;padding:10px 14px;background:#fbfcfd}
.tile span{display:block;font-size:.72rem;color:var(--mu);text-transform:uppercase;letter-spacing:.05em}
.tile b{font-size:1.5rem;color:var(--navy)}.tile.ok b{color:#16a34a}.tile.er b{color:#dc2626}
/* resultados */
.row-res{display:flex;align-items:center;gap:10px;font-size:.88rem;padding:.2rem 0}
.st-ic{width:20px;height:20px;border-radius:50%;display:inline-grid;place-items:center;color:#fff;font-size:.72rem;font-weight:700;flex:none}
.st-ic.ok{background:#16a34a}.st-ic.er{background:#dc2626}
.row-res .n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--navy)}
.row-res .m{color:var(--mu);font-size:.8rem;white-space:nowrap}
.vr{border:2px solid #16a34a;background:#f0fdf4;border-radius:12px;padding:10px 14px;margin:.3rem 0}
.vr.bad{border-color:#dc2626;background:#fef2f2}
.vr .h{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:.9rem;color:var(--navy)}
.vr .h .n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vr .v{font-weight:800;color:#15803d}.vr.bad .v{color:#dc2626}
.vr table{width:100%;border-collapse:collapse;margin-top:8px;font-size:.84rem}
.vr th{color:var(--mu);font-weight:600;text-align:right;padding:2px 6px}.vr th:first-child,.vr td:first-child{text-align:left}
.vr td{text-align:right;padding:2px 6px;color:var(--navy)}
.vr td.z{color:#15803d}.vr.bad td.nz{color:#dc2626;font-weight:700}
.note{color:var(--mu);font-size:.84rem}
.foot{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;color:var(--mu);font-size:.82rem;
  border-top:1px solid var(--bd);margin-top:1.6rem;padding-top:.9rem}
.foot strong{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
</style>
""",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ idiomas
LANGS = {"es": "🇪🇸 Español", "en": "🇬🇧 English"}
TEXTS = {
    "es": {
        "heic_label": "HEIC a JPG", "heic_sub": "Fotos de iPhone a JPEG estándar",
        "png_label": "PNG a CMYK", "png_sub": "TIFF CMYK para papel de diario",
        "jpg_label": "JPG a CMYK", "jpg_sub": "TIFF CMYK para papel de diario",
        "jpgk_label": "JPG a full negro CMYK", "jpgk_sub": "JPG CMYK solo tinta K",
        "k_fmt": "Formato de salida", "k_fmtjpg": "JPG (por defecto)", "k_fmttiff": "TIFF (sin pérdida)",
        "k_tone": "Tonos", "k_gray": "Con grises", "k_bw": "Blanco o negro estricto",
        "k_dpi": "Resolución", "k_dpi200": "200 dpi (por defecto)", "k_dpi150": "150 dpi", "k_dpi300": "300 dpi",
        "verify_label": "Verificar full negro CMYK", "verify_sub": "Revisa que solo haya tinta K",
        "wm_label": "Marca de agua", "wm_sub": "Agrega tu logo a las fotos",
        "wm_title": "<span>Marca de agua</span> en tus fotos",
        "wm_lead": "Sube tus fotos (JPG, PNG o HEIC), pulsa <b>Convertir</b> y descarga cada una con la marca de agua aplicada.",
        "wm_upload": "Sube la marca de agua (PNG con transparencia)",
        "wm_pos": "Posición", "wm_size": "Tamaño (% del ancho)", "wm_op": "Opacidad",
        "pos_br": "Abajo derecha", "pos_bl": "Abajo izquierda", "pos_tr": "Arriba derecha", "pos_tl": "Arriba izquierda",
        "pos_center": "Centro",
        "wm_author": "Autor (metadatos)", "wm_copy": "Copyright (metadatos)",
        "wm_meta_help": "Se guardan en el EXIF de cada foto (Artist y Copyright), como texto simple: © pasa a (c) y se quitan los acentos. Es un respaldo invisible: se puede borrar, a diferencia de la marca visible.",
        "wm_note": "Las fotos PNG salen en PNG y las JPG/HEIC en JPG. Se respeta la orientación de cada foto.",
        "profile": "Perfil de conversión", "tic220": "WAN-IFRA TIC 220 (recomendado)", "tic200": "WAN-IFRA TIC 200",
        "tic180": "WAN-IFRA TIC 180",
        "heic_title": "<span>HEIC a JPG</span>", "png_title": "<span>PNG a CMYK</span>",
        "jpg_title": "<span>JPG a CMYK</span>",
        "jpgk_title": "<span>JPG a full negro CMYK</span>",
        "verify_title": "<span>Verificar full negro CMYK</span>",
        "verify_lead": "Sube un archivo CMYK (TIFF o JPG), pulsa <b>Verificar</b> y te indico si es full negro (solo tinta K) o, si no, qué valores tiene cada color.",
        "verify_note": "Es <b>full negro</b> cuando el archivo es CMYK y <b>C, M e Y valen 0</b> en todos los píxeles. En rojo se muestran los valores de cada canal (mínimo, máximo, promedio y % de píxeles con tinta). "
                       "Un JPG CMYK puede traer trazas de C/M/Y por la compresión; el TIFF no. Verificar no consume conversiones.",
        "verify_btn": "Verificar", "verifying": "Verificando {name}{eta}  ·  {pct}%  ·  {i} / {n}",
        "verify_done": "Verificación completa!", "verified_n": "Full negro", "failed_n": "No cumplen",
        "v_ok": "VERIFICADO FULL NEGRO", "v_bad": "NO ES FULL NEGRO", "v_notcmyk": "NO ES FULL NEGRO · el archivo no es CMYK (modo {mode})",
        "v_ch": "Canal", "v_min": "Mín", "v_max": "Máx", "v_mean": "Promedio", "v_ink": "Píxeles con tinta",
        "v_names": {"C": "C · Cian", "M": "M · Magenta", "Y": "Y · Amarillo", "K": "K · Negro"},
        "jpgk_lead": "Sube tus imágenes JPG, pulsa <b>Convertir</b> y descarga archivos TIFF CMYK que usan solo tinta negra (K). Todo se ejecuta en esta sesión de la app.",
        "jpgk_note": "La salida es un <b>CMYK</b> (JPG por defecto, o TIFF sin pérdida) en el que <b>C, M e Y valen 0</b> en todos los píxeles: la imagen pasa a escala de grises y todo el tono va al canal K, sin desregistro de planchas. "
                     "Elige <b>con grises</b> (conserva los tonos intermedios) o <b>blanco o negro estricto</b> (cada píxel es papel o K 100%). "
                     "No hace falta elegir tipo de papel (con solo tinta K el TIC no influye). El DPI solo se marca en el archivo: el tamaño en píxeles y la proporción de la foto no cambian.",
        "heic_lead": "Sube tus fotos HEIC, pulsa <b>Convertir</b> y descarga los JPG terminados. Todo se ejecuta en esta sesión de la app.",
        "png_lead": "Sube tus imágenes PNG, pulsa <b>Convertir</b> y descarga archivos TIFF CMYK listos para imprimir. Todo se ejecuta en esta sesión de la app.",
        "jpg_lead": "Sube tus imágenes JPG, pulsa <b>Convertir</b> y descarga archivos TIFF CMYK listos para imprimir. Todo se ejecuta en esta sesión de la app.",
        "step1": "1 · Sube tus archivos", "step2": "2 · Convierte", "step3": "3 · Descarga",
        "uploader": "Selecciona o arrastra tus archivos {noun}",
        "quality": "Calidad del JPG",
        "png_note": "La salida es un <b>TIFF CMYK</b> sin pérdida (8 bits por canal, compresión Deflate), convertido con el perfil ICC "
                    "<b>WAN-IFRA para papel de diario (ISO 12647-3), TIC {tic}%</b>, que queda incrustado en el archivo. "
                    "El negro puro sale solo con tinta K. Las zonas transparentes se aplanan sobre blanco y se conservan los DPI de la imagen (300 si no trae).",
        "black": "Umbral de negro puro",
        "black_help": "Los píxeles así de oscuros (o más) pasan a negro puro: K 100%, sin C, M ni Y. Con 0% solo el negro exacto (RGB 0,0,0) pasa a negro puro.",
        "only_n": "Solo se convertirán **{left}** de {n} archivos (límite de la versión gratuita).",
        "convert": "Convertir",
        "no_files": "Aún no has subido archivos {noun}.",
        "batch_max": "**Máximo por lote en este modo: {max} MB** en total (cada archivo hasta 200 MB).",
        "batch_max_cmyk": "**Máximo por lote en este modo: {max} MB** en total (cada archivo hasta 200 MB). "
                          "En CMYK cada foto genera un TIFF mucho más pesado que el original (unos 40 MB por foto de 12 MP), por eso el tope es menor.",
        "batch_size": "Lote: {n} archivo{s} · {mb} de {max} MB",
        "batch_warn": "Estás cerca del tope del lote ({mb} de {max} MB). Si la app se pone lenta, convierte en tandas más chicas.",
        "batch_over": "El lote pesa {mb} MB y el máximo es {max} MB. Quita archivos o conviértelos en varias tandas para poder continuar.",
        "limit_caption": "Límite alcanzado. Pásate a la versión PRO.",
        "idle": "En espera", "left": "faltan ~{eta}", "converting": "Convirtiendo {name}{eta}  ·  {pct}%  ·  {i} / {n}",
        "stopped": "Detenido: límite de la versión gratuita alcanzado", "done": "¡Conversión completa!",
        "converted": "Convertidos", "errors": "Errores", "time": "Tiempo",
        "dl_all": "Descargar todo ({n} archivo{s}, .zip)", "dl": "Descargar",
        "saved": "Los archivos se guardan en la carpeta <b>Descargas</b> del equipo donde corre tu navegador.",
        "clear": "Limpiar y empezar de nuevo",
        "free": "Versión gratuita", "used": "Conversiones usadas", "upgrade": "Pásate a la versión PRO",
        "dlg_title": "Límite alcanzado · PRO",
        "dlg_body": "Alcanzaste el límite de **{limit} conversiones** de la versión gratuita. "
                    "Pásate a la **versión PRO** para seguir convirtiendo sin límites.",
        "get_pro": "Obtener la versión PRO", "got_it": "Entendido",
    },
    "en": {
        "heic_label": "HEIC to JPG", "heic_sub": "iPhone photos to standard JPEG",
        "png_label": "PNG to CMYK", "png_sub": "CMYK TIFF for newsprint",
        "jpg_label": "JPG to CMYK", "jpg_sub": "CMYK TIFF for newsprint",
        "jpgk_label": "JPG to full black CMYK", "jpgk_sub": "K-only CMYK JPG",
        "k_fmt": "Output format", "k_fmtjpg": "JPG (default)", "k_fmttiff": "TIFF (lossless)",
        "k_tone": "Tones", "k_gray": "With grays", "k_bw": "Strict black or white",
        "k_dpi": "Resolution", "k_dpi200": "200 dpi (default)", "k_dpi150": "150 dpi", "k_dpi300": "300 dpi",
        "verify_label": "Verify full black CMYK", "verify_sub": "Check that only K ink is used",
        "wm_label": "Watermark", "wm_sub": "Add your logo to photos",
        "wm_title": "<span>Watermark</span> your photos",
        "wm_lead": "Upload your photos (JPG, PNG or HEIC), press <b>Convert</b> and download each one with the watermark applied.",
        "wm_upload": "Sube la marca de agua (PNG con transparencia)",
        "wm_pos": "Position", "wm_size": "Size (% of width)", "wm_op": "Opacity",
        "pos_br": "Bottom right", "pos_bl": "Bottom left", "pos_tr": "Top right", "pos_tl": "Top left",
        "pos_center": "Center",
        "wm_author": "Author (metadata)", "wm_copy": "Copyright (metadata)",
        "wm_meta_help": "Saved in each photo's EXIF (Artist and Copyright) as plain text: © becomes (c), accents are dropped. An invisible backup: unlike the visible watermark, it can be stripped.",
        "wm_note": "PNG photos are saved as PNG and JPG/HEIC as JPG. Each photo's orientation is respected.",
        "profile": "Conversion profile", "tic220": "WAN-IFRA TIC 220 (recommended)", "tic200": "WAN-IFRA TIC 200",
        "tic180": "WAN-IFRA TIC 180",
        "heic_title": "<span>HEIC to JPG</span>", "png_title": "<span>PNG to CMYK</span>",
        "jpg_title": "<span>JPG to CMYK</span>",
        "jpgk_title": "<span>JPG to full black CMYK</span>",
        "verify_title": "<span>Verify full black CMYK</span>",
        "verify_lead": "Upload a CMYK file (TIFF or JPG), press <b>Verify</b> and I will tell you whether it is full black (K ink only) or, if not, the value of each color.",
        "verify_note": "A file is <b>full black</b> when it is CMYK and <b>C, M and Y are 0</b> in every pixel. In red you get each channel's values (min, max, mean and % of inked pixels). "
                       "A CMYK JPG may carry traces of C/M/Y from compression; a TIFF will not. Verifying does not use up conversions.",
        "verify_btn": "Verify", "verifying": "Verifying {name}{eta}  ·  {pct}%  ·  {i} / {n}",
        "verify_done": "Verification complete!", "verified_n": "Full black", "failed_n": "Failed",
        "v_ok": "VERIFIED FULL BLACK", "v_bad": "NOT FULL BLACK", "v_notcmyk": "NOT FULL BLACK · the file is not CMYK (mode {mode})",
        "v_ch": "Channel", "v_min": "Min", "v_max": "Max", "v_mean": "Mean", "v_ink": "Inked pixels",
        "v_names": {"C": "C · Cyan", "M": "M · Magenta", "Y": "Y · Yellow", "K": "K · Black"},
        "jpgk_lead": "Upload your JPG images, press <b>Convert</b> and download CMYK TIFF files that use black ink (K) only. Everything runs in this app session.",
        "jpgk_note": "Output is a <b>CMYK</b> file (JPG by default, or lossless TIFF) where <b>C, M and Y are 0</b> in every pixel: the image becomes grayscale and all the tone goes to the K channel, with no plate misregistration. "
                     "Choose <b>with grays</b> (keeps midtones) or <b>strict black or white</b> (each pixel is paper or K 100%). "
                     "No paper type needs to be chosen (with K ink alone the TIC makes no difference). DPI is only tagged in the file: the pixel size and proportions of the photo never change.",
        "heic_lead": "Upload your HEIC photos, press <b>Convert</b> and download the finished JPGs. Everything runs in this app session.",
        "png_lead": "Upload your PNG images, press <b>Convert</b> and download print-ready CMYK TIFF files. Everything runs in this app session.",
        "jpg_lead": "Upload your JPG images, press <b>Convert</b> and download print-ready CMYK TIFF files. Everything runs in this app session.",
        "step1": "1 · Upload your files", "step2": "2 · Convert", "step3": "3 · Download",
        "uploader": "Select or drop your {noun} files",
        "quality": "JPG quality",
        "png_note": "Output is a lossless <b>CMYK TIFF</b> (8 bits per channel, Deflate compression) converted with the "
                    "<b>WAN-IFRA newsprint ICC profile (ISO 12647-3), TIC {tic}%</b>, which is embedded in the file. "
                    "Pure black uses the K ink only. Transparent areas are flattened on white and the image's DPI is kept (300 if it has none).",
        "black": "Pure black threshold",
        "black_help": "Pixels this dark (or darker) become pure black: K 100%, with no C, M or Y. With 0%, only exact black (RGB 0,0,0) becomes pure black.",
        "only_n": "Only **{left}** of {n} files will be converted (free version limit).",
        "convert": "Convert",
        "no_files": "No {noun} files uploaded yet.",
        "batch_max": "**Maximum per batch in this mode: {max} MB** in total (each file up to 200 MB).",
        "batch_max_cmyk": "**Maximum per batch in this mode: {max} MB** in total (each file up to 200 MB). "
                          "In CMYK each photo produces a TIFF much heavier than the original (about 40 MB per 12 MP photo), so the cap is lower.",
        "batch_size": "Batch: {n} file{s} · {mb} of {max} MB",
        "batch_warn": "You are close to the batch limit ({mb} of {max} MB). If the app slows down, convert in smaller batches.",
        "batch_over": "The batch weighs {mb} MB and the maximum is {max} MB. Remove files or convert them in several batches to continue.",
        "limit_caption": "Limit reached. Upgrade to the PRO version.",
        "idle": "Idle", "left": "~{eta} left", "converting": "Converting {name}{eta}  ·  {pct}%  ·  {i} / {n}",
        "stopped": "Stopped: free version limit reached", "done": "Conversion complete!",
        "converted": "Converted", "errors": "Errors", "time": "Time",
        "dl_all": "Download all ({n} file{s}, .zip)", "dl": "Download",
        "saved": "Files are saved to the <b>Downloads</b> folder of the computer where your browser is running.",
        "clear": "Clear and start over",
        "free": "Free version", "used": "Conversions used", "upgrade": "Upgrade to the PRO version",
        "dlg_title": "Limit reached · PRO",
        "dlg_body": "You have reached the **{limit}-conversion** limit of the free version. "
                    "Upgrade to the **PRO version** to keep converting with no limits.",
        "get_pro": "Get the PRO version", "got_it": "Got it",
    },
}


def t(key: str, **kw):
    txt = TEXTS[st.session_state.get("lang", "es")][key]
    return txt.format(**kw) if kw and isinstance(txt, str) else txt


# ------------------------------------------------------------------ utilidades
def get_secret(name: str, default: str = "") -> str:
    v = os.getenv(name)
    if v:
        return v
    try:
        return str(st.secrets.get(name, default))
    except Exception:
        return default


def get_store():
    if os.getenv("CONVERT_IMG_COUNTER", "file").lower() == "file":
        return lic.FileStore()
    return lic.MemoryStore(st.session_state)


def fmt_size(b: int) -> str:
    return f"{b / 1048576:.1f} MB" if b > 1048576 else f"{max(1, round(b / 1024))} KB"


def fmt_eta(s: float) -> str:
    s = int(round(s))
    return f"{s // 60} min {s % 60} s" if s >= 60 else f"{s} s"


def render_usage(u: dict) -> None:
    if not u["limit"]:                  # sin límite: el contador no se muestra al público
        return
    p = round(u["used"] / u["limit"] * 100)
    cls = "full" if p >= 100 else "warn" if p >= 80 else ""
    extra = f" · {t('upgrade')}" if u["remaining"] <= 0 else ""
    st.markdown(
        f'<div class="lic {cls}"><span class="tag">{t("free")}</span><div class="t">'
        f'{t("used")}: <b>{u["used"]} / {u["limit"]}</b>{extra}<div class="mt"><div style="width:{p}%"></div></div></div></div>',
        unsafe_allow_html=True,
    )


def pro_dialog(limit: int) -> None:
    st.markdown(t("dlg_body", limit=limit))
    url = get_secret("PRO_URL")
    if url:
        st.link_button(t("get_pro"), url)
    if st.button(t("got_it"), key="dlg_ok"):
        st.rerun()


# ------------------------------------------------------------------ estado
ss = st.session_state
ss.setdefault("mode", "heic")
ss.setdefault("tic", "220")
ss.setdefault("uploader_n", 0)
ss.setdefault("result", None)
ss.setdefault("show_pro", False)
ss.setdefault("lang", "es")
store = get_store()

# Admin (opcional): solo aparece si hay ADMIN_KEY en secrets / variable de entorno
ADMIN_KEY = get_secret("ADMIN_KEY")
if ADMIN_KEY:
    with st.sidebar:
        with st.expander("Admin"):
            k = st.text_input("Key", type="password", key="admin_key")
            st.metric("Files converted (total)", lic.info(store)["used"])
            if st.button("Reset counter") and k == ADMIN_KEY:
                lic.reset(store)
                st.success("Counter reset")
                st.rerun()


def set_mode(m: str) -> None:
    if ss.mode != m:
        ss.mode, ss.result, ss.uploader_n = m, None, ss.uploader_n + 1


# ------------------------------------------------------------------ cabecera
c1, c2, c3 = st.columns([1, 2.4, 1.2], vertical_alignment="center")
c1.image(str(LOGO), width=118)
with c3:
    pick = st.segmented_control("Language", list(LANGS), format_func=LANGS.get, default=ss.lang,
                                key="lang_pick", label_visibility="collapsed")
    if pick and pick != ss.lang:        # al des-seleccionar se mantiene el idioma actual
        ss.lang = pick
        st.rerun()
cmode = ss.mode if ss.mode in ("heic", "wm", "jpgk", "verify") else f"{ss.mode}{ss.tic}"   # modo real: PNG/JPG dependen del perfil
mode = cv.MODES[cmode]
try:
    VERSION = (ROOT / "VERSION").read_text().strip()
except OSError:
    VERSION = "2.0"
c2.markdown(f'<div class="hero"><h1>Convert <span>img</span></h1><div class="ver">v{VERSION}</div></div>',
            unsafe_allow_html=True)

# ------------------------------------------------------------------ selector de conversión
MODE_KEYS = ("heic", "png", "jpg", "jpgk", "verify", "wm")
for col, key in zip([c for r in (st.columns(3), st.columns(3)) for c in r], MODE_KEYS):
    with col:
        st.button(f"**{t(key + '_label')}**  \n{t(key + '_sub')}", key=f"mode_{key}", icon=ICONS[key], use_container_width=True,
                  type="primary" if ss.mode == key else "secondary", on_click=set_mode, args=(key,),
                  )

# ------------------------------------------------------------------ carga y opciones
with st.container(border=True):
    st.markdown(f"##### {t('step1')}")
    files = st.file_uploader(
        t("uploader", noun=mode.noun),
        type=cv.accepted_types(cmode), accept_multiple_files=True,
        key=f"up_{ss.mode}_{ss.uploader_n}", label_visibility="collapsed",
    )
    MAX_BATCH_MB = MAX_MB_CMYK if ss.mode in ("png", "jpg", "jpgk", "verify") else MAX_MB_DEFAULT
    st.info(t("batch_max" + ("_cmyk" if ss.mode in ("png", "jpg", "jpgk", "verify") else ""), max=MAX_BATCH_MB), icon=":material/scale:")
    batch_mb = sum(f.size for f in files) / 1048576
    over = batch_mb > MAX_BATCH_MB
    if files:
        info = dict(n=len(files), s="s" if len(files) != 1 else "", mb=round(batch_mb), max=MAX_BATCH_MB)
        if over:
            st.error(t("batch_over", **info))
        elif batch_mb >= MAX_BATCH_MB * WARN_RATIO:
            st.warning(t("batch_warn", **info))
        else:
            st.caption(t("batch_size", **info))
    quality, black_pct, wm_opts = 92, 0, {}
    if ss.mode == "wm":
        wm_up = st.file_uploader(t("wm_upload"), type=["png", "jpg", "jpeg", "webp"], key=f"wmup_{ss.uploader_n}")
        wm_src = wm_up.getvalue() if wm_up else None
        wm_name = Path(wm_up.name if wm_up else "").stem   # el nombre de la marca va como autor
        w1, w2, w3 = st.columns(3)
        pos = w1.selectbox(t("wm_pos"), cv.WM_POSITIONS, format_func=lambda v: t("pos_" + v))
        scale = w2.slider(t("wm_size"), 5, 100, 10, format="%d%%")
        opac = w3.slider(t("wm_op"), 10, 100, 20, format="%d%%")
        quality = st.slider(t("quality"), 50, 100, 85, format="%d%%")
        m1, m2 = st.columns(2)
        ss.setdefault("wm_author_last", None)
        if ss.wm_author_last != wm_name:    # al cambiar de marca, autor y copyright se rellenan con su nombre
            ss.wm_author_last, ss.wm_author, ss.wm_copy = wm_name, wm_name, wm_name
        author = m1.text_input(t("wm_author"), help=t("wm_meta_help"), key="wm_author")
        sym, txt = m2.columns([1, 5], gap="small", vertical_alignment="bottom")
        sym.text_input("©", "©", disabled=True, key="wm_sym")         # el símbolo © es fijo; solo se edita el texto
        copy = txt.text_input(t("wm_copy"), help=t("wm_meta_help"), key="wm_copy")
        copy = f"© {copy.strip()}" if copy.strip() else ""
        st.markdown(f'<div class="note">{t("wm_note")}</div>', unsafe_allow_html=True)
        wm_opts = {"wm": wm_src, "position": pos, "scale_pct": scale, "opacity_pct": opac,
                   "author": author, "copyright": copy}
    elif ss.mode == "heic":
        quality = st.slider(t("quality"), 50, 100, 92, format="%d%%")
    elif ss.mode == "verify":
        st.markdown(f'<div class="note">{t("verify_note")}</div>', unsafe_allow_html=True)
    elif ss.mode == "jpgk":
        st.markdown(f'<div class="note">{t("jpgk_note")}</div>', unsafe_allow_html=True)
        o1, o2, o3 = st.columns([1.1, 1.5, 1.2])
        kfmt = o3.radio(t("k_fmt"), ("jpg", "tiff"), horizontal=True, key="k_fmt", format_func=lambda v: t("k_fmt" + v))
        tone = o1.radio(t("k_tone"), ("gray", "bw"), horizontal=True, key="k_tone", format_func=lambda v: t("k_" + v))
        kdpi = o2.radio(t("k_dpi"), cv.K_DPIS, horizontal=True, key="k_dpi", format_func=lambda v: t(f"k_dpi{v}"))
        black_pct = 5       # fijo: lo casi negro (ruido del JPG) pasa a K 100%
        wm_opts = {"strict": tone == "bw", "dpi": kdpi, "fmt": kfmt}
    else:
        st.radio(t("profile"), TICS, key="tic", horizontal=True, format_func=lambda v: t("tic" + v))
        st.markdown(f'<div class="note">{t("png_note", tic=ss.tic)}</div>', unsafe_allow_html=True)
        black_pct = st.slider(t("black"), 0, 15, 5, format="%d%%", help=t("black_help"))

# ------------------------------------------------------------------ conversión
usage = lic.info(store)
with st.container(border=True):
    st.markdown(f"##### {t('step2')}")
    n = len(files)
    left = usage["remaining"]
    if left is None or ss.mode == "verify":     # sin límite (verificar nunca cuenta)
        left = n
    if n and 0 < left < n:
        st.info(t("only_n", left=left, n=n))
    go = st.button(t("verify_btn" if ss.mode == "verify" else "convert"), key="go", disabled=(n == 0 or left <= 0 or over or (ss.mode == "wm" and not wm_opts["wm"])),
                   type="primary")
    if n == 0:
        st.caption(t("no_files", noun=mode.noun))
    elif left <= 0:
        st.caption(t("limit_caption"))
    prog_slot = st.empty()
    status_slot = st.empty()
    if ss.result is None:
        prog_slot.progress(0.0, text=t("idle"))
    elif not go and ss.result["grp"] == ss.mode:
        prog_slot.progress(ss.result["prog"][0], text=ss.result["prog"][1])

    if go:
        taken: set[str] = set()
        items, ok, er, limit_hit, t0 = [], 0, 0, False, time.time()
        for i, f in enumerate(files):
            if ss.mode != "verify" and lic.info(store)["remaining"] == 0:
                limit_hit = True
                break
            eta = f" · {t('left', eta=fmt_eta((time.time() - t0) / i * (n - i)))}" if i else ""
            prog_slot.progress(i / n, text=t("verifying" if ss.mode == "verify" else "converting", name=f.name, eta=eta, pct=round(i / n * 100), i=i, n=n))
            t1 = time.time()
            try:
                data = f.getvalue()
                if ss.mode == "verify":     # solo analiza: no genera archivo ni consume conversiones
                    items.append({"ok": True, "src": f.name, "report": cv.verify_full_black(data),
                                  "in_size": len(data), "ms": (time.time() - t1) * 1000})
                    ok += 1
                    continue
                out = cv.convert(cmode, data, quality, black_pct, **wm_opts)
                lic.consume(store, usage["limit"])
                items.append({"ok": True, "src": f.name, "out_name": cv.output_name(f.name, cmode, taken, ".tif" if wm_opts.get("fmt") == "tiff" else ""),
                              "bytes": out, "in_size": len(data), "ms": (time.time() - t1) * 1000})
                ok += 1
            except Exception as e:  # archivo dañado, formato no soportado, etc.
                items.append({"ok": False, "src": f.name, "error": str(e) or e.__class__.__name__})
                er += 1
        secs = time.time() - t0
        prog = (len(items) / n if limit_hit else 1.0,
                (t("stopped") if limit_hit else t("verify_done" if ss.mode == "verify" else "done")) + f" · {secs:.1f} s")
        prog_slot.progress(prog[0], text=prog[1])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for it in items:
                if it["ok"] and "bytes" in it:
                    z.writestr(it["out_name"], it["bytes"])
        ss.result = {"grp": ss.mode, "mode": cmode, "items": items, "ok": ok, "er": er, "secs": secs, "prog": prog,
                     "zip": buf.getvalue(), "stamp": datetime.now().strftime("%Y%m%d-%H%M%S")}
        ss.show_pro = limit_hit
        usage = lic.info(store)

    render_usage(usage)

# ------------------------------------------------------------------ resultados y descarga
res = ss.result
if res and res["grp"] == ss.mode:
    with st.container(border=True):
        st.markdown(f"##### {t('step3')}")
        is_verify = res["mode"] == "verify"
        n_pass = sum(1 for it in res["items"] if it["ok"] and it["report"]["verified"]) if is_verify else 0
        st.markdown(
            f'<div class="tiles"><div class="tile ok"><span>{t("verified_n" if is_verify else "converted")}</span>'
            f'<b>{n_pass if is_verify else res["ok"]}</b></div>'
            f'<div class="tile er"><span>{t("failed_n" if is_verify else "errors")}</span>'
            f'<b>{(res["ok"] - n_pass + res["er"]) if is_verify else res["er"]}</b></div>'
            f'<div class="tile"><span>{t("time")}</span><b>{res["secs"]:.1f} s</b></div></div>',
            unsafe_allow_html=True)
        if is_verify:
            for it in res["items"]:
                if not it["ok"]:
                    st.markdown(f'<div class="row-res"><span class="st-ic er">!</span><span class="n">{it["src"]}</span>'
                                f'<span class="m">{it["error"]}</span></div>', unsafe_allow_html=True)
                    continue
                r = it["report"]
                head = t("v_ok") if r["verified"] else (t("v_bad") if r["is_cmyk"] else t("v_notcmyk", mode=r["mode"]))
                rows = ""
                for ch, v in r["channels"].items():
                    z = "z" if v["max"] == 0 or ch == "K" else "nz"
                    rows += (f'<tr><td class="{z}">{t("v_names")[ch]}</td><td class="{z}">{v["min"]:g}%</td>'
                             f'<td class="{z}">{v["max"]:g}%</td><td class="{z}">{v["mean"]:g}%</td>'
                             f'<td class="{z}">{v["inked_pct"]:g}%</td></tr>')
                table = (f'<table><tr><th>{t("v_ch")}</th><th>{t("v_min")}</th><th>{t("v_max")}</th><th>{t("v_mean")}</th>'
                         f'<th>{t("v_ink")}</th></tr>{rows}</table>') if rows else ""
                st.markdown(f'<div class="vr{"" if r["verified"] else " bad"}"><div class="h">'
                            f'<span class="st-ic {"ok" if r["verified"] else "er"}">{"✓" if r["verified"] else "✕"}</span>'
                            f'<span class="n" title="{it["src"]}">{it["src"]}</span>'
                            f'<span class="m">{r["size"][0]}×{r["size"][1]} px · {r["mode"]}</span>'
                            f'<span class="v">{head}</span></div>{table}</div>', unsafe_allow_html=True)
        if res["ok"] and not is_verify:
            st.download_button(t("dl_all", n=res["ok"], s="s" if res["ok"] != 1 else ""),
                               data=res["zip"], file_name=f"convert-img-{res['mode']}-{res['stamp']}.zip",
                               mime="application/zip", key="dl_zip", on_click="ignore")
            st.markdown(f'<div class="note">{t("saved")}</div>', unsafe_allow_html=True)
        with st.container(height=min(360, 52 * max(2, len(res["items"]))), border=False) if not is_verify else st.container():
            for i, it in enumerate([] if is_verify else res["items"]):
                a, b = st.columns([5, 1], vertical_alignment="center")
                if it["ok"]:
                    a.markdown(f'<div class="row-res"><span class="st-ic ok">✓</span><span class="n" title="{it["src"]}">'
                               f'{it["src"]} → {it["out_name"]}</span><span class="m">{fmt_size(it["in_size"])} → '
                               f'{fmt_size(len(it["bytes"]))} · {it["ms"] / 1000:.1f} s</span></div>', unsafe_allow_html=True)
                    if i < MAX_ROWS_WITH_BUTTON:
                        b.download_button(t("dl"), data=it["bytes"], file_name=it["out_name"],
                                          mime="image/png" if it["out_name"].lower().endswith(".png") else "image/tiff" if it["out_name"].lower().endswith(".tif") else cv.MODES[res["mode"]].mime,
                                          key=f"dl_{i}", on_click="ignore")
                else:
                    a.markdown(f'<div class="row-res"><span class="st-ic er">!</span><span class="n">{it["src"]}</span>'
                               f'<span class="m">{it["error"]}</span></div>', unsafe_allow_html=True)
        if st.button(t("clear")):
            ss.result, ss.uploader_n = None, ss.uploader_n + 1
            st.rerun()

if ss.show_pro:
    ss.show_pro = False
    st.dialog(t("dlg_title"))(pro_dialog)(usage["limit"])

st.markdown(
    '<div class="foot"><span>convert-img · <strong>by margarita.dev</strong></span>'
    "<span>© 2026 margarita.dev</span></div>", unsafe_allow_html=True)
