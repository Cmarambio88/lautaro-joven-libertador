"""Construye y firma el APK de Android sin necesitar el SDK.

Uso:  python tools/construir_apk.py
Deja: descargas/Lautaro-Joven-Libertador.apk

La app es una sola pantalla con un WebView que abre assets/index.html. No pide
permisos ni usa internet. Este programa escribe a mano los cuatro formatos que
Android exige: manifiesto binario, tabla de recursos, clase compilada (DEX) y
firmas v1 y v2. La clave se crea la primera vez en firma/llave.json; hay que
guardarla, porque sin ella no se puede actualizar la app ya instalada.
"""
import base64
import datetime
import hashlib
import io
import json
import secrets
import struct
import zlib
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / 'descargas' / 'Lautaro-Joven-Libertador.apk'
LLAVE = RAIZ / 'firma' / 'llave.json'
PAQUETE = 'cl.lautaro.libertador'
VERSION, VERSION_NUM = '1.1.0', 2
SDK_MIN, SDK_META = 24, 34

u16 = lambda *v: struct.pack('<%dH' % len(v), *v)
u32 = lambda *v: struct.pack('<%dI' % len(v), *[x & 0xffffffff for x in v])
relleno = lambda b, n=4: b + b'\0' * (-len(b) % n)


# ---------- Recursos binarios ----------
def trozo(tipo, cabecera, cuerpo=b''):
    return u16(tipo, 8 + len(cabecera)) + u32(8 + len(cabecera) + len(cuerpo)) + cabecera + cuerpo


