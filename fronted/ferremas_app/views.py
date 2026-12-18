import csv
import json
from datetime import datetime, timezone
from urllib.parse import urlencode

import jwt
import requests
from django.conf import settings
from django.contrib import messages
from django.core import signing
from django.core.mail import EmailMessage, get_connection, send_mail
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import ContactoForm
from .models import EnvioNewsletter, MensajeContacto, RegistroAuditoria
from .seguridad import (
    LIMITE_CAMBIO_CLAVE,
    LIMITE_CONTACTO,
    LIMITE_LOGIN,
    LIMITE_RECUPERAR,
    LIMITE_REGISTRO,
    LIMITE_RESTABLECER,
    auditar,
    token_de_servicio,
)
from .templatetags.formato import miles


def abrir_sesion(request, token):
    """Abre la sesión con los datos del token, solo si auth lo firmó."""
    try:
        datos = jwt.decode(token or '', settings.JWT_SECRET, algorithms=['HS256'],
                           options={'require': ['exp', 'sub', 'rol']})
    except jwt.InvalidTokenError:
        return False
    request.session.flush()
    request.session['jwt'] = token
    request.session['usuario_email'] = datos['sub']
    request.session['usuario_nombre'] = datos.get('nombre') or datos['sub']
    request.session['usuario_rol'] = datos['rol']
    request.session['cambiar_clave'] = datos.get('cambiar_clave') is True
    # La sesión dura lo que dure el token, pero nunca más que SESSION_COOKIE_AGE (8 horas por defecto)
    vida_token = datos['exp'] - datos.get('iat', datos['exp'])
    request.session.set_expiry(min(vida_token, settings.SESSION_COOKIE_AGE) if vida_token > 0 else None)
    return True


def llamar(request, metodo, url, **kwargs):
    """Llama a otro servicio con el token del usuario."""
    kwargs.setdefault('timeout', 10)
    return requests.request(metodo, url, headers={'Authorization': f"Bearer {request.session.get('jwt', '')}"}, **kwargs)


def error_de(resp, alternativa):
    try:
        return resp.json().get('error') or alternativa
    except (ValueError, AttributeError):
        return alternativa


def inicio(request):
    return render(request, 'HTML/inicio.html')

# PRODUCTOS
def acabados(request):
    return render(request, 'HTML/productos/acabados.html')

def accesorios_varios(request):
    return render(request, 'HTML/productos/accesorios_varios.html')

def arena(request):
    return render(request, 'HTML/productos/arena.html')

def barnices(request):
    return render(request, 'HTML/productos/barnices.html')

def cascos(request):
    return render(request, 'HTML/productos/cascos.html')

def cemento(request):
    return render(request, 'HTML/productos/cemento.html')

def ceramicos(request):
    return render(request, 'HTML/productos/ceramicos.html')

def destornilladores(request):
    return render(request, 'HTML/productos/destornilladores.html')

def equipos_medicion(request):
    return render(request, 'HTML/productos/equipos_medicion.html')

def equipos_seguridad(request):
    return render(request, 'HTML/productos/equipos_seguridad.html')

def fijaciones_adhesivos(request):
    return render(request, 'HTML/productos/fijaciones_adhesivos.html')

def guantes(request):
    return render(request, 'HTML/productos/guantes.html')

def herramientas_electricas(request):
    return render(request, 'HTML/productos/herramientas_electricas.html')

def herramientas_manuales(request):
    return render(request, 'HTML/productos/herramientas_manuales.html')

def ladrillos(request):
    return render(request, 'HTML/productos/ladrillos.html')

def lentes_seguridad(request):
    return render(request, 'HTML/productos/lentes_seguridad.html')

def lijadoras(request):
    return render(request, 'HTML/productos/lijadoras.html')

def llaves(request):
    return render(request, 'HTML/productos/llaves.html')

def martillos(request):
    return render(request, 'HTML/productos/martillos.html')

def materiales_basicos(request):
    return render(request, 'HTML/productos/materiales_basicos.html')

def materiales_construccion(request):
    return render(request, 'HTML/productos/materiales_construccion.html')

def pinturas(request):
    return render(request, 'HTML/productos/pinturas.html')

def sierras(request):
    return render(request, 'HTML/productos/sierras.html')

def taladros(request):
    return render(request, 'HTML/productos/taladros.html')

def tornillos_anchajes(request):
    return render(request, 'HTML/productos/tornillos_anchajes.html')

# PEDIDOS
def registrar_pedido(request):
    # Solo el bodeguero puede registrar pedidos
    if request.session.get('usuario_rol') != "BODEGUERO":
        return redirect('inicio')
    mensaje = ""
    if request.method == "POST":
        productos, mensaje = [], ""
        for n in ("1", "2"):
            codigo = (request.POST.get(f"codigo{n}") or "").strip()
            cantidad = (request.POST.get(f"cantidad{n}") or "").strip()
            if not codigo and not cantidad:
                continue  # El producto 2 es opcional
            if not codigo or not cantidad.isdigit() or int(cantidad) < 1:
                mensaje = f"Revisa el producto {n}: necesita código y una cantidad mayor que cero."
                break
            productos.append({"codigo": codigo, "cantidad": int(cantidad)})
        if not mensaje and not productos:
            mensaje = "Agrega al menos un producto."
        if not mensaje:
            data = {
                "sucursal_origen": request.POST.get("sucursal_origen"),
                "sucursal_destino": request.POST.get("sucursal_destino"),
                "productos": productos,
                "observaciones": request.POST.get("observaciones"),
            }
            try:
                response = llamar(request, 'POST', f'{settings.PEDIDOS_URL}/pedidos/', json=data)
                ok = response.status_code == 201
            except requests.RequestException:
                ok = False
            mensaje = "¡Pedido registrado correctamente!" if ok else "Error al registrar el pedido."
    return render(request, "HTML/pedidos/registrar_pedido.html", {"mensaje": mensaje})

