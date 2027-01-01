"""Prueba de humo con docker compose levantado: un cliente compra por transferencia y el pedido recorre todo el flujo.

Uso:
    python scripts/prueba_docker.py                       (lee ADMIN_EMAIL y ADMIN_PASSWORD del entorno)
    python scripts/prueba_docker.py --limpiar-anteriores  (borra productos y usuarios de prueba de corridas antiguas)

Todo lo que crea la prueba (productos y usuarios) se borra al terminar, aunque falle.
Los pedidos quedan como historial: pedidos_ms no permite borrarlos.
"""
import atexit
import os
import quopri
import re
import subprocess
import sys
import time
import unicodedata

import requests

TIENDA, AUTH, PRODUCTOS = 'http://localhost:8080', 'http://localhost:8084', 'http://localhost:8085'


def esperar(url):
    for _ in range(90):
        try:
            if requests.get(url, timeout=3).status_code < 500:
                return
        except requests.RequestException:
            pass
        time.sleep(2)
    sys.exit(f'No respondió: {url}')


def correos_en_logs():
    """Los correos que la tienda escribió en sus logs, legibles.

    Desde Django 6.0 el cuerpo sale en quoted-printable: las tildes quedan como =C3=A9 y las líneas
    largas se cortan con un '=' al final, partiendo los enlaces. Se quita el prefijo de docker y se decodifica."""
    logs = subprocess.run(['docker', 'compose', 'logs', '--no-log-prefix', '--since', '5m', 'fronted'],
                          capture_output=True, text=True).stdout
    return quopri.decodestring(logs.encode()).decode('utf-8', errors='replace')


def token(email, clave):
    r = requests.post(f'{AUTH}/api/auth/login', json={'email': email, 'password': clave}, timeout=10)
    r.raise_for_status()
    return r.json()['token']


def sesion(email, clave):
    s = requests.Session()
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', s.get(f'{TIENDA}/iniciar_sesion/').text)[1]
    r = s.post(f'{TIENDA}/iniciar_sesion/', data={'email': email, 'password': clave, 'csrfmiddlewaretoken': csrf},
               headers={'Referer': TIENDA})
    assert r.url.rstrip('/') == TIENDA, f'No pudo iniciar sesión {email}'
    s.headers.update({'X-CSRFToken': s.cookies['csrftoken'], 'Referer': TIENDA})
    return s


# Lo que crea esta corrida, para borrarlo al final
creados = {'productos': [], 'usuarios': []}
PRODUCTO_DE_PRUEBA = re.compile(r'^(Martillo de prueba|Taladro \d{9,})$')
USUARIO_DE_PRUEBA = re.compile(r'^(cliente|contador2?|bodeguero|vendedor)(\.\d+)?@prueba\.cl$')


def borrar(token_admin, productos, correos):
    cabecera = {'Authorization': f'Bearer {token_admin}'}
    for id_producto in productos:
        requests.delete(f'{PRODUCTOS}/productos/{id_producto}', headers=cabecera, timeout=10)
    if correos:
        for u in requests.get(f'{AUTH}/api/auth/usuarios', headers=cabecera, timeout=10).json():
            if u['email'] in correos:
                requests.delete(f"{AUTH}/api/auth/usuarios/{u['id']}", headers=cabecera, timeout=10)


def limpiar_corrida():
    try:
        borrar(token(os.environ['ADMIN_EMAIL'], os.environ['ADMIN_PASSWORD']), creados['productos'], creados['usuarios'])
        print(f"Limpieza: {len(creados['productos'])} productos y {len(creados['usuarios'])} usuarios de prueba borrados")
    except (requests.RequestException, KeyError, ValueError) as exc:
        print('No se pudo limpiar lo creado por la prueba:', exc)


def limpiar_anteriores():
    """Borra lo que dejaron corridas antiguas de este script (antes no se limpiaba)."""
    admin_token = token(os.environ['ADMIN_EMAIL'], os.environ['ADMIN_PASSWORD'])
    productos = [p for p in requests.get(f'{PRODUCTOS}/productos', timeout=10).json() if PRODUCTO_DE_PRUEBA.match(p.get('nombre') or '')]
    usuarios = [u for u in requests.get(f'{AUTH}/api/auth/usuarios', headers={'Authorization': f'Bearer {admin_token}'},
                                        timeout=10).json()
                if USUARIO_DE_PRUEBA.match(u['email']) and u['email'] != os.environ['ADMIN_EMAIL']]
    for p in productos:
        print('  producto:', p['id'], p['nombre'])
    for u in usuarios:
        print('  usuario:', u['email'])
    borrar(admin_token, [p['id'] for p in productos], {u['email'] for u in usuarios})
    print(f'Borrados {len(productos)} productos y {len(usuarios)} usuarios de prueba antiguos.')


