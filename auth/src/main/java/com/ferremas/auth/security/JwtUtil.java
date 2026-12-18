package com.ferremas.auth.security;

import io.jsonwebtoken.*;
import io.jsonwebtoken.security.Keys;
import jakarta.annotation.PostConstruct;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.security.Key;
import java.util.Date;

@Component
public class JwtUtil {
    @Value("${jwt.secret}")
    private String SECRET_KEY; // Viene de la variable de entorno JWT_SECRET

    // Detiene el arranque si la clave es demasiado corta para HS256 (mínimo 32 bytes)
    @PostConstruct
    void validarClave() {
        getSigningKey();
    }

    private Key getSigningKey() {
        return Keys.hmacShaKeyFor(SECRET_KEY.getBytes(StandardCharsets.UTF_8));
    }

    public String generateToken(String email, String nombre, String rol) {
        return generateToken(email, nombre, rol, false);
    }

    public String generateToken(String email, String nombre, String rol, boolean cambiarClave) {
        return Jwts.builder()
                .setSubject(email)
                .claim("nombre", nombre)
                .claim("rol", rol) // Los demás servicios deciden permisos con este dato firmado
                .claim("cambiar_clave", cambiarClave)
                .setIssuedAt(new Date())
                .setExpiration(new Date(System.currentTimeMillis() + 86400000)) // 1 día
                .signWith(getSigningKey(), SignatureAlgorithm.HS256)
                .compact();
    }

    public String extractEmail(String token) {
        return Jwts.parserBuilder()
                .setSigningKey(getSigningKey())
                .build()
                .parseClaimsJws(token)
                .getBody()
                .getSubject();
    }

    /** true si el token es de otro servicio de FERREMAS (por ejemplo, la tienda), sin un usuario detrás. */
    public boolean esServicio(String token) {
        Object rol = Jwts.parserBuilder().setSigningKey(getSigningKey()).build()
                .parseClaimsJws(token).getBody().get("rol");
        return "SERVICIO".equals(rol);
    }

    /** true si el token es de alguien que todavía usa su contraseña inicial. */
    public boolean debeCambiarClave(String token) {
        Object valor = Jwts.parserBuilder().setSigningKey(getSigningKey()).build()
                .parseClaimsJws(token).getBody().get("cambiar_clave");
        return Boolean.TRUE.equals(valor);
    }

    public boolean validateToken(String token) {
        try {
            Jwts.parserBuilder()
                .setSigningKey(getSigningKey())
                .build()
                .parseClaimsJws(token);
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
