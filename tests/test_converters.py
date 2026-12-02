import io
import sys
from pathlib import Path

import numpy as np
import pillow_heif
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import converters as cv  # noqa: E402
import licensing as lic  # noqa: E402

pillow_heif.register_heif_opener()


def png_bytes(arr, mode="RGB", **kw):
    b = io.BytesIO()
    Image.fromarray(arr, mode).save(b, "PNG", **kw)
    return b.getvalue()


def tiff_cmyk(data):
    im = Image.open(io.BytesIO(data))
    assert im.mode == "CMYK"
    return im, np.asarray(im)


# ------------------------------------------------------------- PNG -> CMYK
def test_primary_colors():
    px = np.array([[[0, 0, 0], [255, 255, 255], [255, 0, 0], [0, 0, 255]]], dtype=np.uint8)
    _, c = tiff_cmyk(cv.png_to_cmyk_tiff(png_bytes(px)))
    assert tuple(c[0, 0]) == (0, 0, 0, 255)        # negro -> solo K
    assert tuple(c[0, 1]) == (0, 0, 0, 0)          # blanco -> sin tinta
    assert tuple(c[0, 2]) == (0, 255, 255, 0)      # rojo -> M + Y
    assert tuple(c[0, 3]) == (255, 255, 0, 0)      # azul -> C + M


def test_roundtrip_is_accurate():
    rng = np.random.default_rng(1)
    px = rng.integers(0, 256, (40, 60, 3), dtype=np.uint8)
    _, c = tiff_cmyk(cv.png_to_cmyk_tiff(png_bytes(px)))
    back = 255 * (1 - c[..., :3] / 255) * (1 - c[..., 3:] / 255)
    assert np.abs(back - px).max() <= 1.5


def test_alpha_is_flattened_on_white():
    px = np.zeros((2, 2, 4), dtype=np.uint8)
    px[..., 3] = [[0, 255], [0, 255]]              # columna 0 transparente, columna 1 opaca negra
    _, c = tiff_cmyk(cv.png_to_cmyk_tiff(png_bytes(px, "RGBA")))
    assert tuple(c[0, 0]) == (0, 0, 0, 0)          # transparente -> blanco
    assert tuple(c[0, 1]) == (0, 0, 0, 255)


def test_dpi_preserved_and_default():
    px = np.zeros((4, 4, 3), dtype=np.uint8)
    im, _ = tiff_cmyk(cv.png_to_cmyk_tiff(png_bytes(px, dpi=(150, 150))))
    assert tuple(round(v) for v in im.info["dpi"]) == (150, 150)
    im, _ = tiff_cmyk(cv.png_to_cmyk_tiff(png_bytes(px)))
    assert tuple(round(v) for v in im.info["dpi"]) == (300, 300)


def test_palette_gray_and_16bit():
    rng = np.random.default_rng(2)
    rgb = rng.integers(0, 256, (20, 30, 3), dtype=np.uint8)
    b = io.BytesIO(); Image.fromarray(rgb).convert("P").save(b, "PNG")
    assert tiff_cmyk(cv.png_to_cmyk_tiff(b.getvalue()))[1].shape == (20, 30, 4)
    g16 = (rng.integers(0, 65536, (10, 10))).astype(np.uint16)
    b = io.BytesIO(); Image.fromarray(g16).save(b, "PNG")
    assert tiff_cmyk(cv.png_to_cmyk_tiff(b.getvalue()))[1].shape == (10, 10, 4)


def test_chunking_gives_same_result():
    rng = np.random.default_rng(3)
    data = png_bytes(rng.integers(0, 256, (70, 50, 3), dtype=np.uint8))
    a = tiff_cmyk(cv.png_to_cmyk_tiff(data, chunk_rows=512))[1]
    b = tiff_cmyk(cv.png_to_cmyk_tiff(data, chunk_rows=7))[1]
    assert np.array_equal(a, b)


def test_near_black_becomes_pure_k():
    px = np.array([[[0, 0, 0], [10, 10, 10], [0, 0, 12], [200, 30, 30]]], dtype=np.uint8)
    _, c = tiff_cmyk(cv.png_to_cmyk_tiff(png_bytes(px), black_pct=5))
    assert (c[0, :3] == [0, 0, 0, 255]).all()
    assert c[0, 3, 0] == 0 and c[0, 3, 3] == 55           # un color real no se toca
    _, c0 = tiff_cmyk(cv.png_to_cmyk_tiff(png_bytes(px)))
    assert c0[0, 2, 0] == 255                              # sin umbral, el casi negro tintado mezcla tintas


