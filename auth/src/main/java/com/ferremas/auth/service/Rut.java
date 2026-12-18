package com.ferremas.auth.service;

/** RUT chileno: lo deja sin puntos ni guion y revisa el dígito verificador (módulo 11). */
public final class Rut {

    private Rut() {
    }

    /** "12.345.678-5" → "123456785". Devuelve "" si el texto no parece un RUT. */
    public static String normalizar(String texto) {
        if (texto == null) {
            return "";
        }
        String limpio = texto.replace(".", "").replace("-", "").replace(" ", "").toUpperCase();
        return limpio.matches("\\d{7,8}[0-9K]") ? limpio : "";
    }

    public static boolean esValido(String texto) {
        String rut = normalizar(texto);
        if (rut.isEmpty()) {
            return false;
        }
        String cuerpo = rut.substring(0, rut.length() - 1);
        int suma = 0;
        int factor = 2;
        for (int i = cuerpo.length() - 1; i >= 0; i--) {
            suma += (cuerpo.charAt(i) - '0') * factor;
            factor = factor == 7 ? 2 : factor + 1;
        }
        int resto = 11 - (suma % 11);
        char esperado = resto == 11 ? '0' : resto == 10 ? 'K' : (char) ('0' + resto);
        return rut.charAt(rut.length() - 1) == esperado;
    }
}