def paso(s, ruta):
    html = s.post(f'{TIENDA}/{ruta}/').text
    assert 'alert-success' in html, f'Falló {ruta}'


for url in (f'{TIENDA}/', f'{PRODUCTOS}/productos', f'{AUTH}/api/auth/login'):
    esperar(url)

if '--limpiar-anteriores' in sys.argv:
    limpiar_anteriores()
    sys.exit(0)
atexit.register(limpiar_corrida)

admin = token(os.environ['ADMIN_EMAIL'], os.environ['ADMIN_PASSWORD'])
campos = {'nombre': 'Martillo de prueba', 'precio': '10000', 'stock': '5', 'estado': 'activo', 'categoriaId': '1'}
r = requests.post(f'{PRODUCTOS}/productos', headers={'Authorization': f'Bearer {admin}'}, timeout=10,
                  files={k: (None, v) for k, v in campos.items()})  # el controlador recibe multipart/form-data
r.raise_for_status()
producto = r.json()['id']
creados['productos'].append(producto)
print('Producto creado por el administrador:', producto)

# Usuarios nuevos en cada corrida: la prueba no depende de cuentas que alguien pudo cambiar
clave, corrida = 'Prueba.Docker.2026', int(time.time())
correo = {rol: f'{rol}.{corrida}@prueba.cl' for rol in ('cliente', 'contador', 'bodeguero', 'vendedor')}
creados['usuarios'] += [*correo.values(), f'contador2.{corrida}@prueba.cl']
for rol, email in correo.items():
    r = requests.post(f'{AUTH}/api/auth/registro', timeout=10, json={'email': email, 'password': clave, 'nombre': rol.title(),
                                                                     'newsletter': rol == 'cliente'})
    assert r.status_code == 200, r.text
usuarios = requests.get(f'{AUTH}/api/auth/usuarios', headers={'Authorization': f'Bearer {admin}'}, timeout=10).json()
for u in usuarios:
    rol = u['email'].split('.')[0].upper()
    if u['email'] in correo.values() and rol in ('CONTADOR', 'BODEGUERO', 'VENDEDOR'):
        requests.put(f"{AUTH}/api/auth/usuarios/{u['id']}", headers={'Authorization': f'Bearer {admin}'}, timeout=10,
                     json={'email': u['email'], 'nombre': u['nombre'], 'rol': rol}).raise_for_status()

# El admin crea a alguien del personal: queda con una clave temporal que debe cambiar
r = requests.post(f'{AUTH}/api/auth/usuarios', headers={'Authorization': f'Bearer {admin}'}, timeout=10,
                  json={'email': f'contador2.{corrida}@prueba.cl', 'password': clave, 'nombre': 'Contador 2', 'rol': 'CONTADOR'})
assert r.status_code == 201, r.text
r = requests.post(f'{AUTH}/api/auth/login', json={'email': f'contador2.{corrida}@prueba.cl', 'password': clave}, timeout=10)
assert r.json()['rol'] == 'CONTADOR' and r.json()['cambiar_clave'] is True, r.text
print('El admin crea personal con clave temporal: OK')

cliente = sesion(correo['cliente'], clave)

# Webpay: el pedido pide un token real al ambiente de integración de Transbank
r = cliente.post(f'{TIENDA}/webpay_checkout/', json={'carrito': [{'id': producto, 'cantidad': 1}]})
assert r.status_code == 200, f'Webpay no respondió: {r.text}'
assert 'webpay3gint.transbank.cl' in r.json()['webpay_url'] and r.json()['token'], r.text
print('Webpay entrega el token de pago (ambiente de integración de Transbank): OK')
r = cliente.post(f'{TIENDA}/pedido_transferencia/', json={'carrito': [{'id': producto, 'cantidad': 2, 'precio_unitario': 1}]})
datos = r.json()
assert r.status_code == 200 and float(datos['total']) == 20000, datos
pedido = datos['id']
print('Pedido', pedido, 'por', datos['total'], '(el precio enviado por el navegador se ignoró)')