@pytest.mark.parametrize("mode,tic", [("png220", 220), ("png200", 200), ("png180", 180)])
def test_icc_profiles_black_is_pure_k_and_profile_embedded(mode, tic):
    px = np.array([[[0, 0, 0], [10, 10, 10], [255, 255, 255], [200, 30, 30], [30, 120, 220]]], dtype=np.uint8)
    out = cv.convert(mode, png_bytes(px), black_pct=5)
    im, c = tiff_cmyk(out)
    assert im.mode == "CMYK" and im.info.get("icc_profile")          # perfil incrustado
    assert (c[0, 0] == [0, 0, 0, 255]).all() and (c[0, 1] == [0, 0, 0, 255]).all()
    assert (c[0, 2] == 0).all()                                       # blanco = sin tinta
    assert c[0, 3, :3].max() > 0 and c[0, 4, :3].max() > 0            # los colores conservan C/M/Y
    assert c[0, 3:].astype(int).sum(axis=1).max() / 255 * 100 <= tic + 1   # respeta la tinta total del perfil


def test_icc_chunking_gives_same_result():
    rng = np.random.default_rng(5)
    data = png_bytes(rng.integers(0, 256, (40, 30, 3), dtype=np.uint8))
    a = tiff_cmyk(cv.png_to_cmyk_tiff(data, chunk_rows=512, profile="WANIFRA_NP26_TIC220.icc"))[1]
    b = tiff_cmyk(cv.png_to_cmyk_tiff(data, chunk_rows=7, profile="WANIFRA_NP26_TIC220.icc"))[1]
    assert np.array_equal(a, b)


def jpg_bytes(arr, **kw):
    b = io.BytesIO(); Image.fromarray(arr).save(b, "JPEG", quality=95, **kw); return b.getvalue()


@pytest.mark.parametrize("mode", ["jpg220", "jpg200", "jpg180"])
def test_jpg_to_cmyk_same_options_as_png(mode):
    px = np.zeros((16, 16, 3), dtype=np.uint8)
    px[:, 8:] = (200, 30, 30)
    im, c = tiff_cmyk(cv.convert(mode, jpg_bytes(px), black_pct=5))
    assert cv.accepted_types(mode) == ["jpg", "jpeg"]
    assert im.mode == "CMYK" and im.info.get("icc_profile")
    assert (c[2, 2] == [0, 0, 0, 255]).all()                 # el negro del JPG (con ruido de compresión) queda en K100
    assert c[2, 12, :3].max() > 0
    assert cv.output_name("foto.JPG", mode) == "foto_CMYK.tif"


def test_jpg_exif_orientation_is_applied():
    px = np.zeros((10, 20, 3), dtype=np.uint8)               # ancho 20, alto 10
    exif = Image.Exif(); exif[0x0112] = 6                    # rotar 90 horas
    _, c = tiff_cmyk(cv.convert("jpg220", jpg_bytes(px, exif=exif.tobytes())))
    assert c.shape[:2] == (20, 10)


def test_jpg_full_black_only_k_channel():
    px = np.zeros((16, 16, 3), dtype=np.uint8)
    px[:, 8:] = (255, 255, 255)
    px[:4, 8:12] = (200, 30, 30)                              # color: pasa a gris, solo K
    data = cv.convert("jpgk", jpg_bytes(px), black_pct=5)
    im, c = tiff_cmyk(data)
    assert im.format == "JPEG" and b"Adobe" in data[:64]
    assert cv.accepted_types("jpgk") == ["jpg", "jpeg"]
    assert (c[..., :3] == 0).all()                            # C=M=Y=0 en toda la imagen (también tras JPEG)
    assert c[10, 2, 3] >= 250 and c[10, 12, 3] <= 5           # negro -> K~100, blanco -> K~0
    assert im.info.get("icc_profile") and round(im.info["dpi"][0]) == 200
    assert cv.output_name("foto.JPG", "jpgk") == "foto_K.jpg"


