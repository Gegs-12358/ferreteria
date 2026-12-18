package com.ferremas.auth.service;

import com.ferremas.auth.dto.UsuarioDTO;
import com.ferremas.auth.model.Rol;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.repository.UsuarioRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.util.*;
import java.util.regex.Pattern;

@Service
public class UsuarioService {
    @Autowired
    private UsuarioRepository usuarioRepository;
    @Autowired
    private RolRepository rolRepository;

    private BCryptPasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    private static final Pattern EMAIL = Pattern.compile("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$");

    /** Devuelve el problema de los datos, o null si están bien. */
    public String validar(UsuarioDTO dto, boolean exigirPassword, UUID idActual) {
        if (dto == null || dto.email == null || !EMAIL.matcher(dto.email.trim()).matches()) {
            return "Ingresa un correo válido";
        }
        if (dto.nombre == null || dto.nombre.isBlank()) {
            return "Ingresa tu nombre";
        }
        if (dto.correoPersonal != null && !dto.correoPersonal.isBlank() && !EMAIL.matcher(dto.correoPersonal.trim()).matches()) {
            return "El correo personal no es válido";
        }
        boolean traePassword = dto.password != null && !dto.password.isEmpty();
        if ((exigirPassword || traePassword) && (dto.password == null || dto.password.length() < 8)) {
            return "La contraseña debe tener al menos 8 caracteres";
        }
        Optional<Usuario> existente = usuarioRepository.findByEmail(dto.email.trim().toLowerCase());
        if (existente.isPresent() && !existente.get().getId().equals(idActual)) {
            return "Ya existe una cuenta con ese correo";
        }
        return null;
    }

    /** Correo en minúsculas y sin espacios, o null si viene vacío. */
    public static String limpiarCorreo(String correo) {
        return correo == null || correo.isBlank() ? null : correo.trim().toLowerCase();
    }

    /**
     * La cuenta para recuperar la contraseña: por su correo o usuario, o por su correo personal
     * (solo si ese correo personal es de una única cuenta).
     */
    public Optional<Usuario> cuentaParaRecuperar(String identificador) {
        Optional<Usuario> cuenta = usuarioRepository.findByEmail(correoDe(identificador));
        if (cuenta.isEmpty() && identificador.contains("@")) {
            List<Usuario> porPersonal = usuarioRepository.findByCorreoPersonal(limpiarCorreo(identificador));
            if (porPersonal.size() == 1) {
                cuenta = Optional.of(porPersonal.get(0));
            }
        }
        return cuenta.filter(u -> !Boolean.FALSE.equals(u.getActivo()));
    }

    /** Adónde se envía el enlace: el correo personal si lo tiene, si no el de la cuenta. */
    public static String destinoRecuperacion(Usuario usuario) {
        return usuario.getCorreoPersonal() != null ? usuario.getCorreoPersonal() : usuario.getEmail();
    }

    public Usuario registrar(UsuarioDTO dto) {
        Usuario usuario = new Usuario();
        usuario.setEmail(dto.email.trim().toLowerCase());
        usuario.setPassword(passwordEncoder.encode(dto.password));
        usuario.setNombre(dto.nombre);
        usuario.setApellido(dto.apellido);
        usuario.setTelefono(dto.telefono);
        usuario.setFechaNacimiento(dto.fechaNacimiento);
        usuario.setDireccion(dto.direccion);
        usuario.setTipoCliente(dto.tipoCliente);
        usuario.setNewsletter(dto.newsletter);
        usuario.setCorreoPersonal(limpiarCorreo(dto.correoPersonal));

        Rol rol = rolRepository.findByNombre("CLIENTE").orElseGet(() -> {
            Rol nuevoRol = new Rol();
            nuevoRol.setNombre("CLIENTE");
            return rolRepository.save(nuevoRol);
        });
        usuario.getRoles().add(rol);

        return usuarioRepository.save(usuario);
    }

    /**
     * El administrador crea a vendedores, bodegueros y contadores (o a otro admin).
     * La contraseña que escribe es temporal: el usuario debe cambiarla en su primer inicio de sesión.
     */
    public Usuario crearPorAdmin(UsuarioDTO dto, Rol rol) {
        Usuario usuario = registrar(dto);
        usuario.getRoles().clear();
        usuario.getRoles().add(rol);
        usuario.setDebeCambiarClave(true);
        return usuarioRepository.save(usuario);
    }

