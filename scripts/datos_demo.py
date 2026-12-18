"""Carga un catálogo de ejemplo en FERREMAS, con fotos, para ver la tienda con contenido.

Uso, con docker compose levantado y el .env cargado (set -a; . ./.env; set +a):
    python3 scripts/datos_demo.py                 (catálogo)
    python3 scripts/datos_demo.py --con-usuarios  (catálogo y una cuenta por rol para probar)

Entra como el administrador de ADMIN_EMAIL y ADMIN_PASSWORD y crea los productos con la API de productos.
Se puede correr varias veces: si un producto con el mismo código ya existe, lo deja como está.
"""
import os
import secrets
import sys
from pathlib import Path

import requests

AUTH = os.environ.get('AUTH_URL', 'http://localhost:8084')
PRODUCTOS = os.environ.get('PRODUCTOS_URL', 'http://localhost:8085')
IMAGENES = Path(__file__).resolve().parent.parent / 'fronted' / 'ferremas_app' / 'static' / 'imagenes'

# Categorías: las mismas ids que usa el inventario (crud.js)
MARTILLOS, DESTORNILLADORES, LLAVES, TALADROS, SIERRAS, LIJADORAS = 1, 2, 3, 4, 5, 6
PINTURAS, BARNICES, ACCESORIOS, MEDICION, ELECTRICAS = 10, 11, 16, 19, 21