def textos(lista):
    datos, pos = b'', []
    for s in lista:
        pos.append(len(datos))
        e = s.encode('utf-16le')
        datos += u16(len(e) // 2) + e + b'\0\0'
    return trozo(1, u32(len(lista), 0, 0, 28 + 4 * len(lista), 0), u32(*pos) + relleno(datos))


ANDROID = 'http://schemas.android.com/apk/res/android'
ATRIBUTOS = {
    'theme': 0x01010000, 'label': 0x01010001, 'icon': 0x01010002, 'name': 0x01010003, 'hasCode': 0x0101000c,
    'exported': 0x01010010, 'configChanges': 0x0101001f, 'drawable': 0x01010199, 'minSdkVersion': 0x0101020c,
    'versionCode': 0x0101021b, 'versionName': 0x0101021c, 'targetSdkVersion': 0x01010270,
    'hardwareAccelerated': 0x010102d3, 'isGame': 0x010103f4,
}
REF, TEXTO, DEC, HEX, SI = 0x01, 0x03, 0x10, 0x11, 0x12


def xml(arbol):
    """arbol = (etiqueta, {atributo: (tipo, valor)}, [hijos])"""
    usados, otros = set(), {'android', ANDROID}

    def recorrer(n):
        otros.add(n[0])
        for k, (tipo, v) in n[1].items():
            (usados if k in ATRIBUTOS else otros).add(k)
            if tipo == TEXTO:
                otros.add(v)
        for h in n[2]:
            recorrer(h)
    recorrer(arbol)
    nombres = sorted(usados, key=ATRIBUTOS.get)
    tabla = nombres + sorted(otros - usados)
    en = tabla.index
    NADA = 0xffffffff

    def nodo(n):
        ordenados = sorted(n[1].items(), key=lambda a: ATRIBUTOS.get(a[0], 1 << 32))
        cuerpo = u32(NADA, en(n[0])) + u16(20, 20, len(ordenados), 0, 0, 0)
        for k, (tipo, v) in ordenados:
            dato = en(v) if tipo == TEXTO else v
            cuerpo += u32(en(ANDROID) if k in ATRIBUTOS else NADA, en(k), dato if tipo == TEXTO else NADA)
            cuerpo += u16(8) + bytes([0, tipo]) + u32(dato)
        return (trozo(0x102, u32(1, NADA), cuerpo) + b''.join(map(nodo, n[2]))
                + trozo(0x103, u32(1, NADA), u32(NADA, en(n[0]))))
    espacio = u32(en('android'), en(ANDROID))
    partes = (textos(tabla) + trozo(0x180, b'', u32(*[ATRIBUTOS[n] for n in nombres]))
              + trozo(0x100, u32(1, NADA), espacio) + nodo(arbol) + trozo(0x101, u32(1, NADA), espacio))
    return trozo(3, b'', partes)


def manifiesto():
    si = (SI, 0xffffffff)
    return xml(('manifest', {'versionCode': (DEC, VERSION_NUM), 'versionName': (TEXTO, VERSION), 'package': (TEXTO, PAQUETE)}, [
        ('uses-sdk', {'minSdkVersion': (DEC, SDK_MIN), 'targetSdkVersion': (DEC, SDK_META)}, []),
        ('application', {'label': (TEXTO, 'Lautaro'), 'icon': (REF, 0x7f010000), 'hasCode': si, 'hardwareAccelerated': si, 'isGame': si}, [
            # Tema negro a pantalla completa; los giros y teclados no reinician la partida
            ('activity', {'theme': (REF, 0x0103000a), 'name': (TEXTO, PAQUETE + '.MainActivity'), 'exported': si, 'configChanges': (HEX, 0x1fb0)}, [
                ('intent-filter', {}, [
                    ('action', {'name': (TEXTO, 'android.intent.action.MAIN')}, []),
                    ('category', {'name': (TEXTO, 'android.intent.category.LAUNCHER')}, [])])])])]))


def tabla_recursos():
    """mipmap/icon (PNG para Android 7 y XML adaptable desde Android 8), fondo y frente"""
    archivos = ['res/icon.png', 'res/icon.xml', 'res/fondo.png', 'res/frente.png']

    def tipo(densidad, version, entradas):
        config = relleno(u32(64, 0, 0) + u16(0, densidad) + u32(0, 0) + u16(version, 0), 64).ljust(64, b'\0')
        pos, datos = [], b''
        for i, archivo in enumerate(entradas):
            if archivo is None:
                pos.append(0xffffffff)
                continue
            pos.append(len(datos))
            datos += u16(8, 0) + u32(i) + u16(8) + bytes([0, REF + 2]) + u32(archivo)
        inicio = 20 + 64 + 4 * len(entradas)
        return trozo(0x201, bytes([1, 0, 0, 0]) + u32(len(entradas), inicio) + config, u32(*pos) + datos)
    tipos, claves = textos(['mipmap']), textos(['icon', 'fondo', 'frente'])
    cab = u32(0x7f) + PAQUETE.encode('utf-16le').ljust(256, b'\0') + u32(288, 1, 288 + len(tipos), 3, 0)
    especie = trozo(0x202, bytes([1, 0, 0, 0]) + u32(3), u32(0x0500, 0, 0))
    paquete = trozo(0x200, cab, tipos + claves + especie + tipo(640, 0, [0, 2, 3]) + tipo(0xfffe, 26, [1, None, None]))
    return trozo(2, u32(1), textos(archivos) + paquete)


# ---------- Clase compilada ----------
def leb(n):
    b = b''
    while True:
        b += bytes([n & 127 | (128 if n > 127 else 0)])
        n >>= 7
        if not n:
            return b


def dex():
    YO = 'L' + PAQUETE.replace('.', '/') + '/MainActivity;'
    AC, CTX, BUN, VIS = 'Landroid/app/Activity;', 'Landroid/content/Context;', 'Landroid/os/Bundle;', 'Landroid/view/View;'
    VEN, WS, WV, STR = 'Landroid/view/Window;', 'Landroid/webkit/WebSettings;', 'Landroid/webkit/WebView;', 'Ljava/lang/String;'
    PAGINA = 'file:///android_asset/index.html'
    metodos = {  # (clase, nombre): (retorno, parámetros)
        (AC, '<init>'): ('V', ()), (AC, 'getWindow'): (VEN, ()), (AC, 'moveTaskToBack'): ('Z', ('Z',)),
        (AC, 'onCreate'): ('V', (BUN,)), (AC, 'onWindowFocusChanged'): ('V', ('Z',)), (AC, 'setContentView'): ('V', (VIS,)),
        (VIS, 'setSystemUiVisibility'): ('V', ('I',)), (VEN, 'getDecorView'): (VIS, ()),
        (WS, 'setDomStorageEnabled'): ('V', ('Z',)), (WS, 'setJavaScriptEnabled'): ('V', ('Z',)),
        (WS, 'setMediaPlaybackRequiresUserGesture'): ('V', ('Z',)), (WS, 'setTextZoom'): ('V', ('I',)),
        (WV, '<init>'): ('V', (CTX,)), (WV, 'getSettings'): (WS, ()), (WV, 'loadUrl'): ('V', (STR,)),
        (YO, '<init>'): ('V', ()), (YO, 'onBackPressed'): ('V', ()), (YO, 'onCreate'): ('V', (BUN,)),
        (YO, 'onWindowFocusChanged'): ('V', ('Z',)),
    }
    corto = lambda t: 'L' if t[0] == 'L' else t
    firmas = {(corto(r) + ''.join(map(corto, p)), r, p) for r, p in metodos.values()}
    cadenas = sorted({n for _, n in metodos} | {c for c, _ in metodos} | {f[0] for f in firmas} | {PAGINA}
                     | {t for _, r, p in firmas for t in (r, *p)})
    S = cadenas.index
    tipos = sorted({c for c, _ in metodos} | {t for _, r, p in firmas for t in (r, *p)}, key=S)
    Ty = tipos.index
    protos = sorted(firmas, key=lambda f: (Ty(f[1]), [Ty(t) for t in f[2]]))
    P = lambda m: next(i for i, f in enumerate(protos) if f[1:] == metodos[m])
    lista = sorted(metodos, key=lambda m: (Ty(m[0]), S(m[1]), P(m)))
    M = lista.index

    def llamar(op, clase, nombre, *regs):
        r = list(regs) + [0] * (4 - len(regs))
        return u16(op | len(regs) << 12, M((clase, nombre)), r[0] | r[1] << 4 | r[2] << 8 | r[3] << 12)
    SUPER, VIRT, DIR = 0x6f, 0x6e, 0x70
    dato = lambda r: u16(0x0c | r << 8)              # move-result-object
    cte = lambda r, v: u16(0x12 | r << 8 | v << 12)  # const/4
    cte16 = lambda r, v: u16(0x13 | r << 8, v)       # const/16
    FIN = u16(0x0e)
    crear = (llamar(SUPER, AC, 'onCreate', 3, 4) + u16(0x22, Ty(WV)) + llamar(DIR, WV, '<init>', 0, 3)
             + llamar(VIRT, WV, 'getSettings', 0) + dato(1) + cte(2, 1)
             + llamar(VIRT, WS, 'setJavaScriptEnabled', 1, 2) + llamar(VIRT, WS, 'setDomStorageEnabled', 1, 2)
             + cte(2, 0) + llamar(VIRT, WS, 'setMediaPlaybackRequiresUserGesture', 1, 2)
             + cte16(2, 100) + llamar(VIRT, WS, 'setTextZoom', 1, 2)
             + u16(0x1a | 2 << 8, S(PAGINA)) + llamar(VIRT, WV, 'loadUrl', 0, 2)
             + llamar(VIRT, AC, 'setContentView', 3, 0) + FIN)
    inmersivo = (llamar(VIRT, AC, 'getWindow', 2) + dato(0) + llamar(VIRT, VEN, 'getDecorView', 0) + dato(0)
                 + cte16(1, 0x1706) + llamar(VIRT, VIS, 'setSystemUiVisibility', 0, 1))
    foco = llamar(SUPER, AC, 'onWindowFocusChanged', 2, 3) + u16(0x38 | 3 << 8, 2 + len(inmersivo) // 2) + inmersivo + FIN
    atras = cte(0, 1) + llamar(VIRT, AC, 'moveTaskToBack', 1, 0) + FIN
    # nombre: (acceso, registros, entradas, salidas, código)
    codigo = {'<init>': (0x10001, 1, 1, 1, llamar(DIR, AC, '<init>', 0) + FIN), 'onBackPressed': (1, 2, 1, 2, atras),
              'onCreate': (4, 5, 2, 2, crear), 'onWindowFocusChanged': (1, 4, 2, 2, foco)}

    n_s, n_t, n_p, n_m = len(cadenas), len(tipos), len(protos), len(lista)
    o_s = 0x70
    o_t = o_s + 4 * n_s
    o_p = o_t + 4 * n_t
    o_m = o_p + 12 * n_p
    o_c = o_m + 8 * n_m
    base = o_c + 32
    cuerpo, mapa = b'', []

    def anota(tipo, cuantos, alinear=4):
        nonlocal cuerpo
        cuerpo = relleno(cuerpo, alinear)
        mapa.append((tipo, cuantos, base + len(cuerpo)))
    o_cod, o_par = {}, {(): 0}
    anota(0x2001, len(codigo))
    for n in codigo:
        _, regs, ent, sal, c = codigo[n]
        cuerpo = relleno(cuerpo)
        o_cod[n] = base + len(cuerpo)
        cuerpo += u16(regs, ent, sal, 0) + u32(0, len(c) // 2) + c
    params = sorted({f[2] for f in protos if f[2]}, key=lambda p: [Ty(t) for t in p])
    anota(0x1001, len(params))
    for p in params:
        cuerpo = relleno(cuerpo)
        o_par[p] = base + len(cuerpo)
        cuerpo += u32(len(p)) + u16(*map(Ty, p))
    anota(0x2002, n_s, 1)
    o_txt = []
    for s in cadenas:
        o_txt.append(base + len(cuerpo))
        cuerpo += leb(len(s)) + s.encode() + b'\0'
    anota(0x2000, 1, 1)
    o_clase = base + len(cuerpo)
    directos, virtuales = ['<init>'], sorted((n for n in codigo if n != '<init>'), key=lambda n: M((YO, n)))
    cuerpo += leb(0) * 2 + leb(len(directos)) + leb(len(virtuales))
    for grupo in (directos, virtuales):
        previo = 0
        for n in grupo:
            cuerpo += leb(M((YO, n)) - previo) + leb(codigo[n][0]) + leb(o_cod[n])
            previo = M((YO, n))
    anota(0x1000, 1)
    o_mapa = base + len(cuerpo)
    completo = [(0, 1, 0), (1, n_s, o_s), (2, n_t, o_t), (3, n_p, o_p), (5, n_m, o_m), (6, 1, o_c)] + mapa
    cuerpo += u32(len(completo)) + b''.join(u16(t, 0) + u32(n, o) for t, n, o in completo)
    ids = (u32(*o_txt) + u32(*[S(t) for t in tipos]) + b''.join(u32(S(f[0]), Ty(f[1]), o_par[f[2]]) for f in protos)
           + b''.join(u16(Ty(m[0]), P(m)) + u32(S(m[1])) for m in lista)
           + u32(Ty(YO), 1, Ty(AC), 0, 0xffffffff, 0, o_clase, 0))
    total = base + len(cuerpo)
    resto = u32(total, 0x70, 0x12345678, 0, 0, o_mapa, n_s, o_s, n_t, o_t, n_p, o_p, 0, 0, n_m, o_m, 1, o_c, total - base, base) + ids + cuerpo
    sha = hashlib.sha1(resto).digest()
    return b'dex\n035\0' + u32(zlib.adler32(sha + resto)) + sha + resto


# ---------- Íconos ----------
def png(img):
    b = io.BytesIO()
    img.save(b, 'PNG', optimize=True)
    return b.getvalue()


def iconos():
    lleno = Image.open(RAIZ / 'tools' / 'icono.png').convert('RGBA')
    heroe = Image.open(RAIZ / 'tools' / 'icono-heroe.png').convert('RGBA')
    clasico = lleno.resize([lado * max(1, 192 // lado) for lado in lleno.size], Image.NEAREST)
    fondo = Image.new('RGBA', (432, 432))
    for hasta, color in ((130, '#4880d0'), (180, '#68a0e0'), (225, '#90c0f0'), (255, '#f8e0b0'), (290, '#5070a0'), (298, '#88d870'), (432, '#48a848')):
        desde = next((y for y in range(432) if fondo.getpixel((0, y))[3] == 0), 432)
        fondo.paste(color, (0, desde, 432, hasta))
    heroe = heroe.crop(heroe.getbbox())
    escala = 210 // max(heroe.size)
    heroe = heroe.resize([lado * escala for lado in heroe.size], Image.NEAREST)
    frente = Image.new('RGBA', (432, 432))
    frente.paste(heroe, ((432 - heroe.width) // 2, (432 - heroe.height) // 2), heroe)
    return png(clasico), png(fondo), png(frente)


# ---------- Clave y certificado ----------
def der(etiqueta, *partes):
    c = b''.join(partes)
    n = len(c)
    largo = bytes([n]) if n < 128 else (lambda b: bytes([128 | len(b)]) + b)(n.to_bytes((n.bit_length() + 7) // 8, 'big'))
    return bytes([etiqueta]) + largo + c


der_int = lambda n: der(2, n.to_bytes(n.bit_length() // 8 + 1, 'big'))
sec = lambda *p: der(0x30, *p)
RSA_OID = bytes.fromhex('06092a864886f70d010101')
RSA_SHA256 = bytes.fromhex('06092a864886f70d01010b')
SHA256_OID = bytes.fromhex('0609608648016503040201')
DATOS_OID = bytes.fromhex('06092a864886f70d010701')
FIRMA_OID = bytes.fromhex('06092a864886f70d010702')
NULO = b'\5\0'


def primo(bits):
    pequenos = [p for p in range(3, 2000, 2) if all(p % q for q in range(3, int(p ** .5) + 1, 2))]
    while True:
        n = secrets.randbits(bits) | 3 << bits - 2 | 1
        if any(n % p == 0 for p in pequenos):
            continue
        d, s = n - 1, 0
        while d % 2 == 0:
            d, s = d // 2, s + 1
        for _ in range(40):
            x = pow(secrets.randbelow(n - 3) + 2, d, n)
            if x in (1, n - 1):
                continue
            for _ in range(s - 1):
                x = x * x % n
                if x == n - 1:
                    break
            else:
                break
        else:
            return n


def firmar(datos, n, d):
    k = (n.bit_length() + 7) // 8
    t = sec(sec(SHA256_OID, NULO), der(4, hashlib.sha256(datos).digest()))
    m = b'\0\1' + b'\xff' * (k - len(t) - 3) + b'\0' + t
    return pow(int.from_bytes(m, 'big'), d, n).to_bytes(k, 'big')


def clave():
    if LLAVE.exists():
        k = json.loads(LLAVE.read_text())
        return int(k['n'], 16), int(k['d'], 16), base64.b64decode(k['cert'])
    while True:
        p, q = primo(1024), primo(1024)
        if p != q and (p - 1) % 65537 and (q - 1) % 65537:
            break
    n, d = p * q, pow(65537, -1, (p - 1) * (q - 1))
    nombre = sec(der(0x31, sec(bytes.fromhex('0603550403'), der(0x0c, b'Lautaro Joven Libertador de Arauco'))))
    hoy = datetime.datetime.now(datetime.timezone.utc)
    fechas = sec(der(0x17, hoy.strftime('%y%m%d000000Z').encode()), der(0x18, f'{hoy.year + 30}0101000000Z'.encode()))
    alg = sec(RSA_SHA256, NULO)
    tbs = sec(der(0xa0, der_int(2)), der_int(secrets.randbits(63)), alg, nombre, fechas, nombre, publica(n))
    cert = sec(tbs, alg, der(3, b'\0', firmar(tbs, n, d)))
    LLAVE.parent.mkdir(exist_ok=True)
    LLAVE.write_text(json.dumps({'n': hex(n), 'd': hex(d), 'cert': base64.b64encode(cert).decode()}))
    return n, d, cert


publica = lambda n: sec(sec(RSA_OID, NULO), der(3, b'\0', sec(der_int(n), der_int(65537))))


# ---------- ZIP y firmas ----------
FECHA = (0, 0x21)  # hora y día fijos: el mismo código da el mismo archivo


def zip_apk(archivos):
    cuerpo, indice = b'', b''
    for nombre, datos, comprimir in archivos:
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        z = c.compress(datos) + c.flush() if comprimir else datos
        n = nombre.encode()
        extra = b'' if comprimir else b'\0' * (-(len(cuerpo) + 30 + len(n)) % 4)
        comun = u16(20, 0x800, 8 if comprimir else 0, *FECHA) + u32(zlib.crc32(datos), len(z), len(datos))
        indice += b'PK\1\2' + u16(20) + comun + u16(len(n), 0, 0, 0, 0) + u32(0, len(cuerpo)) + n
        cuerpo += b'PK\3\4' + comun + u16(len(n), len(extra)) + n + extra + z
    return cuerpo, indice, len(archivos)


def final(n, largo, pos):
    return b'PK\5\6' + u16(0, 0, n, n) + u32(largo, pos) + u16(0)


def firma_v1(archivos, n, d, cert):
    b64 = lambda b: base64.b64encode(hashlib.sha256(b).digest()).decode()

    def bloque(nombre, datos):
        linea, partes = f'Name: {nombre}', []
        while len(linea.encode()) > 70:
            partes.append(linea[:70])
            linea = ' ' + linea[70:]
        return '\r\n'.join(partes + [linea, f'SHA-256-Digest: {b64(datos)}', '', '']).encode()
    bloques = [(a[0], bloque(a[0], a[1])) for a in archivos]
    mf = b'Manifest-Version: 1.0\r\nCreated-By: 1.0 (Lautaro)\r\n\r\n' + b''.join(b for _, b in bloques)
    sf = (f'Signature-Version: 1.0\r\nCreated-By: 1.0 (Lautaro)\r\nSHA-256-Digest-Manifest: {b64(mf)}\r\n'
          'X-Android-APK-Signed: 2\r\n\r\n').encode() + b''.join(bloque(nom, b) for nom, b in bloques)
    # emisor y número de serie salen del propio certificado
    def leer(b, o):
        n1 = b[o + 1]
        if n1 < 128:
            return o + 2, o + 2 + n1
        k = n1 & 127
        ini = o + 2 + k
        return ini, ini + int.from_bytes(b[o + 2:ini], 'big')
    o = leer(cert, leer(cert, 0)[0])[0]
    if cert[o] == 0xa0:
        o = leer(cert, o)[1]
    fin_serie = leer(cert, o)[1]
    serie = cert[o:fin_serie]
    o = leer(cert, fin_serie)[1]
    emisor = cert[o:leer(cert, o)[1]]
    firmante = sec(der_int(1), sec(emisor, serie), sec(SHA256_OID, NULO), sec(RSA_OID, NULO), der(4, firmar(sf, n, d)))
    rsa = sec(FIRMA_OID, der(0xa0, sec(der_int(1), der(0x31, sec(SHA256_OID, NULO)), sec(DATOS_OID), der(0xa0, cert), der(0x31, firmante))))
    return [('META-INF/MANIFEST.MF', mf, True), ('META-INF/CERT.SF', sf, True), ('META-INF/CERT.RSA', rsa, True)]


def firma_v2(cuerpo, indice, cuantos, n, d, cert):
    cola = final(cuantos, len(indice), len(cuerpo))
    huellas = b''
    total = 0
    for parte in (cuerpo, indice, cola):
        for i in range(0, len(parte), 1 << 20):
            t = parte[i:i + (1 << 20)]
            huellas += hashlib.sha256(b'\xa5' + u32(len(t)) + t).digest()
            total += 1
    resumen = hashlib.sha256(b'\x5a' + u32(total) + huellas).digest()
    con = lambda b: u32(len(b)) + b
    RSA_V15 = 0x0103
    # el atributo 0xbeeff00d no hace falta: solo se declaran v1 y v2
    datos = con(con(u32(RSA_V15) + con(resumen))) + con(con(cert)) + con(b'')
    firmante = con(datos) + con(con(u32(RSA_V15) + con(firmar(datos, n, d)))) + con(publica(n))
    valor = con(con(firmante))
    par = struct.pack('<QI', 4 + len(valor), 0x7109871a) + valor
    largo = struct.pack('<Q', len(par) + 24)
    return largo + par + largo + b'APK Sig Block 42'


def main():
    n, d, cert = clave()
    clasico, fondo, frente = iconos()
    adaptable = xml(('adaptive-icon', {}, [('background', {'drawable': (REF, 0x7f010001)}, []), ('foreground', {'drawable': (REF, 0x7f010002)}, [])]))
    archivos = [
        ('AndroidManifest.xml', manifiesto(), True), ('classes.dex', dex(), True), ('resources.arsc', tabla_recursos(), False),
        ('res/icon.png', clasico, False), ('res/icon.xml', adaptable, True), ('res/fondo.png', fondo, False),
        ('res/frente.png', frente, False), ('assets/index.html', (RAIZ / 'index.html').read_bytes(), True)]
    cuerpo, indice, cuantos = zip_apk(archivos + firma_v1(archivos, n, d, cert))
    bloque = firma_v2(cuerpo, indice, cuantos, n, d, cert)
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_bytes(cuerpo + bloque + indice + final(cuantos, len(indice), len(cuerpo) + len(bloque)))
    print(f'{SALIDA.name}: {SALIDA.stat().st_size} bytes, versión {VERSION}')


if __name__ == '__main__':
    main()
