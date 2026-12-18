package com.ferremas.auth;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.ferremas.auth.model.Rol;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.repository.UsuarioRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.http.MediaType;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.test.web.servlet.MockMvc;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
@ExtendWith(OutputCaptureExtension.class)
class SeguridadAuthTests {

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @Autowired UsuarioRepository usuarios;
    @Autowired RolRepository roles;

    @BeforeEach
    void datos() {
        usuarios.deleteAll();
        crear("admin@prueba.cl", "ADMIN");
        crear("cliente@prueba.cl", "CLIENTE");
    }

    private void crear(String email, String nombreRol) {
        Rol rol = roles.findByNombre(nombreRol).orElseGet(() -> {
            Rol r = new Rol();
            r.setNombre(nombreRol);
            return roles.save(r);
        });
        Usuario u = new Usuario();
        u.setEmail(email);
        u.setNombre("Prueba");
        u.setPassword(new BCryptPasswordEncoder().encode("Secreta.2026"));
        u.getRoles().add(rol);
        usuarios.save(u);
    }

    private String token(String email) throws Exception {
        String cuerpo = mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(Map.of("email", email, "password", "Secreta.2026"))))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        return json.readTree(cuerpo).get("token").asText();
    }

    @Test
    void elLoginNoEscribeLaContrasenaEnLosRegistros(CapturedOutput salida) throws Exception {
        token("cliente@prueba.cl");
        assertThat(salida.getAll()).doesNotContain("Secreta.2026");
    }

    @Test
    void elTokenLlevaElRolFirmado() throws Exception {
        String datos = new String(java.util.Base64.getUrlDecoder().decode(token("admin@prueba.cl").split("\\.")[1]));
        assertThat(json.readTree(datos).get("rol").asText()).isEqualTo("ADMIN");
    }

    @Test
    void soloElAdminVeUsuariosYNuncaLaContrasena() throws Exception {
        mvc.perform(get("/api/auth/usuarios").header("Authorization", "Bearer " + token("admin@prueba.cl")))
                .andExpect(status().isOk()).andExpect(content().string(not(containsString("password"))));
        mvc.perform(get("/api/auth/usuarios").header("Authorization", "Bearer " + token("cliente@prueba.cl")))
                .andExpect(status().isForbidden());
        mvc.perform(get("/api/auth/usuarios")).andExpect(status().isForbidden());
    }

    @Test
    void lasTablasYaNoQuedanExpuestasComoApi() throws Exception {
        String cliente = token("cliente@prueba.cl");
        for (String ruta : new String[]{"/usuarios", "/rols"}) {
            mvc.perform(get(ruta).header("Authorization", "Bearer " + cliente)).andExpect(status().isNotFound());
        }
    }

    private int registrar(Map<String, String> datos) throws Exception {
        return mvc.perform(post("/api/auth/registro").contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(datos))).andReturn().getResponse().getStatus();
    }

    @Test
    void elRegistroValidaLosDatos() throws Exception {
        assertThat(registrar(Map.of("email", "nuevo@prueba.cl", "password", "", "nombre", "N"))).isEqualTo(400);
        assertThat(registrar(Map.of("email", "nuevo@prueba.cl", "password", "corta", "nombre", "N"))).isEqualTo(400);
        assertThat(registrar(Map.of("email", "no-es-correo", "password", "Secreta.2026", "nombre", "N"))).isEqualTo(400);
        assertThat(registrar(Map.of("email", "nuevo@prueba.cl", "password", "Secreta.2026"))).isEqualTo(400);
        assertThat(registrar(Map.of("email", "CLIENTE@prueba.cl", "password", "Secreta.2026", "nombre", "N"))).isEqualTo(409);
        assertThat(registrar(Map.of("email", "Nuevo@Prueba.cl ", "password", "Secreta.2026", "nombre", "N"))).isEqualTo(200);
        token("nuevo@prueba.cl");
    }

    @Test
    void losRolesSeCreanAlArrancar() {
        for (String rol : new String[]{"CLIENTE", "ADMIN", "VENDEDOR", "BODEGUERO", "CONTADOR"}) {
            assertThat(roles.findByNombre(rol)).isPresent();
        }
    }

    @Test
    void registrarseComoAdminNoFunciona() throws Exception {
        mvc.perform(post("/api/auth/registro").contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(
                Map.of("email", "x@prueba.cl", "password", "Secreta.2026", "nombre", "X", "rol", "ADMIN"))))
                .andExpect(status().isOk());
        assertThat(usuarios.findByEmail("x@prueba.cl").orElseThrow().getRol()).isEqualTo("CLIENTE");
    }
}