    /** Acepta el correo o el usuario (sin @), que corresponde a usuario@ferremas.cl. */
    public static String correoDe(String identificador) {
        String limpio = identificador.trim().toLowerCase();
        return limpio.contains("@") ? limpio : limpio + "@" + DOMINIO_INTERNO;
    }

    public static final String DOMINIO_INTERNO = "ferremas.cl";

    public Optional<Usuario> login(String email, String password) {
        if (email == null || password == null) {
            return Optional.empty();
        }
        return usuarioRepository.findByEmail(correoDe(email))
                .filter(usuario -> claveCorrecta(usuario, password));
    }

    /** Con la clave inicial, el RUT sirve escrito con o sin puntos y guion. */
    public boolean claveCorrecta(Usuario usuario, String password) {
        if (password == null) {
            return false;
        }
        if (passwordEncoder.matches(password, usuario.getPassword())) {
            return true;
        }
        String rut = Rut.normalizar(password);
        return usuario.debeCambiarClave() && !rut.isEmpty() && passwordEncoder.matches(rut, usuario.getPassword());
    }

    /** Revisa la contraseña nueva. Devuelve el problema, o null si sirve. */
    private String problemaClaveNueva(Usuario usuario, String nueva) {
        if (nueva == null || nueva.length() < 8) {
            return "La contraseña nueva debe tener al menos 8 caracteres";
        }
        if (claveCorrecta(usuario, nueva) || !Rut.normalizar(nueva).isEmpty()) {
            return "La contraseña nueva no puede ser la anterior ni un RUT";
        }
        return null;
    }

    // --- Recuperar la contraseña por correo ---

    public static final int MINUTOS_RECUPERACION = 30;
    private static final String ENLACE_INVALIDO = "El enlace no es válido o ya venció. Pide uno nuevo.";
    private final SecureRandom azar = new SecureRandom();

    public record Restablecida(String error, String email) {}

    /**
     * Crea un enlace de un solo uso que vence en 30 minutos y reemplaza al anterior.
     * Devuelve el token en claro, que solo viaja al correo; en la base queda su hash.
     */
    public String nuevoEnlaceRecuperacion(Usuario usuario) {
        byte[] bytes = new byte[32];
        azar.nextBytes(bytes);
        String token = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
        usuario.setResetHash(hash(token));
        usuario.setResetExpira(new Date(System.currentTimeMillis() + MINUTOS_RECUPERACION * 60_000L));
        usuarioRepository.save(usuario);
        return token;
    }

    /** Cambia la contraseña con el enlace del correo y lo deja inutilizable. */
    public Restablecida restablecer(String token, String nueva) {
        if (token == null || token.isBlank() || token.length() > 100) {
            return new Restablecida(ENLACE_INVALIDO, null);
        }
        Optional<Usuario> encontrado = usuarioRepository.findByResetHash(hash(token));
        if (encontrado.isEmpty() || encontrado.get().getResetExpira() == null
                || encontrado.get().getResetExpira().before(new Date())) {
            return new Restablecida(ENLACE_INVALIDO, null);
        }
        Usuario usuario = encontrado.get();
        String problema = problemaClaveNueva(usuario, nueva);
        if (problema != null) {
            return new Restablecida(problema, null);
        }
        usuario.setPassword(passwordEncoder.encode(nueva));
        usuario.setDebeCambiarClave(false);
        usuario.setResetHash(null);
        usuario.setResetExpira(null);
        usuarioRepository.save(usuario);
        return new Restablecida(null, usuario.getEmail());
    }

    static String hash(String token) {
        try {
            byte[] resumen = MessageDigest.getInstance("SHA-256").digest(token.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(resumen);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Devuelve el problema, o null si la clave nueva se guardó. */
    public String cambiarClave(Usuario usuario, String actual, String nueva) {
        if (!claveCorrecta(usuario, actual)) {
            return "La contraseña actual no es correcta";
        }
        String problema = problemaClaveNueva(usuario, nueva);
        if (problema != null) {
            return problema;
        }
        usuario.setPassword(passwordEncoder.encode(nueva));
        usuario.setDebeCambiarClave(false);
        usuario.setResetHash(null);
        usuario.setResetExpira(null);
        usuarioRepository.save(usuario);
        return null;
    }
}