def ver_pedidos(request):
    if request.session.get('usuario_rol') not in ["VENDEDOR", "BODEGUERO"]:
        return redirect('inicio')
    try:
        response = llamar(request, 'GET', f'{settings.PEDIDOS_URL}/pedidos/')
        pedidos = response.json() if response.status_code == 200 else []
    except Exception:
        pedidos = []
    return render(request, "HTML/pedidos/ver_pedidos.html", {
        "pedidos": pedidos,
        "rol": request.session.get('usuario_rol')
    })

def pago_exitoso(request):
    """Stripe devuelve aquí al cliente. Abrir esta página no basta: el servicio de pagos lo confirma con Stripe."""
    session_id = request.GET.get('session_id')
    if not session_id or not request.session.get('jwt'):
        return redirect('pago_erroneo')
    try:
        resp = llamar(request, 'POST', f'{settings.PAGOS_URL}/pagos/confirmar/', json={'session_id': session_id}, timeout=30)
    except requests.RequestException:
        resp = None
    if resp is None or resp.status_code != 200:
        mensaje = 'No pudimos confirmar el pago. Revisa "Mis compras" antes de intentarlo otra vez.'
        return render(request, 'HTML/pedidos/pago_error.html',
                      {'mensaje': error_de(resp, mensaje) if resp is not None else mensaje}, status=402)
    return mostrar_boleta(request, resp.json()['pedido'])


def mostrar_boleta(request, pedido):
    """Detalle de la compra pagada, con los datos que guardó pedidos_ms (no los del navegador)."""
    return render(request, 'HTML/pedidos/pago_exitoso.html', {'detalle_pago': {
        'carrito': [{'id': p['codigo'], 'name': p['nombre'], 'price': p['precio_unitario'], 'cantidad': p['cantidad']}
                    for p in pedido['productos']],
        'total': pedido['total'],
    }})

def pago_erroneo(request):
    return render(request, 'HTML/pedidos/pago_error.html', {
        "mensaje": "Hubo un error con el pago. Por favor, inténtalo de nuevo."
    })

def pagos(request):
    return redirect('lista_pedidos')

def compras(request):
    return render(request, 'HTML/pedidos/compras.html')

# CARRITO
def carrito(request):
    return render(request, 'HTML/carrito/carrito.html')

# BUSQUEDA
def resultados_busqueda(request):
    # Puedes pasar el término de búsqueda si lo necesitas
    query = request.GET.get('q', '')
    return render(request, 'HTML/busqueda/resultados_busqueda.html', {'query': query})

# ADMIN
def crud(request):
    if request.session.get('usuario_rol') not in ["ADMIN", "BODEGUERO"]:
        return redirect('inicio')
    return render(request, 'HTML/admin/crud.html')

def crud_usuarios(request):
    if request.session.get('usuario_rol') != "ADMIN":
        return redirect('inicio')
    # La lista la carga crud_usuarios.js con el token del administrador
    return render(request, 'HTML/admin/crud_usuarios.html')

# BASE
def base(request):
    return render(request, 'base.html')

def volver_al_formulario(request, nombre_url, **datos):
    """Patrón POST → redirección → GET: así recargar la página nunca reenvía el formulario
    (por ejemplo, una clave mala que sumaría otro intento fallido)."""
    request.session[f'resultado_{nombre_url}'] = datos
    return redirect(nombre_url)


def resultado_anterior(request, nombre_url):
    return request.session.pop(f'resultado_{nombre_url}', {})


def iniciar_sesion(request):
    if request.method != 'POST':
        return render(request, 'HTML/usuarios/iniciar_sesion.html', resultado_anterior(request, 'iniciar_sesion'))
    correo = (request.POST.get('email') or '').strip()
    if LIMITE_LOGIN.superado(request, correo):
        auditar(request, 'LOGIN_BLOQUEADO', 'Demasiados intentos fallidos', usuario=correo)
        mensaje = 'Demasiados intentos fallidos. Espera 15 minutos antes de volver a intentarlo.'
    else:
        try:
            response = requests.post(f'{settings.AUTH_URL}/api/auth/login', json={
                "email": correo,
                "password": request.POST.get('password'),
            }, timeout=5)
            if response.status_code == 200 and abrir_sesion(request, response.json().get('token')):
                auditar(request, 'LOGIN_OK')
                return redirect('inicio')
            LIMITE_LOGIN.contar_fallo(request, correo)
            auditar(request, 'LOGIN_FALLIDO', usuario=correo)
            mensaje = 'Credenciales inválidas.'
        except requests.RequestException:
            mensaje = 'No se pudo conectar con el servicio de usuarios. Intenta de nuevo.'
    return volver_al_formulario(request, 'iniciar_sesion', mensaje=mensaje, correo=correo[:254])


@require_POST
def cerrar_sesion(request):
    if request.session.get('usuario_email'):
        auditar(request, 'LOGOUT')
    request.session.flush()
    return JsonResponse({"ok": True})


def registrate(request):
    mensaje = None
    exito = False
    if request.method == 'POST' and LIMITE_REGISTRO.superado(request):
        return render(request, 'HTML/usuarios/registrate.html', {
            'mensaje': 'Demasiados registros desde esta conexión. Intenta más tarde.', 'exito': False}, status=429)
    if request.method == 'POST':
        LIMITE_REGISTRO.contar_fallo(request)  # Cuenta cada intento de registro
        data = {
            "nombre": request.POST.get('nombre'),
            "apellido": request.POST.get('apellido'),
            "email": request.POST.get('email'),
            "password": request.POST.get('password'),
            "telefono": request.POST.get('telefono'),
            "fechaNacimiento": request.POST.get('fecha_nacimiento'),
            "direccion": request.POST.get('direccion'),
            "tipoCliente": request.POST.get('tipo_cliente'),
            "newsletter": request.POST.get('newsletter') == "on",
        }
        try:
            response = requests.post(
                f'{settings.AUTH_URL}/api/auth/registro',
                json=data,
                timeout=5
            )
            if response.status_code == 200:
                mensaje = "¡Registro exitoso! Ahora puedes iniciar sesión."
                exito = True
                auditar(request, 'CLIENTE_REGISTRADO', usuario=data['email'] or '')
            else:
                mensaje = error_de(response, 'Error en el registro.')
        except requests.RequestException:
            mensaje = 'No se pudo conectar con el servicio de usuarios. Intenta de nuevo.'
    return render(request, 'HTML/usuarios/registrate.html', {'mensaje': mensaje, 'exito': exito})

