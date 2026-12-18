package com.ferremas.auth.config;

import io.swagger.v3.oas.annotations.OpenAPIDefinition;
import io.swagger.v3.oas.annotations.enums.SecuritySchemeType;
import io.swagger.v3.oas.annotations.info.Info;
import io.swagger.v3.oas.annotations.security.SecurityScheme;
import org.springframework.context.annotation.Configuration;

/** Documentación en /swagger-ui.html. Para probar lo protegido: botón Authorize con el token de /login. */
@Configuration
@OpenAPIDefinition(info = @Info(
        title = "FERREMAS · API de usuarios",
        version = "1.0",
        description = "Registro, inicio de sesión y administración de cuentas. El login entrega un token JWT "
                + "(válido por un día) con el correo y el rol, que verifican los demás servicios. "
                + "Administrar usuarios exige rol ADMIN; recuperar la contraseña, el token de servicio de la tienda."))
@SecurityScheme(name = "token", type = SecuritySchemeType.HTTP, scheme = "bearer", bearerFormat = "JWT")
public class OpenApiConfig {
}
