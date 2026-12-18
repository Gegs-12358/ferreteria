package com.ferremas.auth;

import com.ferremas.auth.config.DatosIniciales;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.repository.UsuarioRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.DefaultApplicationArguments;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Administrador inicial desde el .env: se crea una vez y nunca pisa cuentas que ya existen. */
@SpringBootTest
class DatosInicialesTests {

    @Autowired RolRepository roles;
    @Autowired UsuarioRepository usuarios;

    @BeforeEach
    void limpiar() {
        usuarios.deleteAll();
    }

    private void arrancar(String email, String clave, String nombre, String rut, String personal) {
        new DatosIniciales(roles, usuarios, email, clave, nombre, rut, personal).run(new DefaultApplicationArguments());
    }

    @Test
    void creaElAdminConCorreoYClaveUnaSolaVez() {
        arrancar(" Admin@Prueba.cl ", "Admin.Prueba.2026", "", "", "");
        Usuario admin = usuarios.findByEmail("admin@prueba.cl").orElseThrow();
        assertThat(admin.getRol()).isEqualTo("ADMIN");
        assertThat(admin.debeCambiarClave()).isFalse();

        arrancar("admin@prueba.cl", "Otra.Clave.2026", "", "", "");  // Reiniciar no cambia la clave
        String hash = usuarios.findByEmail("admin@prueba.cl").orElseThrow().getPassword();
        assertThat(new BCryptPasswordEncoder().matches("Admin.Prueba.2026", hash)).isTrue();
    }

    @Test
    void creaElAdminDelCasoConSuRutYCorreoPersonal() {
        arrancar("", "", "María José Núñez", "11.111.111-1", "Maria@Gmail.com");
        Usuario admin = usuarios.findByEmail("maria.jose.nunez@ferremas.cl").orElseThrow();
        assertThat(admin.debeCambiarClave()).isTrue();
        assertThat(admin.getCorreoPersonal()).isEqualTo("maria@gmail.com");
        assertThat(new BCryptPasswordEncoder().matches("111111111", admin.getPassword())).isTrue();
    }

    @Test
    void completaElCorreoPersonalSiFaltaba() {
        arrancar("", "", "Juan Pérez", "12.345.678-5", "");
        assertThat(usuarios.findByEmail("juan.perez@ferremas.cl").orElseThrow().getCorreoPersonal()).isNull();
        arrancar("", "", "Juan Pérez", "12.345.678-5", "juan@gmail.com");
        assertThat(usuarios.findByEmail("juan.perez@ferremas.cl").orElseThrow().getCorreoPersonal())
                .isEqualTo("juan@gmail.com");
        arrancar("", "", "Juan Pérez", "12.345.678-5", "otro@gmail.com");  // Si ya tenía uno, no se pisa
        assertThat(usuarios.findByEmail("juan.perez@ferremas.cl").orElseThrow().getCorreoPersonal())
                .isEqualTo("juan@gmail.com");
    }

    @Test
    void datosMalosDetienenElArranque() {
        assertThatThrownBy(() -> arrancar("admin@prueba.cl", "corta", "", "", ""))
                .hasMessageContaining("ADMIN_PASSWORD");
        assertThatThrownBy(() -> arrancar("", "", "Juan Pérez", "12.345.678-9", ""))
                .hasMessageContaining("ADMIN_RUT");
        assertThatThrownBy(() -> arrancar("", "", "  ", "12.345.678-5", ""))
                .hasMessageContaining("ADMIN_NOMBRE");
        assertThat(usuarios.count()).isZero();
    }
}
