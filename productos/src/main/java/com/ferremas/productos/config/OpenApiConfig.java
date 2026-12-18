package com.ferremas.productos.config;

import io.swagger.v3.oas.annotations.OpenAPIDefinition;
import io.swagger.v3.oas.annotations.enums.SecuritySchemeType;
import io.swagger.v3.oas.annotations.info.Info;
import io.swagger.v3.oas.annotations.security.SecurityScheme;
import org.springframework.context.annotation.Configuration;

/** Documentación en /swagger-ui.html. Para probar lo protegido: botón Authorize con un token de auth. */
@Configuration
@OpenAPIDefinition(info = @Info(
        title = "FERREMAS · API de productos",
        version = "1.0",
        description = "Catálogo de la ferretería. Ver y buscar productos es público. Crear, editar y eliminar exige "
                + "un token de ADMIN o BODEGUERO, y descontar stock uno de SERVICIO (lo usa pedidos_ms). "
                + "El token se obtiene en POST /api/auth/login del servicio auth (puerto 8084)."))
@SecurityScheme(name = "token", type = SecuritySchemeType.HTTP, scheme = "bearer", bearerFormat = "JWT")
public class OpenApiConfig {
}
