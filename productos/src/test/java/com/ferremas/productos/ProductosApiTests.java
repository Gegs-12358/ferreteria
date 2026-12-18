package com.ferremas.productos;

import com.ferremas.productos.model.Producto;
import com.ferremas.productos.repository.ProductoRepository;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpMethod;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockMultipartHttpServletRequestBuilder;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.Date;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.is;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Crear, editar, buscar y ver productos, con todos sus campos. */
@SpringBootTest
@AutoConfigureMockMvc
class ProductosApiTests {

    @Autowired MockMvc mvc;
    @Autowired ProductoRepository productos;
    @Value("${jwt.secret}") String secreto;

    private static final byte[] FOTO = {1, 2, 3, 4};

    @BeforeEach
    void limpiar() {
        productos.deleteAll();
    }

    private String bearer(String rol) {
        return "Bearer " + Jwts.builder().setSubject("a@prueba.cl").claim("rol", rol)
                .setExpiration(new Date(System.currentTimeMillis() + 60000))
                .signWith(Keys.hmacShaKeyFor(secreto.getBytes(StandardCharsets.UTF_8))).compact();
    }

    /** Formulario completo, como lo envía la pantalla de inventario. */
    private MockMultipartHttpServletRequestBuilder formulario(HttpMethod metodo, String ruta, String nombre) {
        return (MockMultipartHttpServletRequestBuilder) multipart(metodo, ruta)
                .param("nombre", nombre).param("descripcion", "Para uso profesional")
                .param("precio", "89090").param("precioOferta", "79990").param("stock", "12")
                .param("estado", "activo").param("categoriaId", "4").param("marca", "Bosch")
                .param("modelo", "GSB 13 RE").param("codigoBarras", "7891234567890").param("proveedor", "Bosch Chile")
                .param("color", "Azul").param("tamano", "Mediano").param("unidadMedida", "unidad")
                .param("ubicacion", "Pasillo 3").param("oferta", "1").param("destacado", "1");
    }

    private Long guardar(String nombre, String marca, long categoria) {
        Producto p = new Producto();
        p.setNombre(nombre);
        p.setMarca(marca);
        p.setPrecio(new BigDecimal("1000"));
        p.setStock(1);
        p.setCategoriaId(categoria);
        p.setImagen(FOTO);
        return productos.save(p).getId();
    }