paso(sesion(correo['contador'], clave), f'confirmar_pago/{pedido}')
bodeguero = sesion(correo['bodeguero'], clave)
paso(bodeguero, f'preparar_pedido/{pedido}')
paso(bodeguero, f'entregar_a_vendedor/{pedido}')
paso(sesion(correo['vendedor'], clave), f'despachar_pedido/{pedido}')
paso(sesion(correo['contador'], clave), f'registrar_entrega/{pedido}')

stock = requests.get(f'{PRODUCTOS}/productos/{producto}', timeout=10).json()['stock']
assert stock == 3, stock
assert 'entregado' in cliente.get(f'{TIENDA}/pedidos/').text
assert requests.get(f'{TIENDA}/static/js/carrito.js', timeout=10).status_code == 200
vendedor = sesion(correo['vendedor'], clave)
assert 'Martillo de prueba' in vendedor.get(f'{TIENDA}/bodega/').text, 'El vendedor no ve el stock en bodega'
r = cliente.post(f'{TIENDA}/contacto/', data={'nombre': 'Cliente', 'email': correo['cliente'],
                                             'asunto': f'Consulta {corrida}', 'mensaje': '¿Tienen más martillos?'})
assert 'Recibimos tu mensaje' in r.text, 'No se pudo enviar el formulario de contacto'
assert f'Consulta {corrida}' in vendedor.get(f'{TIENDA}/mensajes/').text, 'El vendedor no ve el mensaje'
if os.environ.get('ADMIN_RUT'):
    # Administrador del caso: usuario sale del nombre y la clave inicial es el RUT
    nombre = unicodedata.normalize('NFD', os.environ['ADMIN_NOMBRE']).encode('ascii', 'ignore').decode().lower()
    usuario_admin = re.sub(r'[^a-z0-9]+', '.', nombre).strip('.')
    r = requests.post(f'{AUTH}/api/auth/login', json={'email': usuario_admin, 'password': os.environ['ADMIN_RUT']}, timeout=10)
    if r.status_code == 200:
        assert r.json()['cambiar_clave'] is True, 'El admin con RUT debería tener que cambiar su clave'
        bloqueado = requests.get(f'{AUTH}/api/auth/usuarios', headers={'Authorization': f"Bearer {r.json()['token']}"}, timeout=10)
        assert bloqueado.status_code == 403, 'Con la clave inicial no debería poder administrar'
        print(f'Admin {usuario_admin} entra con su RUT y debe cambiar la clave: OK')
    else:
        print(f'Admin {usuario_admin} ya cambió su clave inicial (no se prueba el RUT)')
# Inventario por la tienda: el navegador nunca llama a productos ni ve el token
admin_tienda = sesion(os.environ['ADMIN_EMAIL'], os.environ['ADMIN_PASSWORD'])
r = admin_tienda.post(f'{TIENDA}/api/productos/', files={k: (None, v) for k, v in {**campos, 'nombre': f'Taladro {corrida}'}.items()})
assert r.status_code in (200, 201), f'El admin no pudo crear un producto por la tienda: {r.status_code} {r.text[:200]}'
creados['productos'].append(r.json()['id'])
assert f'Taladro {corrida}' in requests.get(f'{TIENDA}/api/productos/', timeout=10).text
assert cliente.post(f'{TIENDA}/api/productos/', files={'nombre': (None, 'x')}).status_code == 403
print('Inventario por la tienda, con permisos por rol: OK')
reporte = admin_tienda.get(f'{TIENDA}/reportes/')
assert 'Reportes de ventas' in reporte.text and 'No se pudo obtener' not in reporte.text, 'El admin no ve los reportes'
assert cliente.get(f'{TIENDA}/reportes/', allow_redirects=False).status_code == 302, 'Un cliente no debería ver reportes'
csv = admin_tienda.get(f'{TIENDA}/reportes/', params={'formato': 'csv'})
assert csv.headers.get('Content-Type', '').startswith('text/csv') and 'Martillo de prueba' in csv.text, csv.text[:200]
print('Reportes de ventas para el admin (con descarga CSV): OK')
r = requests.put(f'{PRODUCTOS}/productos/{producto}', headers={'Authorization': f'Bearer {admin}'}, timeout=10,
                 files={k: (None, v) for k, v in {**campos, 'precio': '12000'}.items()})