def test_jpg_full_black_strict_and_dpi():
    px = np.zeros((20, 20, 3), dtype=np.uint8)
    px[:, :10] = 120                                          # gris medio-oscuro -> negro estricto
    px[:, 10:] = 200                                          # gris claro -> blanco estricto
    for strict in (False, True):
        _, c = tiff_cmyk(cv.convert("jpgk", jpg_bytes(px), strict=strict, dpi=150))
        assert (c[..., :3] == 0).all()
    _, c = tiff_cmyk(cv.convert("jpgk", jpg_bytes(px), strict=True))
    assert set(np.unique(c[..., 3])) <= set(range(0, 8)) | set(range(248, 256))     # solo ~0 o ~255
    assert c[10, 3, 3] >= 248 and c[10, 17, 3] <= 7
    im, _ = tiff_cmyk(cv.convert("jpgk", jpg_bytes(px), dpi=150))
    assert round(im.info["dpi"][0]) == 150


def test_jpg_full_black_dpi_never_changes_pixels_and_keeps_orientation():
    px = np.zeros((30, 60, 3), dtype=np.uint8)
    for src_dpi in (72, 150, 300):
        for dpi in cv.K_DPIS:
            im, c = tiff_cmyk(cv.convert("jpgk", jpg_bytes(px, dpi=(src_dpi, src_dpi)), dpi=dpi))
            assert c.shape[:2] == (30, 60) and round(im.info["dpi"][0]) == dpi    # mismos píxeles, solo cambia la marca
    exif = Image.Exif(); exif[0x0112] = 6
    _, c = tiff_cmyk(cv.convert("jpgk", jpg_bytes(px, exif=exif.tobytes())))
    assert c.shape[:2] == (60, 30)


def test_jpg_full_black_tiff_option():
    px = np.zeros((16, 16, 3), dtype=np.uint8)
    px[:, 8:] = 255
    data = cv.convert("jpgk", jpg_bytes(px), fmt="tiff", dpi=150, strict=True)
    im, c = tiff_cmyk(data)
    assert im.format == "TIFF" and round(im.info["dpi"][0]) == 150 and c.shape[:2] == (16, 16)
    assert (c[..., :3] == 0).all() and set(np.unique(c[..., 3])) == {0, 255}      # TIFF sin pérdida: exacto
    assert cv.verify_full_black(data)["verified"]
    assert cv.output_name("foto.jpg", "jpgk", ext=".tif") == "foto_K.tif"
    assert tiff_cmyk(cv.convert("jpgk", jpg_bytes(px)))[0].format == "JPEG"       # por defecto JPG


def test_verify_full_black():
    px = np.zeros((16, 16, 3), dtype=np.uint8)
    px[:, 8:] = (255, 255, 255)
    ok = cv.verify_full_black(cv.convert("jpgk", jpg_bytes(px)))
    assert ok["is_cmyk"] and ok["verified"]
    assert ok["channels"]["K"]["max"] == 100.0 and ok["channels"]["C"]["max"] == 0
    rich = cv.verify_full_black(cv.convert("jpg220", jpg_bytes(px), black_pct=0))   # perfil ICC: sin umbral, no es solo K
    col = np.zeros((16, 16, 3), dtype=np.uint8); col[:] = (200, 30, 30)
    bad = cv.verify_full_black(cv.convert("jpg220", jpg_bytes(col)))
    assert bad["is_cmyk"] and not bad["verified"] and bad["channels"]["M"]["max"] > 0
    assert bad["channels"]["M"]["inked_pct"] == 100.0
    rgb = cv.verify_full_black(jpg_bytes(px))
    assert rgb["mode"] == "RGB" and not rgb["is_cmyk"] and not rgb["verified"]
    assert rich["is_cmyk"]


# ------------------------------------------------------------- HEIC -> JPG
def make_heic(size=(64, 48), exif_orientation=None):
    im = Image.fromarray(np.random.default_rng(4).integers(0, 256, (size[1], size[0], 3), dtype=np.uint8))
    kw = {}
    if exif_orientation:
        ex = Image.Exif(); ex[0x0112] = exif_orientation; ex[0x010F] = "TestCam"
        kw["exif"] = ex.tobytes()
    b = io.BytesIO(); im.save(b, "HEIF", **kw)
    return b.getvalue()


