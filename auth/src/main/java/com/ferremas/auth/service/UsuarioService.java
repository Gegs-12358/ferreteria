package com.ferremas.auth.service;

import com.ferremas.auth.dto.UsuarioDTO;
import com.ferremas.auth.model.Rol;
import com.ferremas.auth.model.Usuario;
import com.ferremas.auth.repository.RolRepository;
import com.ferremas.auth.repository.UsuarioRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;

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

        Rol rol = rolRepository.findByNombre("CLIENTE").orElseGet(() -> {
            Rol nuevoRol = new Rol();
            nuevoRol.setNombre("CLIENTE");
            return rolRepository.save(nuevoRol);
        });
        usuario.getRoles().add(rol);

        return usuarioRepository.save(usuario);
    }

    public Optional<Usuario> login(String email, String password) {
        if (email == null || password == null) {
            return Optional.empty();
        }
        return usuarioRepository.findByEmail(email.trim().toLowerCase())
                .filter(usuario -> passwordEncoder.matches(password, usuario.getPassword()));
    }
}
