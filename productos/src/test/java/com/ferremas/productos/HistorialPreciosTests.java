package com.ferremas.productos;

import com.ferremas.productos.model.HistorialPrecio;
import com.ferremas.productos.repository.HistorialPrecioRepository;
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
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockMultipartHttpServletRequestBuilder;

import java.nio.charset.StandardCharsets;
import java.util.Date;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.is;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Cada cambio de precio queda guardado con quién lo hizo; los demás cambios no ensucian el historial. */
@SpringBootTest
@AutoConfigureMockMvc
class HistorialPreciosTests {

    @Autowired MockMvc mvc;
    @Autowired ProductoRepository productos;
    @Autowired HistorialPrecioRepository historial;
    @Value("${jwt.secret}") String secreto;

    @BeforeEach
    void limpiar() {
        historial.deleteAll();
        productos.deleteAll();
    }

    private String bearer(String rol, String email) {
        return "Bearer " + Jwts.builder().setSubject(email).claim("rol", rol)
                .setExpiration(new Date(System.currentTimeMillis() + 60000))
                .signWith(Keys.hmacShaKeyFor(secreto.getBytes(StandardCharsets.UTF_8))).compact();
    }

    private MockMultipartHttpServletRequestBuilder formulario(HttpMethod metodo, String ruta, String precio, String oferta) {
        MockMultipartHttpServletRequestBuilder pedido = (MockMultipartHttpServletRequestBuilder) multipart(metodo, ruta)
                .param("nombre", "Taladro").param("precio", precio).param("stock", "5")
                .param("estado", "activo").param("categoriaId", "4");
        if (oferta != null) {
            pedido.param("precioOferta", oferta);
        }
        return pedido;
    }

    private Long crear(String precio) throws Exception {
        String cuerpo = mvc.perform(formulario(HttpMethod.POST, "/productos", precio, null)
                        .header("Authorization", bearer("ADMIN", "admin@ferremas.cl")))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        return Long.valueOf(cuerpo.replaceAll(".*\"id\":(\\d+).*", "$1"));
    }

    private List<HistorialPrecio> de(Long id) {
        return historial.findByProductoIdOrderByFechaDescIdDesc(id);
    }

    @Test
    void crearAnotaElPrecioInicial() throws Exception {
        Long id = crear("89090");
        List<HistorialPrecio> cambios = de(id);
        assertThat(cambios).hasSize(1);
        assertThat(cambios.get(0).getPrecioAnterior()).isNull();
        assertThat(cambios.get(0).getPrecioNuevo()).isEqualByComparingTo("89090");
        assertThat(cambios.get(0).getUsuario()).isEqualTo("admin@ferremas.cl");
        assertThat(cambios.get(0).getFecha()).isNotNull();
    }

    @Test
    void cadaCambioDePrecioOOfertaQuedaConQuienLoHizo() throws Exception {
        Long id = crear("89090");
        String bodeguero = bearer("BODEGUERO", "bodega@ferremas.cl");
        mvc.perform(formulario(HttpMethod.PUT, "/productos/" + id, "84990", null).header("Authorization", bodeguero))
                .andExpect(status().isOk());
        mvc.perform(formulario(HttpMethod.PATCH, "/productos/" + id, "84990", "79990").header("Authorization", bodeguero))
                .andExpect(status().isOk());

        List<HistorialPrecio> cambios = de(id);
        assertThat(cambios).hasSize(3);
        HistorialPrecio oferta = cambios.get(0);
        assertThat(oferta.getPrecioAnterior()).isEqualByComparingTo("84990");
        assertThat(oferta.getPrecioOfertaAnterior()).isNull();
        assertThat(oferta.getPrecioOfertaNuevo()).isEqualByComparingTo("79990");
        HistorialPrecio rebaja = cambios.get(1);
        assertThat(rebaja.getPrecioAnterior()).isEqualByComparingTo("89090");
        assertThat(rebaja.getPrecioNuevo()).isEqualByComparingTo("84990");
        assertThat(rebaja.getUsuario()).isEqualTo("bodega@ferremas.cl");
        assertThat(rebaja.getProductoId()).isEqualTo(id);
        assertThat(rebaja.getId()).isNotNull();
    }

    @Test
    void editarSinCambiarElPrecioNoAnotaNada() throws Exception {
        Long id = crear("89090");
        // 89090.00 es el mismo precio que 89090
        mvc.perform(formulario(HttpMethod.PUT, "/productos/" + id, "89090.00", null)
                        .header("Authorization", bearer("ADMIN", "admin@ferremas.cl")))
                .andExpect(status().isOk());
        assertThat(de(id)).hasSize(1);
    }

    @Test
    void elHistorialEsSoloParaElPersonal() throws Exception {
        Long id = crear("89090");
        String ruta = "/productos/" + id + "/historial-precios";
        mvc.perform(get(ruta)).andExpect(status().isUnauthorized());
        mvc.perform(get(ruta).header("Authorization", bearer("CLIENTE", "c@prueba.cl"))).andExpect(status().isForbidden());
        for (String rol : new String[]{"ADMIN", "BODEGUERO", "VENDEDOR", "CONTADOR"}) {
            mvc.perform(get(ruta).header("Authorization", bearer(rol, "x@ferremas.cl")))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$", hasSize(1)))
                    .andExpect(jsonPath("$[0].usuario", is("admin@ferremas.cl")));
        }
    }

    @Test
    void elHistorialSigueDespuesDeEliminarElProducto() throws Exception {
        Long id = crear("89090");
        String admin = bearer("ADMIN", "admin@ferremas.cl");
        mvc.perform(delete("/productos/" + id).header("Authorization", admin)).andExpect(status().isNoContent());
        mvc.perform(get("/productos/" + id + "/historial-precios").header("Authorization", admin))
                .andExpect(jsonPath("$", hasSize(1)));
    }
}