# codigo, nombre, categoría, marca, modelo, precio, stock, imagen, extras
CATALOGO = [
    ('FER-10001', 'Martillo de garra 16 oz', MARTILLOS, 'Stanley', 'STHT51512', 12990, 40, 'Martillo_de_Garra.png',
     {'destacado': True, 'descripcion': 'Martillo de garra curva con mango antivibración, para clavar y sacar clavos.'}),
    ('FER-10002', 'Martillo carpintero uña recta', MARTILLOS, 'Truper', 'MOC-20F', 9990, 25, 'Martillo_uper.jpeg',
     {'descripcion': 'Uña recta, mango con doble inyección y alojamiento imantado para clavos.'}),
    ('FER-10003', 'Set alicate y destornilladores 3 piezas', DESTORNILLADORES, 'Bahco', '2101S', 18490, 15,
     'herramienta_manual1.jpg', {'descripcion': 'Alicate universal y destornilladores paleta y cruz.'}),
    ('FER-10004', 'Juego de llaves combinadas 12 piezas', LLAVES, 'Bahco', '111M/12T', 45990, 8, 'herramienta_manual2.jpg',
     {'oferta': True, 'precioOferta': 39990, 'descripcion': 'Medidas de 8 a 19 mm, con estuche enrollable.'}),
    ('FER-10005', 'Llave combinada 13 mm', LLAVES, 'Stanley', 'STMT72816', 3490, 60, 'herramienta_manual4.jpg',
     {'descripcion': 'Boca abierta y corona de 12 puntas, acero cromo vanadio.'}),
    # El taladro del ejemplo de la API del encargo
    ('FER-12345', 'Taladro percutor Bosch', TALADROS, 'Bosch', 'BOS-67890', 89090, 12, 'taladro.jpeg',
     {'destacado': True, 'descripcion': 'Taladro percutor de 650 W con mandril de 13 mm.'}),
    ('FER-10006', 'Taladro percutor inalámbrico 12 V', TALADROS, 'Makita', 'HP333D', 109990, 6, 'taladro inalambrico.jpeg',
     {'oferta': True, 'precioOferta': 94990, 'destacado': True, 'descripcion': 'Con dos baterías de 12 V y cargador.'}),
    ('FER-10007', 'Sierra circular 7 1/4"', SIERRAS, 'DeWalt', 'DWE575', 129990, 5, 'sierra.jpeg',
     {'descripcion': 'Motor de 1.600 W, corte a 45° y 90°.'}),
    ('FER-10008', 'Sierra caladora 500 W', SIERRAS, 'Bosch', 'GST 700', 54990, 9, 'herramienta_electrica1.jpg',
     {'descripcion': 'Corte en madera hasta 70 mm, con velocidad variable.'}),
    ('FER-10009', 'Lijadora orbital 1/4 de hoja', LIJADORAS, 'Bosch', 'GSS 140', 49990, 3, 'herramienta_electrica2.jpg',
     {'descripcion': 'Para acabados finos en madera, metal y pintura.'}),
    ('FER-10010', 'Esmeril angular 4 1/2"', ELECTRICAS, 'Bosch', 'GWS 700', 42990, 14, 'herramienta_electrica3.jpg',
     {'descripcion': 'Esmeril de 710 W con mango lateral y protector.'}),
    ('FER-10011', 'Minitorno con 35 accesorios', ELECTRICAS, 'Dremel', '4000', 99990, 4, 'dremel1.png',
     {'destacado': True, 'descripcion': 'Velocidad variable, con maletín y accesorios para cortar, lijar y pulir.'}),
    ('FER-10012', 'Demoledor eléctrico 1.500 W', ELECTRICAS, 'Cango', 'DH-65', 289990, 0, 'cango.jpeg',
     {'descripcion': 'Para demolición de hormigón y albañilería.'}),
    ('FER-10013', 'Esmalte al agua Ultra Cover amarillo 1/4 gl', PINTURAS, 'Rust-Oleum', 'Ultra Cover', 11990, 30,
     'pintura3.jpg', {'unidadMedida': '946 ml', 'color': 'Amarillo', 'descripcion': 'Esmalte acrílico brillante, interior y exterior.'}),
    ('FER-10014', 'Esmalte al agua Ultra Cover verde 1/4 gl', PINTURAS, 'Rust-Oleum', 'Ultra Cover', 11990, 22,
     'pintura4.jpg', {'unidadMedida': '946 ml', 'color': 'Verde', 'descripcion': 'Esmalte acrílico brillante, interior y exterior.'}),
    ('FER-10015', 'Imprimante anticorrosivo gris 1/4 gl', PINTURAS, 'Rust-Oleum', 'Ultra Cover', 13490, 18, 'pintura8.jpg',
     {'unidadMedida': '946 ml', 'color': 'Gris', 'oferta': True, 'precioOferta': 10990,
      'descripcion': 'Protege superficies metálicas antes de pintar.'}),
    ('FER-10016', 'Pintura pizarra transparente', PINTURAS, 'Rust-Oleum', 'Chalkboard', 15990, 7, 'pintura12.jpg',
     {'unidadMedida': '887 ml', 'descripcion': 'Convierte cualquier superficie en una pizarra.'}),
    ('FER-10017', 'Barniz poliuretano interior brillante', BARNICES, 'Varathane', 'Poliuretano', 16990, 20, 'pintura1.png',
     {'unidadMedida': '946 ml', 'descripcion': 'Resistente a la abrasión, de secado rápido.'}),
    ('FER-10018', 'Barniz poliuretano exterior satinado', BARNICES, 'Varathane', 'Poliuretano', 18490, 11, 'pintura10.png',
     {'unidadMedida': '946 ml', 'descripcion': 'Con protección UV para madera exterior.'}),
    ('FER-10019', 'Brocha de cerdas naturales 2"', ACCESORIOS, 'Tumi', 'B-2', 1990, 120, 'brocha2.jpg',
     {'descripcion': 'Para esmaltes, barnices y aceites.'}),
    ('FER-10020', 'Set rodillo, bandeja y brocha', ACCESORIOS, 'Tumi', 'K-9', 7990, 35, 'rodillo1.jpg',
     {'oferta': True, 'precioOferta': 6490, 'descripcion': 'Rodillo de 9", bandeja plástica y brocha de 2".'}),
    ('FER-10021', 'Termómetro infrarrojo', MEDICION, 'Bosch', 'GIS 1000 C', 219990, 4, 'medicion2.jpg',
     {'descripcion': 'Mide temperatura de superficie y del ambiente, con pantalla a color.'}),
    ('FER-10022', 'Cámara termográfica', MEDICION, 'Bosch', 'GTC 400 C', 649990, 2, 'medicion3.jpg',
     {'destacado': True, 'descripcion': 'Detecta fugas de calor y humedad.'}),
    ('FER-10023', 'Trípode para nivel láser', MEDICION, 'Bosch', 'BT 150', 59990, 10, 'medicion4.jpg',
     {'descripcion': 'Altura ajustable de 55 a 157 cm.'}),
]


