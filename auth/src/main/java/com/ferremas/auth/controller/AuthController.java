package com.ferremas.auth.controller;

import com.ferremas.auth.dto.LoginDTO;
import com.ferremas.auth.dto.UsuarioDTO;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.model.Rol;
import com.ferremas.auth.repository.UsuarioRepository;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.security.JwtUtil;
import com.ferremas.auth.service.UsuarioService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.web.bind.annotation.*;

import java.util.*;

@Tag(name = "Usuarios", description = "Registro, inicio de sesión y cuentas")
@RestController
@RequestMapping("/api/auth")
public class AuthController {
    @Autowired
    private UsuarioService usuarioService;
    @Autowired
    private JwtUtil jwtUtil;
    @Autowired
    private UsuarioRepository usuarioRepository;
    @Autowired
    private RolRepository rolRepository;

    private final BCryptPasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    @Operation(summary = "Registra un cliente", description = "Público. Siempre crea el rol CLIENTE. 409 si el correo ya existe.")
    @PostMapping("/registro")
    public ResponseEntity<?> registro(@RequestBody UsuarioDTO dto) {
        String problema = usuarioService.validar(dto, true, null);
        if (problema != null) {
            return ResponseEntity.status(problema.startsWith("Ya existe") ? 409 : 400).body(Map.of("error", problema));
        }
        Usuario usuario = usuarioService.registrar(dto);
        return ResponseEntity.ok(Map.of("usuario", usuario.getEmail()));
    }

    @Operation(summary = "Inicia sesión", description = "Público. Acepta el correo o el usuario del personal (juan.perez). "
            + "Devuelve el token JWT y si debe cambiar su contraseña.")
    @PostMapping("/login")
    public ResponseEntity<?> login(@RequestBody LoginDTO dto) {
        Optional<Usuario> usuarioOpt = usuarioService.login(dto.email, dto.password);
        if (usuarioOpt.isPresent()) {
            Usuario usuario = usuarioOpt.get();
            String rol = usuario.getRol();
            String token = jwtUtil.generateToken(usuario.getEmail(), usuario.getNombre(), rol, usuario.debeCambiarClave());
            return ResponseEntity.ok(Map.of(
                "token", token,
                "usuario", usuario.getEmail(),
                "nombre", usuario.getNombre() == null ? "" : usuario.getNombre(),
                "rol", rol,
                "cambiar_clave", usuario.debeCambiarClave()
            ));
        }
        return ResponseEntity.status(401).body(Map.of("error", "Credenciales inválidas"));
    }

    /** Cambia la contraseña del usuario del token. Es lo único que permite un token con la clave inicial. */
    @Operation(summary = "Cambia la contraseña propia", description = "Con sesión. Es lo único que permite un token "
            + "con la clave inicial.", security = @SecurityRequirement(name = "token"))
    @PostMapping("/cambiar-clave")
    public ResponseEntity<?> cambiarClave(@RequestBody Map<String, String> datos, Authentication autenticacion) {
        Optional<Usuario> usuarioOpt = usuarioRepository.findByEmail(autenticacion.getName());
        if (usuarioOpt.isEmpty()) {
            return ResponseEntity.status(401).body(Map.of("error", "Sesión inválida"));
        }
        Usuario usuario = usuarioOpt.get();
        String problema = usuarioService.cambiarClave(usuario, datos.get("actual"), datos.get("nueva"));
        if (problema != null) {
            return ResponseEntity.badRequest().body(Map.of("error", problema));
        }
        String token = jwtUtil.generateToken(usuario.getEmail(), usuario.getNombre(), usuario.getRol(), false);
        return ResponseEntity.ok(Map.of("token", token, "mensaje", "Contraseña actualizada"));
    }