# Qué pedidos ve cada rol del personal
ESTADOS_POR_ROL = {
    "VENDEDOR": ("pedidos_por_aprobar", ['pagado', 'pendiente', 'por_aprobar', 'entregado_a_vendedor']),
    "BODEGUERO": ("pedidos_bodega", ['aprobado', 'preparacion']),
    "CONTADOR": ("pedidos_contador", ['pagado', 'despachado', 'entregado', 'pendiente_pago']),
}


def lista_pedidos(request):
    rol = request.session.get('usuario_rol')
    contexto = {"usuario_rol": rol}
    if rol == "CLIENTE" or rol in ESTADOS_POR_ROL:
        try:
            response = llamar(request, 'GET', f'{settings.PEDIDOS_URL}/api/pedidos_cliente/')
            pedidos = response.json() if response.status_code == 200 else []
        except (requests.RequestException, ValueError):
            pedidos = []
        if rol == "CLIENTE":
            contexto["pedidos_cliente"] = pedidos
        else:
            nombre, estados = ESTADOS_POR_ROL[rol]
            contexto[nombre] = [p for p in pedidos if p.get('estado') in estados]
    return render(request, "HTML/pedidos/lista_pedidos.html", contexto)


def crear_pedido(request, tipo_pago):
    """Devuelve (pedido, None) o (None, respuesta de error). De los productos solo viajan el id y la cantidad."""
    if not request.session.get('jwt'):
        return None, JsonResponse({'error': 'Inicia sesión para comprar', 'login': True}, status=401)
    try:
        datos = json.loads(request.body)
        carrito = [{'id': i.get('id'), 'cantidad': i.get('cantidad')} for i in datos.get('carrito', [])]
    except (ValueError, AttributeError, TypeError):
        return None, JsonResponse({'error': 'Datos inválidos'}, status=400)
    try:
        resp = llamar(request, 'POST', f'{settings.PEDIDOS_URL}/api/pedidos_cliente/',
                      json={'carrito': carrito, 'direccion': datos.get('direccion'), 'tipo_pago': tipo_pago}, timeout=30)
    except requests.RequestException:
        return None, JsonResponse({'error': 'No se pudo registrar el pedido. Intenta de nuevo.'}, status=502)
    if resp.status_code == 401:
        request.session.flush()
        return None, JsonResponse({'error': 'Tu sesión venció. Inicia sesión otra vez.', 'login': True}, status=401)
    if resp.status_code != 201:
        return None, JsonResponse({'error': error_de(resp, 'No se pudo registrar el pedido')}, status=400)
    return resp.json(), None


@require_POST
def pedido_transferencia(request):
    pedido, error = crear_pedido(request, 'transferencia')
    return error or JsonResponse({"ok": True, "id": pedido['id'], "total": pedido['total']})


@require_POST
def stripe_checkout(request):
    pedido, error = crear_pedido(request, 'stripe')
    if error:
        return error
    try:
        resp = llamar(request, 'POST', f'{settings.PAGOS_URL}/pagos/checkout/', json={'pedido_id': pedido['id']}, timeout=30)
    except requests.RequestException:
        return JsonResponse({'error': 'No se pudo iniciar el pago. Intenta de nuevo.'}, status=502)
    if resp.status_code != 200:
        return JsonResponse({'error': error_de(resp, 'No se pudo iniciar el pago')}, status=502)
    return JsonResponse({'url': resp.json()['url']})


@require_POST
def cambiar_estado(request, pedido_id, estado, exito):
    """El permiso lo decide pedidos_ms según el rol del token y el estado actual del pedido."""
    try:
        resp = llamar(request, 'PATCH', f'{settings.PEDIDOS_URL}/api/pedidos_cliente/{pedido_id}/',
                      json={"estado": estado}, timeout=30)
        if resp.status_code == 200:
            messages.success(request, exito)
            auditar(request, 'PEDIDO_ESTADO', f'Pedido {pedido_id} → {estado}')
        else:
            messages.error(request, error_de(resp, 'No se pudo actualizar el pedido.'))
    except requests.RequestException:
        messages.error(request, 'No se pudo conectar con el servicio de pedidos.')
    return redirect('lista_pedidos')


def aprobar_pedido(request, pedido_id):
    return cambiar_estado(request, pedido_id, 'aprobado', 'Pedido aprobado correctamente.')


def rechazar_pedido(request, pedido_id):
    return cambiar_estado(request, pedido_id, 'rechazado', 'Pedido rechazado correctamente.')


def preparar_pedido(request, pedido_id):
    return cambiar_estado(request, pedido_id, 'preparacion', 'Pedido puesto en preparación correctamente.')


def entregar_a_vendedor(request, pedido_id):
    return cambiar_estado(request, pedido_id, 'entregado_a_vendedor', 'Pedido entregado al vendedor correctamente.')


def confirmar_pago(request, pedido_id):
    return cambiar_estado(request, pedido_id, 'aprobado', 'Pago confirmado correctamente.')


def registrar_entrega(request, pedido_id):
    return cambiar_estado(request, pedido_id, 'entregado', 'Entrega registrada correctamente.')


def despachar_pedido(request, pedido_id):
    return cambiar_estado(request, pedido_id, 'despachado', 'Pedido despachado correctamente.')


def en_construccion(request):
    return render(request, "HTML/en_construccion.html")


# CONTACTO Y BODEGA (vendedores)
ROLES_VENTA = ('VENDEDOR', 'ADMIN')
ROLES_BODEGA = ('VENDEDOR', 'BODEGUERO', 'ADMIN')


def contacto(request):
    """El cliente deja una consulta; la ven los vendedores en 'Mensajes de clientes'."""
    if request.method == 'POST':
        if LIMITE_CONTACTO.superado(request):
            messages.error(request, 'Ya recibimos varios mensajes desde tu conexión. Intenta más tarde.')
            return redirect('contacto')
        form = ContactoForm(request.POST)
        if form.is_valid():
            LIMITE_CONTACTO.contar_fallo(request)  # Cuenta cada mensaje enviado
            form.save()
            messages.success(request, 'Recibimos tu mensaje. Un vendedor te responderá a tu correo.')
            return redirect('contacto')
    else:
        form = ContactoForm(initial={'email': request.session.get('usuario_email', ''),
                                     'nombre': request.session.get('usuario_nombre', '')})
    return render(request, 'HTML/contacto/contacto.html', {'form': form})


