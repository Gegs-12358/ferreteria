package com.ferremas.auth.config;

import com.ferremas.auth.model.Rol;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.repository.UsuarioRepository;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * Crea los roles al arrancar, si faltan. Si se definen ADMIN_EMAIL y ADMIN_PASSWORD,
 * crea además ese administrador la primera vez. Nunca cambia usuarios que ya existen.
 */
@Component
public class DatosIniciales implements ApplicationRunner {

    private static final List<String> ROLES = List.of("CLIENTE", "ADMIN", "VENDEDOR", "BODEGUERO", "CONTADOR");

    private final RolRepository roles;
    private final UsuarioRepository usuarios;
    private final String adminEmail;
    private final String adminPassword;

    public DatosIniciales(RolRepository roles, UsuarioRepository usuarios,
                          @Value("${ADMIN_EMAIL:}") String adminEmail,
                          @Value("${ADMIN_PASSWORD:}") String adminPassword) {
        this.roles = roles;
        this.usuarios = usuarios;
        this.adminEmail = adminEmail.trim().toLowerCase();
        this.adminPassword = adminPassword;
    }

    @Override
    public void run(ApplicationArguments args) {
        for (String nombre : ROLES) {
            if (roles.findByNombre(nombre).isEmpty()) {
                Rol rol = new Rol();
                rol.setNombre(nombre);
                roles.save(rol);
            }
        }
        if (adminEmail.isEmpty() || usuarios.findByEmail(adminEmail).isPresent()) {
            return;
        }
        if (adminPassword.length() < 8) {
            throw new IllegalStateException("ADMIN_PASSWORD debe tener al menos 8 caracteres");
        }
        Usuario admin = new Usuario();
        admin.setEmail(adminEmail);
        admin.setNombre("Administrador");
        admin.setPassword(new BCryptPasswordEncoder().encode(adminPassword));
        admin.getRoles().add(roles.findByNombre("ADMIN").orElseThrow());
        usuarios.save(admin);
    }
}