    /**
     * Solo SERVICIO (la tienda). Crea el enlace para recuperar la contraseña y le devuelve el token a la tienda,
     * que lo envía por correo. El navegador nunca lo recibe, así que nadie puede saltarse el correo.
     */
    @Operation(summary = "Crea un enlace para recuperar la contraseña", description = "Solo SERVICIO (la tienda, que lo "
            + "envía por correo). Sirve una vez y vence en 30 minutos.", security = @SecurityRequirement(name = "token"))
    @PostMapping("/recuperar")
    public ResponseEntity<?> recuperar(@RequestBody Map<String, String> datos) {
        String identificador = datos.get("email");
        if (identificador == null || identificador.isBlank()) {
            return ResponseEntity.badRequest().body(Map.of("error", "Ingresa tu correo"));
        }
        Optional<Usuario> usuarioOpt = usuarioService.cuentaParaRecuperar(identificador);
        if (usuarioOpt.isEmpty()) {
            return ResponseEntity.status(404).body(Map.of("error", "No hay una cuenta con ese correo"));
        }
        Usuario usuario = usuarioOpt.get();
        String token = usuarioService.nuevoEnlaceRecuperacion(usuario);
        return ResponseEntity.ok(Map.of(
            "token", token,
            "email", usuario.getEmail(),
            "enviar_a", UsuarioService.destinoRecuperacion(usuario),
            "nombre", usuario.getNombre() == null ? "" : usuario.getNombre(),
            "minutos", UsuarioService.MINUTOS_RECUPERACION
        ));
    }

    /** Solo SERVICIO (la tienda). Cambia la contraseña con el token del correo, que sirve una sola vez. */
    @Operation(summary = "Cambia la contraseña con el enlace del correo", description = "Solo SERVICIO.", security = @SecurityRequirement(name = "token"))
    @PostMapping("/restablecer")
    public ResponseEntity<?> restablecer(@RequestBody Map<String, String> datos) {
        UsuarioService.Restablecida resultado = usuarioService.restablecer(datos.get("token"), datos.get("nueva"));
        if (resultado.error() != null) {
            return ResponseEntity.badRequest().body(Map.of("error", resultado.error()));
        }
        return ResponseEntity.ok(Map.of("mensaje", "Contraseña restablecida", "email", resultado.email()));
    }

    @Operation(summary = "Da de baja del newsletter", description = "Solo SERVICIO (la tienda, desde el enlace del "
            + "correo). Responde lo mismo exista o no la cuenta.", security = @SecurityRequirement(name = "token"))
    @PostMapping("/newsletter/baja")
    public ResponseEntity<?> bajaNewsletter(@RequestBody Map<String, String> datos) {
        String email = UsuarioService.limpiarCorreo(datos.get("email"));
        if (email != null) {
            usuarioRepository.findByEmail(email).ifPresent(usuario -> {
                usuario.setNewsletter(false);
                usuarioRepository.save(usuario);
            });
        }
        return ResponseEntity.ok(Map.of("mensaje", "Listo"));
    }

    @Operation(summary = "Correo del token", description = "Con sesión.", security = @SecurityRequirement(name = "token"))
    @GetMapping("/usuario")
    public ResponseEntity<?> usuario(@RequestHeader("Authorization") String authHeader) {
        String token = authHeader.replace("Bearer ", "");
        if (jwtUtil.validateToken(token)) {
            String email = jwtUtil.extractEmail(token);
            return ResponseEntity.ok(Map.of("email", email));
        }
        return ResponseEntity.status(401).body(Map.of("error", "Token inválido"));
    }

    /** Solo ADMIN (SecurityConfig). Crea un usuario con su rol y una contraseña temporal. */
    @Operation(summary = "Crea una cuenta del personal", description = "ADMIN. La contraseña es temporal: debe "
            + "cambiarse en el primer inicio de sesión.", security = @SecurityRequirement(name = "token"))
    @PostMapping("/usuarios")
    public ResponseEntity<?> crearUsuario(@RequestBody UsuarioDTO dto) {
        String problema = usuarioService.validar(dto, true, null);
        if (problema != null) {
            return ResponseEntity.status(problema.startsWith("Ya existe") ? 409 : 400).body(Map.of("error", problema));
        }
        String nombreRol = dto.rol == null || dto.rol.isBlank() ? "CLIENTE" : dto.rol.trim().toUpperCase();
        Optional<Rol> rol = rolRepository.findByNombre(nombreRol);
        if (rol.isEmpty()) {
            return ResponseEntity.badRequest().body(Map.of("error", "Rol no válido"));
        }
        Usuario usuario = usuarioService.crearPorAdmin(dto, rol.get());
        return ResponseEntity.status(201).body(Map.of("id", usuario.getId(), "email", usuario.getEmail(), "rol", usuario.getRol()));
    }