def mensajes_contacto(request):
    if request.session.get('usuario_rol') not in ROLES_VENTA:
        return redirect('inicio')
    return render(request, 'HTML/contacto/mensajes.html', {'mensajes': MensajeContacto.objects.all()[:200]})


@require_POST
def marcar_respondido(request, mensaje_id):
    if request.session.get('usuario_rol') not in ROLES_VENTA:
        return redirect('inicio')
    if MensajeContacto.objects.filter(id=mensaje_id, respondido=False).update(
            respondido=True, respondido_por=request.session.get('usuario_email', '')):
        auditar(request, 'MENSAJE_RESPONDIDO', f'Mensaje {mensaje_id}')
    messages.success(request, 'Mensaje marcado como respondido.')
    return redirect('mensajes_contacto')


def productos_bodega(request):
    """Vendedores y bodegueros ven el stock disponible. La consulta la hace el servidor, no el navegador."""
    if request.session.get('usuario_rol') not in ROLES_BODEGA:
        return redirect('inicio')
    busqueda = request.GET.get('q', '').strip()[:60]
    error = None
    try:
        resp = requests.get(f'{settings.PRODUCTOS_URL}/productos', timeout=10)
        productos = resp.json() if resp.status_code == 200 else []
        if not isinstance(productos, list):
            productos = []
    except (requests.RequestException, ValueError):
        productos, error = [], 'No se pudo consultar el catálogo. Intenta de nuevo.'
    if busqueda:
        texto = busqueda.lower()
        productos = [p for p in productos if any(texto in str(p.get(c) or '').lower()
                                                 for c in ('nombre', 'marca', 'modelo', 'codigoBarras'))]
    productos.sort(key=lambda p: (p.get('stock') or 0, str(p.get('nombre') or '')))
    for p in productos:
        p.pop('imagen', None)  # La foto no hace falta en la tabla
    return render(request, 'HTML/pedidos/bodega.html', {'productos': productos, 'busqueda': busqueda, 'error': error})


def cambiar_clave(request):
    """Obligatorio en el primer inicio de sesión del administrador, que entra con su RUT."""
    if 'jwt' not in request.session:
        return redirect('iniciar_sesion')
    error = None
    if request.method == 'POST' and LIMITE_CAMBIO_CLAVE.superado(request):
        error = 'Demasiados intentos. Espera 15 minutos antes de volver a intentarlo.'
    elif request.method == 'POST':
        actual, nueva = request.POST.get('actual', ''), request.POST.get('nueva', '')
        if nueva != request.POST.get('confirmar', ''):
            error = 'Las contraseñas nuevas no coinciden.'
        else:
            try:
                resp = llamar(request, 'POST', f'{settings.AUTH_URL}/api/auth/cambiar-clave',
                              json={'actual': actual, 'nueva': nueva})
                if resp.status_code == 200 and abrir_sesion(request, resp.json().get('token')):
                    auditar(request, 'CLAVE_CAMBIADA')
                    messages.success(request, 'Contraseña actualizada. Ya puedes usar el sistema.')
                    return redirect('inicio')
                LIMITE_CAMBIO_CLAVE.contar_fallo(request)
                error = error_de(resp, 'No se pudo cambiar la contraseña.')
            except (requests.RequestException, ValueError):
                error = 'No se pudo conectar con el servicio de usuarios. Intenta de nuevo.'
    return render(request, 'HTML/usuarios/cambiar_clave.html', {
        'error': error, 'obligatorio': request.session.get('cambiar_clave', False)})


# RECUPERAR LA CONTRASEÑA POR CORREO
RESPUESTA_RECUPERAR = ('Si el correo corresponde a una cuenta, te enviamos un enlace para crear una contraseña nueva. '
                       'Revisa también la carpeta de spam. El enlace vence en 30 minutos.')


def enlace_restablecer(request, token):
    """Usa SITIO_URL si está en el .env; si no, la dirección por la que entró el visitante (ALLOWED_HOSTS la limita)."""
    ruta = reverse('restablecer_clave', args=[token])
    return settings.SITIO_URL + ruta if settings.SITIO_URL else request.build_absolute_uri(ruta)


def recuperar_clave(request):
    """Siempre responde lo mismo, exista o no la cuenta, para no revelar qué correos están registrados."""
    if request.method != 'POST':
        return render(request, 'HTML/usuarios/recuperar_clave.html', resultado_anterior(request, 'recuperar_clave'))
    error = enviado = None
    correo = (request.POST.get('email') or '').strip()
    if not correo:
        error = 'Ingresa tu correo.'
    elif LIMITE_RECUPERAR.superado(request, correo):
        error = 'Ya pediste varios enlaces. Espera una hora o revisa tu correo.'
    else:
        LIMITE_RECUPERAR.contar_fallo(request, correo)  # Cuenta cada pedido, exista o no la cuenta
        try:
            resp = requests.post(f'{settings.AUTH_URL}/api/auth/recuperar', json={'email': correo},
                                 headers={'Authorization': f'Bearer {token_de_servicio()}'}, timeout=5)
            if resp.status_code == 200:
                datos = resp.json()
                enlace = enlace_restablecer(request, datos['token'])
                send_mail(
                    'Recupera tu contraseña de FERREMAS',
                    f"Hola {datos.get('nombre') or ''}:\n\n"
                    f'Pediste crear una contraseña nueva. Entra a este enlace dentro de los próximos '
                    f"{datos.get('minutos', 30)} minutos:\n\n{enlace}\n\n"
                    'El enlace sirve una sola vez. Si no fuiste tú, ignora este correo: tu contraseña sigue igual.\n\n'
                    'Ferretería FERREMAS',
                    None, [datos.get('enviar_a') or datos['email']])
                auditar(request, 'CLAVE_RECUPERACION', 'Enlace enviado', usuario=datos['email'])
            elif resp.status_code == 404:
                auditar(request, 'CLAVE_RECUPERACION', 'Correo sin cuenta', usuario=correo)
            else:
                error = 'No se pudo enviar el enlace. Intenta de nuevo en unos minutos.'
        except (requests.RequestException, ValueError, KeyError):
            error = 'No se pudo conectar con el servicio de usuarios. Intenta de nuevo.'
        except OSError:  # El servidor de correo no respondió
            error = 'No se pudo enviar el correo. Intenta de nuevo en unos minutos.'
        enviado = error is None
    return volver_al_formulario(request, 'recuperar_clave', error=error,
                                mensaje=RESPUESTA_RECUPERAR if enviado else None)


