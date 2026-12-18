package com.ferremas.auth.repository;

import com.ferremas.auth.model.Usuario;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface UsuarioRepository extends JpaRepository<Usuario, UUID> {
    Optional<Usuario> findByEmail(String email);

    Optional<Usuario> findByResetHash(String resetHash);

    List<Usuario> findByCorreoPersonal(String correoPersonal);
}
