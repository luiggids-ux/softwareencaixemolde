# -*- coding: utf-8 -*-
"""Perfil de cor do encaixe (Adobe RGB 1998).

Usa o arquivo AdobeRGB1998.icc que o Photoshop instala no Windows (o mesmo perfil do Photoshop).
Se nao achar, usa um perfil embutido com os mesmos primarios, ponto branco e gama do Adobe RGB (1998).
"""
import io
import os
import struct

NOME_PERFIL = "Adobe RGB (1998)"

LOCAIS_WINDOWS = [
    r"C:\Windows\System32\spool\drivers\color\AdobeRGB1998.icc",
    r"C:\Program Files\Common Files\Adobe\Color\Profiles\Recommended\AdobeRGB1998.icc",
    r"C:\Program Files (x86)\Common Files\Adobe\Color\Profiles\Recommended\AdobeRGB1998.icc",
    r"C:\Program Files\Common Files\Adobe\Color\Profiles\AdobeRGB1998.icc",
]
LOCAIS_MAC = [
    "/Library/Application Support/Adobe/Color/Profiles/Recommended/AdobeRGB1998.icc",
    "/Library/ColorSync/Profiles/AdobeRGB1998.icc",
]


def _s15(v):
    return struct.pack(">i", int(round(v * 65536)))


def _xyz(x, y, z):
    return b"XYZ " + b"\0\0\0\0" + _s15(x) + _s15(y) + _s15(z)


def _desc(txt):
    a = txt.encode("ascii") + b"\0"
    d = b"desc" + b"\0\0\0\0" + struct.pack(">I", len(a)) + a
    d += b"\0\0\0\0" + b"\0\0\0\0"          # unicode: idioma e tamanho 0
    d += b"\0\0" + b"\0" + b"\0" * 67      # scriptcode
    return d


def _text(txt):
    return b"text" + b"\0\0\0\0" + txt.encode("ascii") + b"\0"


def _curv(gama):
    return b"curv" + b"\0\0\0\0" + struct.pack(">I", 1) + struct.pack(">H", int(round(gama * 256))) + b"\0\0"


def perfil_embutido():
    """Perfil ICC v2 (matriz + curva) com os valores do Adobe RGB (1998), adaptados a D50."""
    gama = 563.0 / 256.0
    tags = [
        (b"desc", _desc("Adobe RGB (1998) compativel")),
        (b"cprt", _text("Sem direitos reservados")),
        (b"wtpt", _xyz(0.95045, 1.0, 1.08905)),
        (b"rXYZ", _xyz(0.60974, 0.31111, 0.01947)),
        (b"gXYZ", _xyz(0.20528, 0.62567, 0.06087)),
        (b"bXYZ", _xyz(0.14919, 0.06322, 0.74457)),
        (b"rTRC", _curv(gama)),
        (b"gTRC", _curv(gama)),
        (b"bTRC", _curv(gama)),
    ]
    n = len(tags)
    off = 128 + 4 + 12 * n
    tabela = struct.pack(">I", n)
    dados = b""
    vistos = {}
    for sig, d in tags:
        while len(d) % 4:
            d += b"\0"
        if d in vistos:
            o = vistos[d]
        else:
            o = off + len(dados)
            vistos[d] = o
            dados += d
        tabela += sig + struct.pack(">II", o, len(d))
    total = 128 + len(tabela) + len(dados)
    cab = struct.pack(">I", total) + b"none" + struct.pack(">I", 0x02100000) + b"mntr" + b"RGB " + b"XYZ "
    cab += struct.pack(">HHHHHH", 2026, 1, 1, 0, 0, 0)
    cab += b"acsp" + b"MSFT" + struct.pack(">I", 0) + b"none" + b"none" + struct.pack(">II", 0, 0)
    cab += struct.pack(">I", 0)                               # intencao: perceptual
    cab += _s15(0.9642) + _s15(1.0) + _s15(0.8249)            # iluminante D50
    cab += b"none"
    cab += b"\0" * (128 - len(cab))
    return cab + tabela + dados


def carregar_perfil():
    """Devolve (bytes do perfil, de onde veio)."""
    for p in LOCAIS_WINDOWS + LOCAIS_MAC:
        try:
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    return f.read(), p
        except OSError:
            pass
    return perfil_embutido(), "embutido no programa"


def eh_adobe_rgb(icc_bytes):
    """True se o perfil do JPEG ja e Adobe RGB (1998)."""
    if not icc_bytes:
        return False
    try:
        from PIL import ImageCms
        p = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
        nome = ImageCms.getProfileDescription(p) or ""
        return "adobe rgb" in nome.lower() or "adobergb" in nome.lower().replace(" ", "")
    except Exception:
        return False


def converter_para_adobe(img, icc_origem, icc_destino):
    """Converte a imagem RGB do perfil dela para o Adobe RGB (colorimetrico relativo + compensacao de preto,
    como o padrao do Photoshop). Devolve (imagem, texto do que foi feito)."""
    from PIL import ImageCms
    if not icc_origem:
        return img, "sem perfil no JPEG: usado como Adobe RGB (sem converter)"
    if eh_adobe_rgb(icc_origem):
        return img, ""
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc_origem))
        dst = ImageCms.ImageCmsProfile(io.BytesIO(icc_destino))
        nome = (ImageCms.getProfileDescription(src) or "?").strip()
        modo = img.mode
        t = ImageCms.buildTransform(src, dst, modo, "RGB",
                                    renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                                    flags=ImageCms.Flags.BLACKPOINTCOMPENSATION)
        return ImageCms.applyTransform(img, t), "convertido de " + nome + " para Adobe RGB"
    except Exception as e:
        return img.convert("RGB"), "nao consegui converter a cor (" + str(e) + "); usado sem converter"