def restablecer_clave(request, token):
    error = None
    if request.method == 'POST' and LIMITE_RESTABLECER.superado(request):
        error = 'Demasiados intentos. Espera una hora antes de volver a intentarlo.'
    elif request.method == 'POST':
        nueva = request.POST.get('nueva', '')
        if nueva != request.POST.get('confirmar', ''):
            error = 'Las contraseñas no coinciden.'
        else:
            try:
                resp = requests.post(f'{settings.AUTH_URL}/api/auth/restablecer', json={'token': token, 'nueva': nueva},
                                     headers={'Authorization': f'Bearer {token_de_servicio()}'}, timeout=5)
                if resp.status_code == 200:
                    auditar(request, 'CLAVE_RESTABLECIDA', usuario=resp.json().get('email', ''))
                    request.session.flush()  # Si había otra sesión abierta en este navegador, se cierra
                    messages.success(request, 'Listo, tu contraseña cambió. Ya puedes iniciar sesión con la nueva.')
                    return redirect('iniciar_sesion')
                LIMITE_RESTABLECER.contar_fallo(request)
                error = error_de(resp, 'No se pudo cambiar la contraseña.')
            except (requests.RequestException, ValueError):
                error = 'No se pudo conectar con el servicio de usuarios. Intenta de nuevo.'
    return render(request, 'HTML/usuarios/restablecer_clave.html', {'error': error})


# WEBPAY PLUS (Transbank)
PARAMETROS_WEBPAY = ('token_ws', 'TBK_TOKEN', 'TBK_ORDEN_COMPRA', 'TBK_ID_SESION')


@require_POST
def webpay_checkout(request):
    """Registra el pedido y le pide a pagos el token de Webpay. El navegador lo envía a Transbank."""
    pedido, error = crear_pedido(request, 'webpay')
    if error:
        return error
    try:
        resp = llamar(request, 'POST', f'{settings.PAGOS_URL}/pagos/webpay/iniciar/', json={'pedido_id': pedido['id']},
                      timeout=30)
    except requests.RequestException:
        return JsonResponse({'error': 'No se pudo iniciar el pago. Intenta de nuevo.'}, status=502)
    if resp.status_code != 200:
        return JsonResponse({'error': error_de(resp, 'No se pudo iniciar el pago')}, status=502)
    datos = resp.json()
    return JsonResponse({'webpay_url': datos['url'], 'token': datos['token']})


@csrf_exempt  # Transbank devuelve al cliente desde su sitio; no puede traer nuestro token CSRF
def webpay_retorno(request):
    """Webpay devuelve aquí al cliente: con token_ws si pagó, o con TBK_* si canceló o se le acabó el tiempo."""
    if request.method == 'POST':
        # La cookie de sesión no viaja en un POST que viene de otro sitio: se repite como GET, que sí la lleva
        datos = {k: request.POST[k] for k in PARAMETROS_WEBPAY if request.POST.get(k)}
        return redirect(f"{request.path}?{urlencode(datos)}")
    if not request.session.get('jwt'):
        return render(request, 'HTML/pedidos/pago_error.html',
                      {'mensaje': 'Tu sesión venció durante el pago. Inicia sesión y revisa "Mis compras".'}, status=401)
    token = request.GET.get('token_ws')
    orden = request.GET.get('TBK_ORDEN_COMPRA')
    try:
        if token and not request.GET.get('TBK_TOKEN'):
            resp = llamar(request, 'POST', f'{settings.PAGOS_URL}/pagos/webpay/confirmar/', json={'token': token}, timeout=30)
            if resp.status_code == 200:
                pedido = resp.json()['pedido']
                auditar(request, 'PAGO', f"Webpay aprobado, pedido {pedido.get('id', '')}")
                return mostrar_boleta(request, pedido)
            auditar(request, 'PAGO', f'Webpay no aprobado ({resp.status_code})')
            return render(request, 'HTML/pedidos/pago_error.html',
                          {'mensaje': error_de(resp, 'No pudimos confirmar el pago.')}, status=402)
        if orden:
            llamar(request, 'POST', f'{settings.PAGOS_URL}/pagos/webpay/anular/', json={'orden': orden}, timeout=30)
            auditar(request, 'PAGO', f'Webpay cancelado o vencido, orden {orden[:30]}')
            return render(request, 'HTML/pedidos/pago_error.html', {
                'mensaje': 'El pago no se completó (lo cancelaste o se acabó el tiempo). El pedido quedó anulado; '
                           'puedes volver a intentarlo desde el carrito.'})
    except (requests.RequestException, ValueError, KeyError):
        return render(request, 'HTML/pedidos/pago_error.html',
                      {'mensaje': 'No pudimos confirmar el pago. Revisa "Mis compras" antes de intentarlo otra vez.'},
                      status=502)
    return redirect('pago_erroneo')


# PUENTE HACIA LOS SERVICIOS
# El navegador solo habla con la tienda. El token queda en la sesión del servidor y nunca llega al navegador.
ROLES_INVENTARIO = ('ADMIN', 'BODEGUERO')
METODOS_CON_CUERPO = ('POST', 'PUT', 'PATCH')