# Una cuenta por rol. Las crea el admin, así que la clave es temporal: se cambia en el primer inicio de sesión.
USUARIOS_DEMO = [('Vero', 'Vendedora', 'vendedor@ferremas.cl', 'VENDEDOR'),
                 ('Bruno', 'Bodeguero', 'bodeguero@ferremas.cl', 'BODEGUERO'),
                 ('Carla', 'Contadora', 'contador@ferremas.cl', 'CONTADOR'),
                 ('Camilo', 'Cliente', 'cliente@ferremas.cl', 'CLIENTE')]


def crear_usuarios(cabecera):
    # Clave temporal al azar en cada corrida: nadie la conoce de antemano y se cambia al entrar
    clave = f"Demo.{secrets.token_hex(3)}"
    nuevos = []
    for nombre, apellido, email, rol in USUARIOS_DEMO:
        r = requests.post(f'{AUTH}/api/auth/usuarios', headers=cabecera, timeout=10,
                          json={'nombre': nombre, 'apellido': apellido, 'email': email, 'password': clave, 'rol': rol})
        if r.status_code == 409:
            print(f'  ya existe: {email} (su clave no cambia)')
        elif r.status_code == 201:
            nuevos.append((rol, email))
        else:
            sys.exit(f'No se pudo crear {email}: {r.status_code} {r.text[:200]}')
    if nuevos:
        print('\nCuentas para probar (la clave es temporal: se pide cambiarla en el primer inicio de sesión):')
        for rol, email in nuevos:
            print(f'  {rol:<10} {email:<24} clave: {clave}')


def main():
    try:
        r = requests.post(f'{AUTH}/api/auth/login', timeout=10,
                          json={'email': os.environ['ADMIN_EMAIL'], 'password': os.environ['ADMIN_PASSWORD']})
    except KeyError:
        sys.exit('Faltan ADMIN_EMAIL y ADMIN_PASSWORD. Carga el .env con: set -a; . ./.env; set +a')
    if r.status_code != 200:
        sys.exit(f'No se pudo entrar como administrador ({r.status_code}).')
    cabecera = {'Authorization': f"Bearer {r.json()['token']}"}

    existentes = {p.get('codigoBarras') for p in requests.get(f'{PRODUCTOS}/productos', timeout=30).json()}
    creados = 0
    for codigo, nombre, categoria, marca, modelo, precio, stock, imagen, extras in CATALOGO:
        if codigo in existentes:
            print(f'  ya existe: {codigo} {nombre}')
            continue
        campos = {'codigoBarras': codigo, 'nombre': nombre, 'categoriaId': categoria, 'marca': marca, 'modelo': modelo,
                  'precio': precio, 'stock': stock, 'estado': 'activo', 'proveedor': 'Distribuidora FERREMAS',
                  'ubicacion': 'Bodega central', **extras}
        partes = [(k, (None, str(v).lower() if isinstance(v, bool) else str(v))) for k, v in campos.items()]
        archivo = IMAGENES / imagen
        partes.append(('imagen', (archivo.name, archivo.read_bytes())))
        r = requests.post(f'{PRODUCTOS}/productos', headers=cabecera, files=partes, timeout=30)
        if r.status_code not in (200, 201):
            sys.exit(f'No se pudo crear {nombre}: {r.status_code} {r.text[:200]}')
        creados += 1
        print(f'  creado: {codigo} {nombre}')
    print(f'Catálogo de ejemplo listo: {creados} productos nuevos, {len(CATALOGO) - creados} ya estaban.')
    if '--con-usuarios' in sys.argv:
        crear_usuarios(cabecera)


if __name__ == '__main__':
    main()
