package com.ferremas.auth;

import com.ferremas.auth.service.Rut;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import static org.assertj.core.api.Assertions.assertThat;

/** RUT chileno: formatos aceptados y dígito verificador. */
class RutTests {

    @ParameterizedTest
    @ValueSource(strings = {"12.345.678-5", "12345678-5", "123456785", " 12 345 678-5 ", "7.654.321-6", "11.111.111-1",
            "10.000.013-K", "10000013k", "1.000.003-3", "1.000.013-0"})
    void rutsValidos(String rut) {
        assertThat(Rut.esValido(rut)).as(rut).isTrue();
    }

    @ParameterizedTest
    @ValueSource(strings = {"12.345.678-9", "123", "abc", "", "12.345.678", "123456789012", "12.345.678-X"})
    void rutsInvalidos(String rut) {
        assertThat(Rut.esValido(rut)).as(rut).isFalse();
    }

    @org.junit.jupiter.api.Test
    void normalizarQuitaPuntosYGuion() {
        assertThat(Rut.normalizar("12.345.678-5")).isEqualTo("123456785");
        assertThat(Rut.normalizar("10.000.013-k")).isEqualTo("10000013K");
        assertThat(Rut.normalizar(null)).isEmpty();
        assertThat(Rut.normalizar("hola")).isEmpty();
    }
}