def reenviar(request, url):
    """Repite la solicitud en el servicio con el token de la sesión y devuelve su respuesta tal cual."""
    cabeceras, extra = {}, {}
    if request.session.get('jwt'):
        cabeceras['Authorization'] = f"Bearer {request.session['jwt']}"
    if request.method in METODOS_CON_CUERPO:
        if request.method == 'POST' and request.content_type == 'multipart/form-data':
            # Formulario enviado por POST: Django ya lo leyó, así que se arma de nuevo como multipart.
            # Los campos de texto también van como partes del formulario: así sigue siendo multipart aunque
            # no venga imagen (productos solo acepta multipart/form-data).
            partes = [(nombre, (None, valor)) for nombre, valores in request.POST.lists() for valor in valores]
            partes += [(nombre, (f.name, f.read(), f.content_type)) for nombre, f in request.FILES.items()]
            extra['files'] = partes
        else:
            # JSON, o PUT/PATCH con formulario: se reenvía el cuerpo tal cual, con su Content-Type completo
            cabeceras['Content-Type'] = request.META.get('CONTENT_TYPE') or 'application/json'
            extra['data'] = request.body
    try:
        resp = requests.request(request.method, url, headers=cabeceras, params=request.GET, timeout=20, **extra)
    except requests.RequestException:
        return JsonResponse({'error': 'El servicio no responde. Intenta de nuevo.'}, status=502)
    if resp.status_code == 401 and request.session.get('jwt'):
        request.session.flush()  # El token venció: hay que volver a entrar
    return HttpResponse(resp.content, status=resp.status_code,
                        content_type=resp.headers.get('Content-Type', 'application/json'))


def datos_json(request):
    try:
        datos = json.loads(request.body or b'{}')
        return datos if isinstance(datos, dict) else {}
    except ValueError:
        return {}


def con_auditoria(request, respuesta, accion, detalle):
    """Solo se registra lo que el servicio aceptó."""
    if 200 <= respuesta.status_code < 300:
        auditar(request, accion, detalle)
    return respuesta


def exigir_rol(request, roles):
    """None si puede seguir; si no, la respuesta de error en JSON."""
    rol = request.session.get('usuario_rol')
    if not rol:
        return JsonResponse({'error': 'Inicia sesión para continuar', 'login': True}, status=401)
    if rol not in roles:
        return JsonResponse({'error': 'No tienes permiso para esta acción'}, status=403)
    return None


def api_productos(request):
    """GET: catálogo público. POST: crear producto (admin o bodeguero)."""
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    if request.method == 'POST' and (error := exigir_rol(request, ROLES_INVENTARIO)):
        return error
    respuesta = reenviar(request, f'{settings.PRODUCTOS_URL}/productos')
    if request.method == 'POST':
        return con_auditoria(request, respuesta, 'PRODUCTO_CREADO', request.POST.get('nombre', '')[:100])
    return respuesta


