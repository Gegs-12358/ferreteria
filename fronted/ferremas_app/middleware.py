from django.shortcuts import redirect

# Mientras el usuario tenga la contraseña inicial (su RUT), solo puede cambiarla o salir
PERMITIDAS = ('/cambiar-clave/', '/cerrar_sesion/', '/logout/', '/static/', '/sincronizar_sesion/')


class ExigeCambioDeClave:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.session.get('cambiar_clave') and not request.path.startswith(PERMITIDAS):
            return redirect('cambiar_clave')
        return self.get_response(request)
