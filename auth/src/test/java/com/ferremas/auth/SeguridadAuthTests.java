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

    // --- Administrador inicial: usuario por nombre, clave = RUT, cambio obligatorio ---

    private String crearAdminConRut() {
        Usuario u = new Usuario();
        u.setEmail("juan.perez@ferremas.cl");
        u.setNombre("Juan Pérez");
        u.setPassword(new BCryptPasswordEncoder().encode("123456785"));
        u.setDebeCambiarClave(true);
        u.getRoles().add(roles.findByNombre("ADMIN").orElseThrow());
        usuarios.save(u);
        return "juan.perez";
    }

    private com.fasterxml.jackson.databind.JsonNode login(String usuario, String clave, int estado) throws Exception {
        String cuerpo = mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(Map.of("email", usuario, "password", clave))))
                .andExpect(status().is(estado)).andReturn().getResponse().getContentAsString();
        return json.readTree(cuerpo);
    }

    private int cambiar(String tokenActual, String actual, String nueva) throws Exception {
        return mvc.perform(post("/api/auth/cambiar-clave").header("Authorization", "Bearer " + tokenActual)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(Map.of("actual", actual, "nueva", nueva))))
                .andReturn().getResponse().getStatus();
    }

    @Test
    void elAdminEntraConSuNombreYRutYDebeCambiarLaClave() throws Exception {
        String usuario = crearAdminConRut();
        var respuesta = login(usuario, "12.345.678-5", 200);  // El RUT sirve con o sin puntos y guion
        assertThat(respuesta.get("cambiar_clave").asBoolean()).isTrue();
        String inicial = respuesta.get("token").asText();

        // Con la clave inicial no puede hacer nada más que cambiarla
        mvc.perform(get("/api/auth/usuarios").header("Authorization", "Bearer " + inicial))
                .andExpect(status().isForbidden()).andExpect(content().string(containsString("cambiar")));

        assertThat(cambiar(inicial, "otra-cosa", "Nueva.Clave.2026")).isEqualTo(400);    // Actual incorrecta
        assertThat(cambiar(inicial, "123456785", "corta")).isEqualTo(400);              // Muy corta
        assertThat(cambiar(inicial, "123456785", "12.345.678-5")).isEqualTo(400);       // Sigue siendo el RUT
        assertThat(cambiar(inicial, "123456785", "Nueva.Clave.2026")).isEqualTo(200);

        // Ya no entra con el RUT; con la nueva sí, sin aviso de cambio y con todos sus permisos
        login(usuario, "12.345.678-5", 401);
        var despues = login(usuario, "Nueva.Clave.2026", 200);
        assertThat(despues.get("cambiar_clave").asBoolean()).isFalse();
        mvc.perform(get("/api/auth/usuarios").header("Authorization", "Bearer " + despues.get("token").asText()))
                .andExpect(status().isOk()).andExpect(content().string(not(containsString("12345678"))));
    }

    @Test
    void elRutSoloSirveMientrasLaClaveSeaLaInicial() throws Exception {
        crearAdminConRut();
        Usuario u = usuarios.findByEmail("juan.perez@ferremas.cl").orElseThrow();
        u.setDebeCambiarClave(false);
        usuarios.save(u);
        login("juan.perez", "12.345.678-5", 401);  // Con puntos ya no se acepta
        login("juan.perez", "123456785", 200);      // Solo exacta
    }

    @Test
    void cambiarLaClaveExigeSesion() throws Exception {
        mvc.perform(post("/api/auth/cambiar-clave").contentType(MediaType.APPLICATION_JSON)
                .content("{\"actual\":\"x\",\"nueva\":\"Nueva.Clave.2026\"}")).andExpect(status().isForbidden());
    }

    // --- El admin crea al personal con una clave temporal ---

    private int crearComo(String tokenAdmin, Map<String, String> datos) throws Exception {
        return mvc.perform(post("/api/auth/usuarios").header("Authorization", "Bearer " + tokenAdmin)
                        .contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(datos)))
                .andReturn().getResponse().getStatus();
    }

    @Test
    void elAdminCreaUnVendedorQueDebeCambiarSuClave() throws Exception {
        String admin = token("admin@prueba.cl");
        Map<String, String> vendedor = Map.of("email", "vendedor@prueba.cl", "password", "Temporal.2026",
                "nombre", "Vero", "rol", "VENDEDOR");
        assertThat(crearComo(admin, vendedor)).isEqualTo(201);
        assertThat(crearComo(admin, vendedor)).isEqualTo(409);  // Correo repetido
        assertThat(crearComo(admin, Map.of("email", "x@prueba.cl", "password", "Temporal.2026", "nombre", "X", "rol", "JEFE")))
                .isEqualTo(400);  // Rol inexistente
        assertThat(crearComo(admin, Map.of("email", "y@prueba.cl", "password", "corta", "nombre", "Y", "rol", "VENDEDOR")))
                .isEqualTo(400);

        var entrada = login("vendedor@prueba.cl", "Temporal.2026", 200);
        assertThat(entrada.get("rol").asText()).isEqualTo("VENDEDOR");
        assertThat(entrada.get("cambiar_clave").asBoolean()).isTrue();
        assertThat(cambiar(entrada.get("token").asText(), "Temporal.2026", "Mi.Clave.Propia.2026")).isEqualTo(200);
        assertThat(login("vendedor@prueba.cl", "Mi.Clave.Propia.2026", 200).get("cambiar_clave").asBoolean()).isFalse();
    }

    @Test
    void soloElAdminCreaUsuarios() throws Exception {
        Map<String, String> datos = Map.of("email", "z@prueba.cl", "password", "Temporal.2026", "nombre", "Z", "rol", "ADMIN");
        assertThat(crearComo(token("cliente@prueba.cl"), datos)).isEqualTo(403);
        mvc.perform(post("/api/auth/usuarios").contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(datos)))
                .andExpect(status().isForbidden());
        assertThat(usuarios.findByEmail("z@prueba.cl")).isEmpty();
    }

    @Test
    void siElAdminCambiaLaClaveDeAlguienEsTemporal() throws Exception {
        String id = usuarios.findByEmail("cliente@prueba.cl").orElseThrow().getId().toString();
        mvc.perform(put("/api/auth/usuarios/" + id).header("Authorization", "Bearer " + token("admin@prueba.cl"))
                .contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(Map.of(
                        "email", "cliente@prueba.cl", "nombre", "Prueba", "password", "Reseteada.2026"))))
                .andExpect(status().isOk());
        assertThat(login("cliente@prueba.cl", "Reseteada.2026", 200).get("cambiar_clave").asBoolean()).isTrue();
    }
}