def api_productos_buscar(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    return reenviar(request, f'{settings.PRODUCTOS_URL}/productos/buscar')


def api_producto(request, producto_id):
    """GET: ficha pública. PUT, PATCH y DELETE: admin o bodeguero."""
    if request.method not in ('GET', 'PUT', 'PATCH', 'DELETE'):
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    if request.method != 'GET' and (error := exigir_rol(request, ROLES_INVENTARIO)):
        return error
    respuesta = reenviar(request, f'{settings.PRODUCTOS_URL}/productos/{producto_id}')
    if request.method == 'DELETE':
        return con_auditoria(request, respuesta, 'PRODUCTO_ELIMINADO', f'Producto {producto_id}')
    if request.method != 'GET':
        return con_auditoria(request, respuesta, 'PRODUCTO_EDITADO', f'Producto {producto_id}')
    return respuesta


def api_usuarios(request):
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    if error := exigir_rol(request, ('ADMIN',)):
        return error
    respuesta = reenviar(request, f'{settings.AUTH_URL}/api/auth/usuarios')
    if request.method == 'POST':
        datos = datos_json(request)
        return con_auditoria(request, respuesta, 'USUARIO_CREADO',
                             f"{str(datos.get('email', ''))[:120]} como {str(datos.get('rol') or 'CLIENTE')[:20]}")
    return respuesta


def api_usuario(request, usuario_id):
    if request.method not in ('GET', 'PUT', 'DELETE'):
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    if error := exigir_rol(request, ('ADMIN',)):
        return error
    respuesta = reenviar(request, f'{settings.AUTH_URL}/api/auth/usuarios/{usuario_id}')
    if request.method == 'DELETE':
        return con_auditoria(request, respuesta, 'USUARIO_ELIMINADO', f'Usuario {usuario_id}')
    if request.method == 'PUT':
        datos = datos_json(request)
        detalle = f"{str(datos.get('email', ''))[:120]}, rol {str(datos.get('rol') or '-')[:20]}"
        if datos.get('password'):
            detalle += ', con contraseña temporal nueva'  # Se anota el hecho, nunca la contraseña
        return con_auditoria(request, respuesta, 'USUARIO_EDITADO', detalle)
    return respuesta


def auditoria(request):
    """Registro de auditoría, solo para el administrador."""
    if request.session.get('usuario_rol') != 'ADMIN':
        return redirect('inicio')
    registros = RegistroAuditoria.objects.all()
    accion = request.GET.get('accion', '')
    if accion in dict(RegistroAuditoria.ACCIONES):
        registros = registros.filter(accion=accion)
    buscar = request.GET.get('q', '').strip()[:100]
    if buscar:
        registros = registros.filter(Q(usuario__icontains=buscar) | Q(detalle__icontains=buscar) | Q(ip__icontains=buscar))
    pagina = Paginator(registros, 50).get_page(request.GET.get('pagina'))
    return render(request, 'HTML/admin/auditoria.html', {
        'pagina': pagina, 'acciones': RegistroAuditoria.ACCIONES, 'accion': accion, 'buscar': buscar})


# REPORTES (administrador y contador)
ROLES_REPORTES = ('ADMIN', 'CONTADOR')
STOCK_BAJO = 5
NOMBRES_ESTADO = {
    'pendiente_pago': 'Esperando transferencia', 'pago_en_proceso': 'Pago en proceso', 'pagado': 'Pagado',
    'aprobado': 'Aprobado', 'preparacion': 'En preparación', 'entregado_a_vendedor': 'Listo para despacho',
    'despachado': 'Despachado', 'entregado': 'Entregado', 'rechazado': 'Rechazado', 'cancelado': 'Cancelado',
}


def con_barras(filas, campo):
    """Agrega 'ancho' (0 a 100) para dibujar una barra proporcional al mayor valor."""
    mayor = max((f[campo] for f in filas), default=0) or 1
    return [{**f, 'ancho': round(100 * f[campo] / mayor)} for f in filas]


def reporte_csv(datos):
    respuesta = HttpResponse(content_type='text/csv; charset=utf-8')
    nombre = f"reporte-ferremas-{datos.get('desde') or 'inicio'}-a-{datos.get('hasta') or 'hoy'}.csv"
    respuesta['Content-Disposition'] = f'attachment; filename="{nombre}"'
    respuesta.write('\ufeff')  # Excel reconoce las tildes
    hoja = csv.writer(respuesta, delimiter=';')
    ventas = datos['ventas']
    hoja.writerows([['Resumen'], ['Ventas', ventas['pedidos']], ['Total CLP', ventas['total']],
                    ['Ticket promedio CLP', ventas['ticket_promedio']], [], ['Mes', 'Pedidos', 'Total CLP']])
    hoja.writerows([m['mes'], m['pedidos'], m['total']] for m in datos['por_mes'])
    hoja.writerows([[], ['Medio de pago', 'Pedidos', 'Total CLP']])
    hoja.writerows([p['tipo_pago'], p['pedidos'], p['total']] for p in datos['por_medio_de_pago'])
    hoja.writerows([[], ['Código', 'Producto', 'Unidades', 'Total CLP']])
    hoja.writerows([p['codigo'], p['nombre'], p['unidades'], p['total']] for p in datos['mas_vendidos'])
    hoja.writerows([[], ['Estado', 'Pedidos']])
    hoja.writerows([NOMBRES_ESTADO.get(e['estado'], e['estado']), e['pedidos']] for e in datos['por_estado'])
    return respuesta


def productos_con_poco_stock():
    try:
        resp = requests.get(f'{settings.PRODUCTOS_URL}/productos', timeout=10)
        productos = resp.json() if resp.status_code == 200 else []
    except (requests.RequestException, ValueError):
        return None
    if not isinstance(productos, list):
        return None
    bajos = [{'id': p.get('id'), 'nombre': p.get('nombre'), 'stock': p.get('stock') or 0} for p in productos
             if isinstance(p, dict) and (p.get('stock') or 0) <= STOCK_BAJO and p.get('estado') != 'inactivo']
    return sorted(bajos, key=lambda p: (p['stock'], str(p['nombre'])))


def reportes(request):
    """Ventas del período, pedidos por estado, medios de pago, más vendidos y productos con poco stock."""
    if request.session.get('usuario_rol') not in ROLES_REPORTES:
        return redirect('inicio')
    filtros = {k: request.GET.get(k, '').strip()[:10] for k in ('desde', 'hasta')}
    contexto = {'filtros': filtros, 'stock_bajo_limite': STOCK_BAJO}
    try:
        resp = llamar(request, 'GET', f'{settings.PEDIDOS_URL}/api/reportes/',
                      params={k: v for k, v in filtros.items() if v})
        datos = resp.json()
    except (requests.RequestException, ValueError):
        resp, datos = None, {}
    if resp is None or resp.status_code != 200 or not isinstance(datos, dict) or 'ventas' not in datos:
        contexto['error'] = (datos.get('error') if resp is not None and resp.status_code == 400 and isinstance(datos, dict)
                             else 'No se pudo obtener el reporte. Intenta de nuevo.')
        return render(request, 'HTML/admin/reportes.html', contexto)
    if request.GET.get('formato') == 'csv':
        auditar(request, 'REPORTE_DESCARGADO', f"{filtros['desde'] or 'inicio'} a {filtros['hasta'] or 'hoy'}")
        return reporte_csv(datos)
    contexto.update({
        'ventas': datos['ventas'],
        'por_mes': con_barras(datos['por_mes'], 'total'),
        'por_medio_de_pago': con_barras(datos['por_medio_de_pago'], 'total'),
        'mas_vendidos': con_barras(datos['mas_vendidos'], 'unidades'),
        'por_estado': [{**e, 'nombre': NOMBRES_ESTADO.get(e['estado'], e['estado'])}
                       for e in con_barras(datos['por_estado'], 'pedidos')],
        'stock_bajo': productos_con_poco_stock(),
    })
    return render(request, 'HTML/admin/reportes.html', contexto)


# HISTORIAL DE PRECIOS (personal)
ROLES_HISTORIAL = ('ADMIN', 'BODEGUERO', 'VENDEDOR', 'CONTADOR')


def leer_fecha_java(valor):
    """Spring envía las fechas como texto ISO o como milisegundos, según su configuración."""
    try:
        if isinstance(valor, (int, float)):
            return datetime.fromtimestamp(valor / 1000, tz=timezone.utc)
        return datetime.fromisoformat(str(valor).replace('Z', '+00:00'))
    except (ValueError, OverflowError, OSError):
        return None


def historial_precios(request, producto_id):
    """Cada cambio de precio de un producto: antes, después, quién y cuándo. Lo guarda el servicio productos."""
    if request.session.get('usuario_rol') not in ROLES_HISTORIAL:
        return redirect('inicio')
    contexto = {'producto_id': producto_id, 'producto': None, 'cambios': [], 'error': None}
    try:
        resp = llamar(request, 'GET', f'{settings.PRODUCTOS_URL}/productos/{producto_id}/historial-precios')
        cambios = resp.json() if resp.status_code == 200 else None
        ficha = requests.get(f'{settings.PRODUCTOS_URL}/productos/{producto_id}', timeout=10)
        contexto['producto'] = ficha.json() if ficha.status_code == 200 else None
    except (requests.RequestException, ValueError):
        cambios = None
    if not isinstance(cambios, list):
        contexto['error'] = 'No se pudo obtener el historial. Intenta de nuevo.'
    else:
        for cambio in cambios:
            cambio['fecha'] = leer_fecha_java(cambio.get('fecha'))
            antes, despues = cambio.get('precioAnterior'), cambio.get('precioNuevo')
            cambio['variacion'] = (round(100 * (despues - antes) / antes, 1)
                                   if isinstance(antes, (int, float)) and antes and isinstance(despues, (int, float))
                                   else None)
        contexto['cambios'] = cambios
    return render(request, 'HTML/productos/historial_precios.html', contexto)


# NEWSLETTER (administrador)
SAL_BAJA = 'newsletter-baja'


def url_publica(request, ruta):
    return settings.SITIO_URL + ruta if settings.SITIO_URL else request.build_absolute_uri(ruta)


def suscriptores(request):
    """Clientes y personal que marcaron "quiero recibir ofertas". Devuelve None si auth no respondió."""
    try:
        resp = llamar(request, 'GET', f'{settings.AUTH_URL}/api/auth/usuarios')
        usuarios = resp.json() if resp.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None
    if not isinstance(usuarios, list):
        return None
    lista = []
    for u in usuarios:
        if isinstance(u, dict) and u.get('newsletter') is True and u.get('activo') is not False and u.get('email'):
            lista.append({'cuenta': u['email'], 'destino': u.get('correoPersonal') or u['email'],
                          'nombre': u.get('nombre') or ''})
    return lista


def productos_en_oferta():
    try:
        resp = requests.get(f'{settings.PRODUCTOS_URL}/productos', timeout=10)
        productos = resp.json() if resp.status_code == 200 else []
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(productos, list):
        return []
    return [p for p in productos if isinstance(p, dict) and p.get('oferta') and p.get('precioOferta')
            and p.get('estado') != 'inactivo' and (p.get('stock') or 0) > 0][:12]


def texto_newsletter(nombre, mensaje, ofertas, enlace_tienda, enlace_baja):
    partes = [f'Hola {nombre}:' if nombre else 'Hola:', '', mensaje.strip(), '']
    if ofertas:
        partes.append('Productos en oferta:')
        partes += [f"- {p.get('nombre')}: ${miles(p.get('precio'))} → ${miles(p.get('precioOferta'))}" for p in ofertas]
        partes.append('')
    partes += [f'Visita la tienda: {enlace_tienda}', '', 'Ferretería FERREMAS', '',
               f'Recibes este correo porque te suscribiste a las ofertas de FERREMAS. Para no recibir más: {enlace_baja}']
    return '\n'.join(partes)


def newsletter(request):
    """El administrador escribe el mensaje, ve a cuántos llega y lo envía. Cada correo lleva su enlace de baja."""
    if request.session.get('usuario_rol') != 'ADMIN':
        return redirect('inicio')
    lista = suscriptores(request)
    ofertas_disponibles = productos_en_oferta()
    datos = {'asunto': request.POST.get('asunto', '').strip()[:120], 'mensaje': request.POST.get('mensaje', '').strip()[:5000],
             'con_ofertas': request.POST.get('con_ofertas') == 'on'}
    contexto = {'datos': datos, 'suscriptores': lista, 'ofertas': ofertas_disponibles,
                'envios': EnvioNewsletter.objects.all()[:10], 'error': None, 'vista_previa': None}
    if lista is None:
        contexto['error'] = 'No se pudo obtener la lista de suscriptores. Intenta de nuevo.'
    if request.method == 'POST' and lista is not None:
        ofertas = ofertas_disponibles if datos['con_ofertas'] else []
        if not datos['asunto'] or not datos['mensaje']:
            contexto['error'] = 'Escribe el asunto y el mensaje.'
        elif not lista:
            contexto['error'] = 'Nadie está suscrito al newsletter todavía.'
        elif request.POST.get('accion') != 'enviar' or request.POST.get('confirmar') != str(len(lista)):
            contexto['vista_previa'] = texto_newsletter(
                'Nombre del cliente', datos['mensaje'], ofertas, url_publica(request, '/'), '(enlace para darse de baja)')
            if request.POST.get('accion') == 'enviar':
                contexto['error'] = 'Confirma la cantidad de destinatarios antes de enviar.'
        else:
            correos = []
            for s in lista:
                baja = url_publica(request, reverse('baja_newsletter', args=[signing.dumps(s['cuenta'], salt=SAL_BAJA)]))
                correo = EmailMessage(datos['asunto'], texto_newsletter(s['nombre'], datos['mensaje'], ofertas,
                                                                         url_publica(request, '/'), baja),
                                      to=[s['destino']], headers={'List-Unsubscribe': f'<{baja}>'})
                correos.append(correo)
            try:
                enviados = get_connection().send_messages(correos) or 0
            except OSError:
                contexto['error'] = 'No se pudo conectar con el servidor de correo. No se envió nada; intenta de nuevo.'
            else:
                EnvioNewsletter.objects.create(asunto=datos['asunto'], mensaje=datos['mensaje'],
                                               con_ofertas=bool(ofertas), destinatarios=enviados,
                                               enviado_por=request.session.get('usuario_email', ''))
                auditar(request, 'NEWSLETTER_ENVIADO', f"{datos['asunto'][:80]} a {enviados} suscriptores")
                messages.success(request, f'Newsletter enviado a {enviados} suscriptor{"es" if enviados != 1 else ""}.')
                return redirect('newsletter')
    return render(request, 'HTML/admin/newsletter.html', contexto)


def baja_newsletter(request, token):
    """Enlace del correo. Se confirma con un botón: así un antivirus que abre los enlaces no da de baja a nadie."""
    try:
        cuenta = signing.loads(token, salt=SAL_BAJA)
    except signing.BadSignature:
        return render(request, 'HTML/usuarios/baja_newsletter.html', {'invalido': True}, status=400)
    listo = error = False
    if request.method == 'POST':
        try:
            resp = requests.post(f'{settings.AUTH_URL}/api/auth/newsletter/baja', json={'email': cuenta},
                                 headers={'Authorization': f'Bearer {token_de_servicio()}'}, timeout=5)
            listo = resp.status_code == 200
        except requests.RequestException:
            pass
        error = not listo
        if listo:
            auditar(request, 'NEWSLETTER_BAJA', usuario=cuenta)
    return render(request, 'HTML/usuarios/baja_newsletter.html', {'cuenta': cuenta, 'listo': listo, 'error': error})