    @Test
    void elAdminCreaUnProductoConTodosSusCampos() throws Exception {
        String cuerpo = mvc.perform(formulario(HttpMethod.POST, "/productos", "Taladro percutor")
                        .file(new MockMultipartFile("imagen", "taladro.jpg", "image/jpeg", FOTO))
                        .header("Authorization", bearer("ADMIN")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.nombre", is("Taladro percutor")))
                .andExpect(jsonPath("$.oferta", is(true)))
                .andExpect(jsonPath("$.destacado", is(true)))
                .andExpect(jsonPath("$.imagen", is(Base64.getEncoder().encodeToString(FOTO))))
                .andReturn().getResponse().getContentAsString();
        assertThat(cuerpo).contains("\"precioOferta\":79990", "\"codigoBarras\":\"7891234567890\"",
                "\"proveedor\":\"Bosch Chile\"", "\"ubicacion\":\"Pasillo 3\"", "\"tamano\":\"Mediano\"",
                "\"unidadMedida\":\"unidad\"", "\"color\":\"Azul\"", "\"modelo\":\"GSB 13 RE\"", "\"fechaCreacion\"");

        Producto guardado = productos.findAll().get(0);
        assertThat(guardado.getPrecio()).isEqualByComparingTo("89090");
        assertThat(guardado.getStock()).isEqualTo(12);
        assertThat(guardado.getFechaCreacion()).isNotNull();
        mvc.perform(get("/productos/" + guardado.getId())).andExpect(jsonPath("$.marca", is("Bosch")));
    }

    @Test
    void sinOfertaNiImagenQuedanVacios() throws Exception {
        mvc.perform(multipart("/productos").param("nombre", "Clavos").param("precio", "990").param("stock", "100")
                        .param("estado", "activo").param("categoriaId", "6").header("Authorization", bearer("BODEGUERO")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.oferta", is(false)))
                .andExpect(jsonPath("$.destacado", is(false)))
                .andExpect(jsonPath("$.imagen").doesNotExist());
    }

    @Test
    void crearExigeRolYLosDatosObligatorios() throws Exception {
        mvc.perform(formulario(HttpMethod.POST, "/productos", "X")).andExpect(status().isUnauthorized());
        mvc.perform(formulario(HttpMethod.POST, "/productos", "X").header("Authorization", bearer("VENDEDOR")))
                .andExpect(status().isForbidden());
        mvc.perform(multipart("/productos").param("nombre", "Sin precio").param("stock", "1").param("estado", "activo")
                        .param("categoriaId", "1").header("Authorization", bearer("ADMIN")))
                .andExpect(status().isBadRequest());
        assertThat(productos.count()).isZero();
    }

    @Test
    void editarConPutCambiaTodoYReemplazaLaImagen() throws Exception {
        Long id = guardar("Martillo", "Stanley", 1);
        byte[] nueva = {9, 9};
        mvc.perform(formulario(HttpMethod.PUT, "/productos/" + id, "Martillo de goma")
                        .file(new MockMultipartFile("imagen", "m.png", "image/png", nueva))
                        .header("Authorization", bearer("BODEGUERO")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.nombre", is("Martillo de goma")));
        Producto p = productos.findById(id).orElseThrow();
        assertThat(p.getMarca()).isEqualTo("Bosch");
        assertThat(p.getImagen()).isEqualTo(nueva);
        assertThat(p.getFechaActualizacion()).isNotNull();
    }

    @Test
    void editarConPatchSinImagenConservaLaAnterior() throws Exception {
        Long id = guardar("Martillo", "Stanley", 1);
        mvc.perform(formulario(HttpMethod.PATCH, "/productos/" + id, "Martillo carpintero")
                        .header("Authorization", bearer("ADMIN")))
                .andExpect(status().isOk());
        Producto p = productos.findById(id).orElseThrow();
        assertThat(p.getNombre()).isEqualTo("Martillo carpintero");
        assertThat(p.getImagen()).isEqualTo(FOTO);
        assertThat(p.getOferta()).isTrue();
    }

    @Test
    void editarUnProductoQueNoExisteDevuelve404() throws Exception {
        for (HttpMethod metodo : new HttpMethod[]{HttpMethod.PUT, HttpMethod.PATCH}) {
            mvc.perform(formulario(metodo, "/productos/999999", "X").header("Authorization", bearer("ADMIN")))
                    .andExpect(status().isNotFound());
        }
    }

    @Test
    void laBusquedaRevisaNombreMarcaCategoriaCodigoYProveedor() throws Exception {
        guardar("Taladro inalámbrico", "Bosch", 4);
        guardar("Sierra circular", "Makita", 5);
        Producto conCodigo = productos.findById(guardar("Lija", "3M", 7)).orElseThrow();
        conCodigo.setCodigoBarras("FER-555");
        conCodigo.setProveedor("Distribuidora Sur");
        productos.save(conCodigo);

        mvc.perform(get("/productos/buscar").param("query", "TALADRO")).andExpect(jsonPath("$", hasSize(1)));
        mvc.perform(get("/productos/buscar").param("query", "makita")).andExpect(jsonPath("$[0].nombre", is("Sierra circular")));
        mvc.perform(get("/productos/buscar").param("query", "5")).andExpect(jsonPath("$", hasSize(2)));  // Categoría 5 y FER-555
        mvc.perform(get("/productos/buscar").param("query", "sur")).andExpect(jsonPath("$[0].nombre", is("Lija")));
        mvc.perform(get("/productos/buscar").param("query", "   ")).andExpect(jsonPath("$", hasSize(0)));
        mvc.perform(get("/productos/buscar")).andExpect(jsonPath("$", hasSize(0)));
        mvc.perform(get("/productos")).andExpect(jsonPath("$", hasSize(3)));
    }

    @Test
    void unTokenSinRolNoDaPermisos() throws Exception {
        Long id = guardar("Martillo", "Stanley", 1);
        String sinRol = "Bearer " + Jwts.builder().setSubject("a@prueba.cl")
                .setExpiration(new Date(System.currentTimeMillis() + 60000))
                .signWith(Keys.hmacShaKeyFor(secreto.getBytes(StandardCharsets.UTF_8))).compact();
        mvc.perform(delete("/productos/" + id).header("Authorization", sinRol)).andExpect(status().isUnauthorized());
        mvc.perform(delete("/productos/" + id).header("Authorization", "Basic abc")).andExpect(status().isUnauthorized());
        assertThat(productos.existsById(id)).isTrue();
    }

    @Test
    void rutasDesconocidasQuedanCerradas() throws Exception {
        mvc.perform(get("/otra-cosa").header("Authorization", bearer("ADMIN"))).andExpect(status().isForbidden());
    }

    @Test
    void laDocumentacionEsPublica() throws Exception {
        mvc.perform(get("/v3/api-docs")).andExpect(status().isOk())
                .andExpect(jsonPath("$.info.title", containsString("API de productos")))
                .andExpect(jsonPath("$.paths['/productos/buscar']").exists())
                .andExpect(jsonPath("$.components.securitySchemes.token.scheme", is("bearer")));
        mvc.perform(get("/swagger-ui.html")).andExpect(status().is3xxRedirection());
    }
}