def test_heic_to_jpg_valid_and_quality_changes_size():
    heic = make_heic((200, 150))
    hi, lo = cv.heic_to_jpg(heic, 95), cv.heic_to_jpg(heic, 50)
    im = Image.open(io.BytesIO(hi))
    assert im.format == "JPEG" and im.size == (200, 150)
    assert len(lo) < len(hi)


def test_heic_keeps_exif_and_resets_orientation():
    out = cv.heic_to_jpg(make_heic(exif_orientation=6))
    ex = Image.open(io.BytesIO(out)).getexif()
    assert ex.get(0x010F) == "TestCam"
    assert ex.get(0x0112, 1) == 1


def test_invalid_data_raises():
    with pytest.raises(Exception):
        cv.convert("heic", b"not an image")
    with pytest.raises(Exception):
        cv.convert("png220", b"not an image")
    with pytest.raises(ValueError):
        cv.convert("xyz", b"")


# ------------------------------------------------------------- nombres
def test_output_name_and_collisions():
    taken = set()
    assert cv.output_name("IMG_1.HEIC", "heic", taken) == "IMG_1_JPG.jpg"
    assert cv.output_name("img_1.heif", "heic", taken) == "img_1_JPG (2).jpg"
    assert cv.output_name("a.png", "png220") == "a_CMYK.tif"


# ------------------------------------------------------------- límite
def test_limit_counter_memory_and_file(tmp_path):
    for store in (lic.MemoryStore({}), lic.FileStore(tmp_path / "a.json", tmp_path / "b.json")):
        assert lic.info(store, 3) == {"used": 0, "limit": 3, "remaining": 3}
        assert [lic.consume(store, 3) for _ in range(4)] == [True, True, True, False]
        assert lic.info(store, 3)["remaining"] == 0
        lic.reset(store)
        assert lic.info(store, 3)["used"] == 0


def test_unlimited_counter_only_counts(tmp_path):
    store = lic.FileStore(tmp_path / "a.json", tmp_path / "b.json")
    assert all(lic.consume(store, 0) for _ in range(5))
    assert lic.info(store, 0) == {"used": 5, "limit": 0, "remaining": None}


def test_file_counter_survives_tampering_of_one_copy(tmp_path):
    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    s = lic.FileStore(pa, pb)
    s.write(250)
    pa.write_text(pa.read_text().replace("250", "1"))      # edición manual: firma inválida, se ignora
    assert s.read() == 250
    pa.unlink(); pb.write_text("{}")                      # sin copias válidas -> 0 (limitación conocida)
    assert s.read() == 0


# ------------------------------------------------------------- marca de agua
def _wm_png():
    return png_bytes(np.full((20, 40, 4), (255, 0, 0, 255), dtype=np.uint8), "RGBA")


def test_watermark_png_keeps_format_and_marks_corner():
    base = png_bytes(np.zeros((200, 400, 3), dtype=np.uint8))
    out = cv.convert("wm", base, wm=_wm_png(), position="br", scale_pct=25, opacity_pct=100)
    im = Image.open(io.BytesIO(out))
    assert im.format == "PNG" and im.size == (400, 200)
    a = np.asarray(im.convert("RGB"))
    assert a[170, 350].tolist() == [255, 0, 0] and a[5, 5].tolist() == [0, 0, 0]


def test_watermark_jpg_output_and_name():
    b = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(b, "JPEG")
    out = cv.convert("wm", b.getvalue(), wm=_wm_png(), position="center", opacity_pct=50)
    assert Image.open(io.BytesIO(out)).format == "JPEG"
    assert cv.output_name("a.PNG", "wm") == "a_WM.png" and cv.output_name("a.heic", "wm") == "a_WM.jpg"


def test_watermark_writes_exif_credit():
    for fmt, raw in (("PNG", png_bytes(np.zeros((60, 80, 3), dtype=np.uint8))),):
        out = cv.convert("wm", raw, wm=_wm_png(), author="Ana", copyright="© 2026 nosotros")
        ex = Image.open(io.BytesIO(out)).getexif()
        assert ex[0x013B] == "Ana" and ex[0x8298] == "(c) 2026 nosotros"
    b = io.BytesIO()
    Image.new("RGB", (80, 60), "white").save(b, "JPEG")
    out = cv.convert("wm", b.getvalue(), wm=_wm_png(), author="Ana")
    ex = Image.open(io.BytesIO(out)).getexif()
    assert ex[0x013B] == "Ana" and 0x8298 not in ex