r.raise_for_status()
historial = admin_tienda.get(f'{TIENDA}/inventario/{producto}/precios/').text
assert 'Precio inicial' in historial and '$12.000' in historial and '+20.0 %' in historial, 'Falta el cambio de precio'
print('Historial de precios (quién cambió el precio y cuándo): OK')

# Newsletter: solo con el correo en los logs, para no escribirle a suscriptores reales
if os.environ.get('EMAIL_HOST'):
    print('Newsletter: se omite porque hay un SMTP real configurado')
else:
    def enviar_formulario(sesion_http, ruta, datos):
        token_csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', sesion_http.get(f'{TIENDA}{ruta}').text)[1]
        return sesion_http.post(f'{TIENDA}{ruta}', data={**datos, 'csrfmiddlewaretoken': token_csrf},
                                headers={'Referer': TIENDA})
    boletin = {'asunto': f'Ofertas {corrida}', 'mensaje': 'Prueba automática del newsletter.', 'accion': 'vista_previa'}
    previa = enviar_formulario(admin_tienda, '/newsletter/', boletin).text
    cantidad = re.search(r'name="confirmar" value="(\d+)"', previa)[1]
    r = enviar_formulario(admin_tienda, '/newsletter/', {**boletin, 'accion': 'enviar', 'confirmar': cantidad})
    assert f'Newsletter enviado a {cantidad}' in r.text, r.text[:300]
    bajas = []
    for _ in range(10):
        logs = correos_en_logs()
        bloque = logs[logs.rfind(f"To: {correo['cliente']}"):]
        bajas = re.findall(r'(/newsletter/baja/[^/\s]+/)', bloque)
        if bajas:
            break
        time.sleep(1)
    assert bajas, 'El newsletter del cliente no apareció en los logs'
    r = enviar_formulario(requests.Session(), bajas[0], {})
    assert 'ya no recibirá más correos' in r.text, r.text[:300]
    print(f"Newsletter a {cantidad} suscriptor{'' if cantidad == '1' else 'es'} y baja con el enlace del correo: OK")

# Recuperar la contraseña: sin SMTP en el .env, el correo queda en los logs de la tienda
assert requests.post(f'{AUTH}/api/auth/recuperar', json={'email': correo['cliente']}, timeout=10).status_code == 403
if os.environ.get('EMAIL_HOST'):
    print('Recuperar contraseña: se omite porque hay un SMTP real configurado')
else:
    anonimo = requests.Session()
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', anonimo.get(f'{TIENDA}/recuperar-clave/').text)[1]
    r = anonimo.post(f'{TIENDA}/recuperar-clave/', data={'email': correo['cliente'], 'csrfmiddlewaretoken': csrf},
                     headers={'Referer': TIENDA})
    if 'Ya pediste varios enlaces' in r.text:
        print('Recuperar contraseña: se omite (ya se pidieron 5 enlaces en la última hora desde este equipo)')
    else:
        assert 'Si el correo corresponde a una cuenta' in r.text, r.text[:300]
        enlaces = []
        for _ in range(10):  # El correo tarda un instante en aparecer en los logs
            logs = correos_en_logs()
            enlaces = re.findall(r'(/restablecer/[A-Za-z0-9_-]{30,}/)', logs)
            if enlaces:
                break
            time.sleep(1)
        assert enlaces, 'El correo de recuperación no apareció en los logs de fronted'
        ruta = enlaces[-1]
        csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', anonimo.get(f'{TIENDA}{ruta}').text)[1]
        nueva = 'Recuperada.Docker.2026'
        r = anonimo.post(f'{TIENDA}{ruta}', data={'nueva': nueva, 'confirmar': nueva, 'csrfmiddlewaretoken': csrf},
                         headers={'Referer': TIENDA})
        assert 'tu contraseña cambió' in r.text, r.text[:300]
        assert requests.post(f'{AUTH}/api/auth/login', json={'email': correo['cliente'], 'password': clave},
                             timeout=10).status_code == 401, 'La clave antigua debería dejar de servir'
        sesion(correo['cliente'], nueva)
        r = anonimo.post(f'{TIENDA}{ruta}', data={'nueva': 'Otra.Docker.2026', 'confirmar': 'Otra.Docker.2026',
                                                  'csrfmiddlewaretoken': csrf}, headers={'Referer': TIENDA})
        assert 'ya venció' in r.text, 'El enlace debería servir una sola vez'
        print('Recuperar contraseña por correo (enlace de un solo uso): OK')
print('Flujo completo con Docker: OK. Stock final:', stock)
