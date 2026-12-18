package com.ferremas.auth.config;

import com.ferremas.auth.model.Rol;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.repository.UsuarioRepository;
import com.ferremas.auth.service.Rut;
import com.ferremas.auth.service.UsuarioService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Component;

import java.text.Normalizer;
import java.util.List;

/**
 * Crea los roles al arrancar, si faltan, y el administrador inicial la primera vez.
 *
 * Como pide el caso FERREMAS: con ADMIN_NOMBRE y ADMIN_RUT el usuario sale del nombre
 * ("Juan Pérez" → juan.perez) y la contraseña inicial es el RUT, que debe cambiarse en el primer inicio de sesión.
 * ADMIN_EMAIL y ADMIN_PASSWORD siguen disponibles para pruebas automáticas.
 * Nunca cambia usuarios que ya existen, salvo completar ADMIN_CORREO_PERSONAL si el admin no tenía uno.
 */
@Component
public class DatosIniciales implements ApplicationRunner {

    private static final List<String> ROLES = List.of("CLIENTE", "ADMIN", "VENDEDOR", "BODEGUERO", "CONTADOR");

    private final RolRepository roles;
    private final UsuarioRepository usuarios;
    private final String adminEmail;
    private final String adminPassword;
    private final String adminNombre;
    private final String adminRut;
    private final String adminCorreoPersonal;
    private static final Logger log = LoggerFactory.getLogger(DatosIniciales.class);

    public DatosIniciales(RolRepository roles, UsuarioRepository usuarios,
                          @Value("${ADMIN_EMAIL:}") String adminEmail,
                          @Value("${ADMIN_PASSWORD:}") String adminPassword,
                          @Value("${ADMIN_NOMBRE:}") String adminNombre,
                          @Value("${ADMIN_RUT:}") String adminRut,
                          @Value("${ADMIN_CORREO_PERSONAL:}") String adminCorreoPersonal) {
        this.roles = roles;
        this.usuarios = usuarios;
        this.adminEmail = adminEmail.trim().toLowerCase();
        this.adminPassword = adminPassword;
        this.adminNombre = adminNombre.trim();
        this.adminRut = adminRut.trim();
        this.adminCorreoPersonal = adminCorreoPersonal.trim().toLowerCase();
    }

    /** "Juan Pérez" → "juan.perez" */
    static String usuarioDesdeNombre(String nombre) {
        String sinTildes = Normalizer.normalize(nombre, Normalizer.Form.NFD).replaceAll("\\p{M}", "");
        return sinTildes.toLowerCase().replaceAll("[^a-z0-9]+", ".").replaceAll("^\\.|\\.$", "");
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
        crearAdminConRut();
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

    private void crearAdminConRut() {
        if (adminRut.isEmpty()) {
            return;
        }
        if (!Rut.esValido(adminRut)) {
            throw new IllegalStateException("ADMIN_RUT no es un RUT válido (revisa el dígito verificador)");
        }
        String usuario = usuarioDesdeNombre(adminNombre);
        if (usuario.isEmpty()) {
            throw new IllegalStateException("Falta ADMIN_NOMBRE para crear el usuario del administrador");
        }
        String email = UsuarioService.correoDe(usuario);
        String personal = UsuarioService.limpiarCorreo(adminCorreoPersonal);
        var existente = usuarios.findByEmail(email);
        if (existente.isPresent()) {
            // Solo completa el correo personal si falta: así el admin puede recuperar su clave por correo
            if (personal != null && existente.get().getCorreoPersonal() == null) {
                existente.get().setCorreoPersonal(personal);
                usuarios.save(existente.get());
            }
            return;
        }
        Usuario admin = new Usuario();
        admin.setEmail(email);
        admin.setNombre(adminNombre);
        admin.setPassword(new BCryptPasswordEncoder().encode(Rut.normalizar(adminRut)));
        admin.setDebeCambiarClave(true);
        admin.setCorreoPersonal(personal);
        admin.getRoles().add(roles.findByNombre("ADMIN").orElseThrow());
        usuarios.save(admin);
        log.info("Administrador inicial creado: usuario '{}'. Debe cambiar su contraseña al primer inicio de sesión.", usuario);
    }
}