    @Operation(summary = "Lista las cuentas", description = "ADMIN. Nunca incluye contraseñas.", security = @SecurityRequirement(name = "token"))
    @GetMapping("/usuarios")
    public List<Usuario> listarUsuarios() {
        return usuarioRepository.findAll();
    }

    @Operation(summary = "Ficha de una cuenta", description = "ADMIN.", security = @SecurityRequirement(name = "token"))
    @GetMapping("/usuarios/{id}")
    public ResponseEntity<?> getUsuarioById(@PathVariable UUID id) {
        Optional<Usuario> usuario = usuarioRepository.findById(id);
        if (usuario.isPresent()) {
            return ResponseEntity.ok(usuario.get());
        }
        return ResponseEntity.status(404).body(Map.of("error", "Usuario no encontrado"));
    }

    @Operation(summary = "Elimina una cuenta", description = "ADMIN.", security = @SecurityRequirement(name = "token"))
    @DeleteMapping("/usuarios/{id}")
    public ResponseEntity<?> deleteUsuario(@PathVariable UUID id) {
        if (usuarioRepository.existsById(id)) {
            usuarioRepository.deleteById(id);
            return ResponseEntity.ok(Map.of("mensaje", "Usuario eliminado"));
        }
        return ResponseEntity.status(404).body(Map.of("error", "Usuario no encontrado"));
    }

    @Operation(summary = "Edita una cuenta", description = "ADMIN. Si trae contraseña, queda como temporal.", security = @SecurityRequirement(name = "token"))
    @PutMapping("/usuarios/{id}")
    public ResponseEntity<?> updateUsuario(@PathVariable UUID id, @RequestBody UsuarioDTO dto) {
        Optional<Usuario> usuarioOpt = usuarioRepository.findById(id);
        if (usuarioOpt.isPresent()) {
            String problema = usuarioService.validar(dto, false, id);
            if (problema != null) {
                return ResponseEntity.status(problema.startsWith("Ya existe") ? 409 : 400).body(Map.of("error", problema));
            }
            Usuario usuario = usuarioOpt.get();
            usuario.setNombre(dto.nombre);
            usuario.setApellido(dto.apellido);
            usuario.setEmail(dto.email.trim().toLowerCase());
            usuario.setTelefono(dto.telefono);
            usuario.setFechaNacimiento(dto.fechaNacimiento);
            usuario.setDireccion(dto.direccion);
            usuario.setTipoCliente(dto.tipoCliente);
            usuario.setNewsletter(dto.newsletter);
            usuario.setCorreoPersonal(UsuarioService.limpiarCorreo(dto.correoPersonal));

            // Solo actualiza la contraseña si se envió una no vacía. La que pone el admin es temporal.
            if (dto.password != null && !dto.password.trim().isEmpty()) {
                usuario.setPassword(passwordEncoder.encode(dto.password));
                usuario.setDebeCambiarClave(true);
            }

            // Actualizar rol
            if (dto.rol != null && !dto.rol.isEmpty()) {
                Rol nuevoRol = rolRepository.findByNombre(dto.rol).orElse(null);
                if (nuevoRol != null) {
                    usuario.getRoles().clear();
                    usuario.getRoles().add(nuevoRol);
                }
            }

            usuarioRepository.save(usuario);
            return ResponseEntity.ok(Map.of("mensaje", "Usuario actualizado correctamente"));
        }
        return ResponseEntity.status(404).body(Map.of("error", "Usuario no encontrado"));
    }
}