package com.ferremas.productos.security;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.Key;
import java.util.List;

/** Verifica la firma del token que emite auth y toma de ahí el usuario y su rol. */
@Component
public class JwtFilter extends OncePerRequestFilter {

    private final Key clave;

    public JwtFilter(@Value("${jwt.secret}") String secreto) {
        this.clave = Keys.hmacShaKeyFor(secreto.getBytes(StandardCharsets.UTF_8));
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String cabecera = request.getHeader("Authorization");
        if (cabecera != null && cabecera.startsWith("Bearer ")) {
            try {
                Claims datos = Jwts.parserBuilder().setSigningKey(clave).build()
                        .parseClaimsJws(cabecera.substring(7)).getBody();
                String rol = datos.get("rol", String.class);
                if (rol != null) {
                    SecurityContextHolder.getContext().setAuthentication(new UsernamePasswordAuthenticationToken(
                            datos.getSubject(), null, List.of(new SimpleGrantedAuthority("ROLE_" + rol))));
                }
            } catch (JwtException | IllegalArgumentException e) {
                // Token vencido o adulterado: la petición sigue como anónima
                SecurityContextHolder.clearContext();
            }
        }
        chain.doFilter(request, response);
    }
}
