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
import org.springframework.test.web.servlet.MockMvc;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.Date;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
class SeguridadProductosTests {

    @Autowired MockMvc mvc;
    @Autowired ProductoRepository productos;
    @Value("${jwt.secret}") String secreto;
    Long id;

    @BeforeEach
    void datos() {
        productos.deleteAll();
        Producto p = new Producto();
        p.setNombre("Martillo");
        p.setMarca("Stanley");
        p.setPrecio(new BigDecimal("9990"));
        p.setStock(5);
        id = productos.save(p).getId();
    }

    private String bearer(String rol, String clave, long duracionMs) {
        return "Bearer " + Jwts.builder().setSubject("a@prueba.cl").claim("rol", rol)
                .setExpiration(new Date(System.currentTimeMillis() + duracionMs))
                .signWith(Keys.hmacShaKeyFor(clave.getBytes(StandardCharsets.UTF_8))).compact();
    }

    private String bearer(String rol) {
        return bearer(rol, secreto, 60000);
    }

    @Test
    void elCatalogoEsPublico() throws Exception {
        mvc.perform(get("/productos")).andExpect(status().isOk());
        mvc.perform(get("/productos/" + id)).andExpect(status().isOk());
    }

    @Test
    void borrarExigeToken() throws Exception {
        mvc.perform(delete("/productos/" + id)).andExpect(status().isUnauthorized());
        mvc.perform(delete("/productos/" + id).header("Authorization", bearer("CLIENTE"))).andExpect(status().isForbidden());
        assertThat(productos.existsById(id)).isTrue();
        mvc.perform(delete("/productos/" + id).header("Authorization", bearer("BODEGUERO"))).andExpect(status().isNoContent());
        assertThat(productos.existsById(id)).isFalse();
    }

    @Test
    void productoInexistenteDevuelve404() throws Exception {
        mvc.perform(get("/productos/999999")).andExpect(status().isNotFound());
        mvc.perform(delete("/productos/999999").header("Authorization", bearer("ADMIN"))).andExpect(status().isNotFound());
    }

    @Test
    void cambiarElPrecioExigeRol() throws Exception {
        mvc.perform(multipart("/productos/" + id).with(r -> { r.setMethod("PATCH"); return r; })
                        .param("nombre", "Martillo").param("precio", "1").param("stock", "5")
                        .param("estado", "activo").param("categoriaId", "1"))
                .andExpect(status().isUnauthorized());
        assertThat(productos.findById(id).orElseThrow().getPrecio()).isEqualByComparingTo("9990");
    }

    @Test
    void rechazaTokenFalsoOVencido() throws Exception {
        String falso = bearer("ADMIN", "otra-clave-distinta-de-mas-de-32-caracteres", 60000);
        mvc.perform(delete("/productos/" + id).header("Authorization", falso)).andExpect(status().isUnauthorized());
        mvc.perform(delete("/productos/" + id).header("Authorization", bearer("ADMIN", secreto, -1000)))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void descontarStockSoloServicioYSinQuedarNegativo() throws Exception {
        String ruta = "/productos/" + id + "/descontar-stock";
        mvc.perform(post(ruta).param("cantidad", "3").header("Authorization", bearer("ADMIN"))).andExpect(status().isForbidden());
        mvc.perform(post(ruta).param("cantidad", "3").header("Authorization", bearer("SERVICIO"))).andExpect(status().isOk());
        mvc.perform(post(ruta).param("cantidad", "3").header("Authorization", bearer("SERVICIO"))).andExpect(status().isConflict());
        mvc.perform(post(ruta).param("cantidad", "-9").header("Authorization", bearer("SERVICIO"))).andExpect(status().isBadRequest());
        Producto p = productos.findById(id).orElseThrow();
        assertThat(p.getStock()).isEqualTo(2);
        assertThat(p.getMarca()).isEqualTo("Stanley"); // Antes, descontar stock borraba la marca y la descripción
    }
}
