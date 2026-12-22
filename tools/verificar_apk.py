"""Comprueba el APK terminado sin usar el código que lo construye."""
import base64, hashlib, struct, sys, zipfile, zlib
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
RAIZ = Path(__file__).resolve().parent.parent
RUTA = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / 'descargas' / 'Lautaro-Joven-Libertador.apk'
b = RUTA.read_bytes()
z = zipfile.ZipFile(RUTA)
fallas = []
def ok(nombre, cierto):
    print(('bien  ' if cierto else 'FALLA ') + nombre)
    if not cierto: fallas.append(nombre)

def tlv(d, o=0):
    n = d[o + 1]; i = o + 2
    if n > 127: k = n & 127; n = int.from_bytes(d[i:i + k], 'big'); i += k
    return d[o], i, i + n
def hijos(d, o=0):
    _, i, f = tlv(d, o); r = []
    while i < f: e, a, c = tlv(d, i); r.append((e, d[i:c], d[a:c])); i = c
    return r
def rsa(spki, firma, datos):
    bits = hijos(spki)[1][2][1:]; n, e = [int.from_bytes(h[2], 'big') for h in hijos(bits)]
    m = pow(int.from_bytes(firma, 'big'), e, n).to_bytes((n.bit_length() + 7) // 8, 'big')
    fin = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(datos).digest()
    return m == b'\0\1' + b'\xff' * (len(m) - len(fin) - 3) + b'\0' + fin

# ZIP
ok('ZIP íntegro', z.testzip() is None)
ok('página del juego igual a index.html', z.read('assets/index.html') == (RAIZ / 'index.html').read_bytes())
for i in z.infolist():
    if i.compress_type == 0:
        n, e = struct.unpack_from('<HH', b, i.header_offset + 26)
        ok(f'{i.filename} alineado a 4', (i.header_offset + 30 + n + e) % 4 == 0)
ok('resources.arsc sin comprimir (Android 11+)', z.getinfo('resources.arsc').compress_type == 0)

# DEX
d = z.read('classes.dex'); u = lambda o: struct.unpack_from('<I', d, o)[0]; h = lambda o: struct.unpack_from('<H', d, o)[0]
ok('DEX: suma y huella', u(8) == zlib.adler32(d[12:]) and d[12:32] == hashlib.sha1(d[32:]).digest() and u(32) == len(d))
def leb(o):
    r = s = 0
    while True:
        x = d[o]; o += 1; r |= (x & 127) << s; s += 7
        if x < 128: return r, o
S = []
for i in range(u(56)):
    n, o = leb(u(u(60) + 4 * i)); t = d[o:d.index(0, o)].decode(); S.append(t); assert len(t) == n
T = [u(u(68) + 4 * i) for i in range(u(64))]
def lista(o): return [h(o + 4 + 2 * k) for k in range(u(o))] if o else []
P = [(u(u(76) + 12 * i + 4), lista(u(u(76) + 12 * i + 8)), S[u(u(76) + 12 * i)]) for i in range(u(72))]
M = [(h(u(92) + 8 * i), u(u(92) + 8 * i + 4), h(u(92) + 8 * i + 2)) for i in range(u(88))]
ok('DEX: tablas en orden', S == sorted(set(S)) and T == sorted(set(T)) and [p[:2] for p in P] == sorted(p[:2] for p in P) and M == sorted(set(M)))
corto = lambda t: 'L' if S[T[t]][0] == 'L' else S[T[t]]
ok('DEX: firmas cortas', all(c == corto(r) + ''.join(map(corto, a)) for r, a, c in P))
m = u(52); mapa = [struct.unpack_from('<HHII', d, m + 4 + 12 * i) for i in range(u(m))]
ok('DEX: mapa en orden', [x[3] for x in mapa] == sorted({x[3] for x in mapa}) and all(x[3] < len(d) for x in mapa))
clase = u(100); p = u(clase + 24); cuatro = []
for _ in range(4): v, p = leb(p); cuatro.append(v)
ANCHO = {0x0c: 1, 0x0e: 1, 0x12: 1, 0x13: 2, 0x1a: 2, 0x22: 2, 0x38: 2, 0x6e: 3, 0x6f: 3, 0x70: 3}
idx = 0; vistos = []
for k in range(cuatro[2] + cuatro[3]):
    if k == cuatro[2]: idx = 0
    a, p = leb(p); idx += a; acc, p = leb(p); c, p = leb(p)
    regs, ent, sal, tam = h(c), h(c + 2), h(c + 4), u(c + 12)
    clase_m, nom, pr = M[idx]; bien = c % 4 == 0 and ent == 1 + len(P[pr][1]); o = 0; inicios = set(); saltos = []; pasos = []
    tipos = {regs - ent: S[T[clase_m]]}
    for q, t in enumerate(P[pr][1]): tipos[regs - ent + 1 + q] = S[T[t]]
    previo = None
    while o < tam:
        inicios.add(o); w = h(c + 16 + 2 * o); op = w & 255
        if op in (0x6e, 0x6f, 0x70):
            n = w >> 12; meta = M[h(c + 18 + 2 * o)]; r = h(c + 20 + 2 * o); r = [r >> 4 * q & 15 for q in range(n)]
            bien &= n <= sal and n == 1 + len(P[meta[2]][1]) and all(q in tipos for q in r)
            quiere = [S[T[meta[0]]]] + [S[T[t]] for t in P[meta[2]][1]]
            sube = {S[T[clase_m]]: 'Landroid/app/Activity;', 'Landroid/webkit/WebView;': 'Landroid/view/View;'}
            for q, t in zip(r, quiere):
                y = tipos[q]; bien &= y == t or sube.get(y) == t or (t == 'Landroid/content/Context;' and y == S[T[clase_m]]) or (y == 'num' and t in 'ZI')
            previo = S[T[P[meta[2]][0]]]; pasos.append(S[meta[1]])
        elif op == 0x0c: tipos[w >> 8] = previo; bien &= previo[0] == 'L'
        elif op in (0x12,): tipos[w >> 8 & 15] = 'num'
        elif op == 0x13: tipos[w >> 8] = 'num'
        elif op == 0x1a: tipos[w >> 8] = 'Ljava/lang/String;'; pasos.append(S[h(c + 18 + 2 * o)])
        elif op == 0x22: tipos[w >> 8] = S[T[h(c + 18 + 2 * o)]]
        elif op == 0x38: saltos.append(o + h(c + 18 + 2 * o)); bien &= tipos[w >> 8] == 'Z'
        o += ANCHO[op]; ultimo = op
    bien &= o == tam and ultimo == 0x0e and all(s in inicios for s in saltos)
    vistos.append(S[nom]); ok(f'DEX: {S[nom]} → {" → ".join(pasos)}', bool(bien))
ok('DEX: métodos esperados', set(vistos) == {'<init>', 'onCreate', 'onBackPressed', 'onWindowFocusChanged'})

# Firma v1
dig = lambda x: base64.b64encode(hashlib.sha256(x).digest()).decode()
mf = z.read('META-INF/MANIFEST.MF'); sf = z.read('META-INF/CERT.SF')
sec = [s for s in mf.replace(b'\r\n ', b'').decode().split('\r\n\r\n')[1:] if s]
ent = {s.split('\r\n')[0][6:]: s.split('Digest: ')[1] for s in sec}
ok('v1: huella de cada archivo', ent == {n: dig(z.read(n)) for n in z.namelist() if not n.startswith('META-INF/')})
crudas = mf.split(b'\r\n\r\n')[1:-1]; huellas = [l.split('Digest: ')[1] for l in sf.decode().split('\r\n\r\n')[1:-1]]
ok('v1: resumen del manifiesto', f'Digest-Manifest: {dig(mf)}\r\n' in sf.decode() and huellas == [dig(c + b'\r\n\r\n') for c in crudas])
pk = hijos(hijos(z.read('META-INF/CERT.RSA'))[1][2]); cert = pk[3][2]; tbs, alg, fir = hijos(cert)
campos = hijos(tbs[1]); spki = campos[6][1]; quien = hijos(pk[4][2])
ok('v1: firma PKCS7', rsa(spki, quien[4][2], sf) and quien[1][2] == campos[3][1] + campos[1][1])
ok('certificado autofirmado', rsa(spki, fir[2][1:], tbs[1]))

# Firma v2
fin = b.rfind(b'PK\5\6'); cd_n, cd = struct.unpack_from('<II', b, fin + 12)
ok('v2: marca', b[cd - 16:cd] == b'APK Sig Block 42')
largo = struct.unpack_from('<Q', b, cd - 24)[0]; ini = cd - largo - 8
v = b[ini + 20:cd - 24]; ok('v2: tamaños', struct.unpack_from('<QQI', b, ini)[0] == largo and struct.unpack_from('<I', b, ini + 16)[0] == 0x7109871a)
def tira(x): n = struct.unpack_from('<I', x)[0]; assert 4 + n <= len(x); return x[4:4 + n], x[4 + n:]
firmante = tira(tira(v)[0])[0]; dat, r = tira(firmante); firmas, r = tira(r); pub, _ = tira(r)
una = tira(firmas)[0]; dgs, r = tira(dat); certs, _ = tira(r)
ok('v2: firma de los datos', struct.unpack_from('<I', una)[0] == 0x103 and rsa(pub, tira(una[4:])[0], dat) and pub == spki and tira(certs)[0] == cert)
eocd = bytearray(b[fin:]); struct.pack_into('<I', eocd, 16, ini)
tr = [p[i:i + 2**20] for p in (b[:ini], b[cd:fin], bytes(eocd)) for i in range(0, len(p), 2**20)]
h2 = hashlib.sha256(b'\x5a' + struct.pack('<I', len(tr)) + b''.join(hashlib.sha256(b'\xa5' + struct.pack('<I', len(t)) + t).digest() for t in tr)).digest()
ok('v2: huella del archivo completo', tira(tira(dgs)[0][4:])[0] == h2)
print('\nAPK correcto' if not fallas else f'\n{len(fallas)} fallas'); sys.exit(bool(fallas))