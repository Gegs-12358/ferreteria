package com.ferremas.auth;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.ferremas.auth.model.Rol;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.repository.UsuarioRepository;
import com.ferremas.auth.security.JwtUtil;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.test.web.servlet.MockMvc;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.is;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Lo que hace el administrador en la pantalla de Usuarios: ver, editar y eliminar cuentas. */
@SpringBootTest
@AutoConfigureMockMvc
class UsuariosAdminTests {

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @Autowired UsuarioRepository usuarios;
    @Autowired RolRepository roles;
    @Autowired JwtUtil jwt;

    String admin;
    UUID clienteId;

    @BeforeEach
    void datos() {
        usuarios.deleteAll();
        crear("admin@prueba.cl", "ADMIN");
        clienteId = crear("cliente@prueba.cl", "CLIENTE").getId();
        admin = "Bearer " + jwt.generateToken("admin@prueba.cl", "Admin", "ADMIN");
    }

    private Usuario crear(String email, String rol) {
        Usuario u = new Usuario();
        u.setEmail(email);
        u.setNombre("Prueba");
        u.setPassword(new BCryptPasswordEncoder().encode("Secreta.2026"));
        u.getRoles().add(roles.findByNombre(rol).orElseThrow());
        return usuarios.save(u);
    }

    private Map<String, Object> datosCliente() {
        Map<String, Object> datos = new HashMap<>();
        datos.put("email", "cliente@prueba.cl");
        datos.put("nombre", "Carla");
        datos.put("apellido", "Rojas");
        datos.put("telefono", "+56911112222");
        datos.put("direccion", "Av. Siempre Viva 123");
        datos.put("tipoCliente", "profesional");
        datos.put("newsletter", true);
        return datos;
    }

    private int editar(UUID id, Map<String, Object> datos) throws Exception {
        return mvc.perform(put("/api/auth/usuarios/" + id).header("Authorization", admin)
                .contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(datos)))
                .andReturn().getResponse().getStatus();
    }

    @Test
    void verUnUsuarioPorSuId() throws Exception {
        mvc.perform(get("/api/auth/usuarios/" + clienteId).header("Authorization", admin))
                .andExpect(status().isOk()).andExpect(jsonPath("$.email", is("cliente@prueba.cl")))
                .andExpect(jsonPath("$.password").doesNotExist());
        mvc.perform(get("/api/auth/usuarios/" + UUID.randomUUID()).header("Authorization", admin))
                .andExpect(status().isNotFound());
    }

    @Test
    void editarGuardaLosDatosYElRol() throws Exception {
        Map<String, Object> datos = datosCliente();
        datos.put("rol", "VENDEDOR");
        assertThat(editar(clienteId, datos)).isEqualTo(200);
        Usuario u = usuarios.findById(clienteId).orElseThrow();
        assertThat(u.getRol()).isEqualTo("VENDEDOR");
        assertThat(u.getApellido()).isEqualTo("Rojas");
        assertThat(u.getTipoCliente()).isEqualTo("profesional");
        assertThat(u.getNewsletter()).isTrue();
        assertThat(u.debeCambiarClave()).isFalse();  // Sin contraseña nueva, la clave no cambia

        datos.put("rol", "INVENTADO");
        assertThat(editar(clienteId, datos)).isEqualTo(200);
        assertThat(usuarios.findById(clienteId).orElseThrow().getRol()).isEqualTo("VENDEDOR");  // Un rol que no existe se ignora
    }

    @Test
    void editarValidaLosDatos() throws Exception {
        Map<String, Object> datos = datosCliente();
        datos.put("email", "admin@prueba.cl");
        assertThat(editar(clienteId, datos)).isEqualTo(409);  // Correo de otra cuenta
        datos.put("email", "no-es-correo");
        assertThat(editar(clienteId, datos)).isEqualTo(400);
        datos.put("email", "cliente@prueba.cl");
        datos.put("password", "corta");
        assertThat(editar(clienteId, datos)).isEqualTo(400);
        assertThat(editar(UUID.randomUUID(), datosCliente())).isEqualTo(404);
    }

    @Test
    void eliminarUnUsuario() throws Exception {
        mvc.perform(delete("/api/auth/usuarios/" + clienteId).header("Authorization", admin)).andExpect(status().isOk());
        assertThat(usuarios.existsById(clienteId)).isFalse();
        mvc.perform(delete("/api/auth/usuarios/" + clienteId).header("Authorization", admin)).andExpect(status().isNotFound());
    }

    @Test
    void elTokenDiceQuienEs() throws Exception {
        mvc.perform(get("/api/auth/usuario").header("Authorization", admin))
                .andExpect(status().isOk()).andExpect(jsonPath("$.email", is("admin@prueba.cl")));
        mvc.perform(get("/api/auth/usuario").header("Authorization", "Bearer token-falso"))
                .andExpect(status().isForbidden());
    }

    @Test
    void unTokenDeUnaCuentaEliminadaYaNoSirve() throws Exception {
        String borrado = "Bearer " + jwt.generateToken("borrado@prueba.cl", "X", "ADMIN");
        mvc.perform(get("/api/auth/usuarios").header("Authorization", borrado)).andExpect(status().isForbidden());
    }

    @Test
    void loginSinDatosNoEntra() throws Exception {
        for (String cuerpo : new String[]{"{}", "{\"email\":\"cliente@prueba.cl\"}", "{\"password\":\"Secreta.2026\"}"}) {
            mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON).content(cuerpo))
                    .andExpect(status().isUnauthorized());
        }
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"cliente@prueba.cl\",\"password\":\"Otra.2026\"}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void crearUsuarioConCorreoRepetidoOSinRol() throws Exception {
        Map<String, Object> datos = new HashMap<>(Map.of("email", "cliente@prueba.cl", "password", "Temporal.2026",
                "nombre", "Repetido"));
        mvc.perform(post("/api/auth/usuarios").header("Authorization", admin).contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(datos))).andExpect(status().isConflict());
        datos.put("email", "sinrol@prueba.cl");
        mvc.perform(post("/api/auth/usuarios").header("Authorization", admin).contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(datos)))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.rol", is("CLIENTE")));
        assertThat(usuarios.findByEmail("sinrol@prueba.cl").map(Usuario::getRol)).hasValue("CLIENTE");
        Rol sinUso = roles.findByNombre("CONTADOR").orElseThrow();
        assertThat(sinUso.getNombre()).isEqualTo("CONTADOR");
    }

    @Test
    void laDocumentacionEsPublica() throws Exception {
        mvc.perform(get("/v3/api-docs")).andExpect(status().isOk())
                .andExpect(jsonPath("$.info.title", containsString("API de usuarios")))
                .andExpect(jsonPath("$.paths['/api/auth/login']").exists());
        mvc.perform(get("/swagger-ui.html")).andExpect(status().is3xxRedirection());
    }
}
