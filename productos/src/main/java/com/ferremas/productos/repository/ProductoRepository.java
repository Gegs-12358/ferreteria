package com.ferremas.productos.repository;

import com.ferremas.productos.model.Producto;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

public interface ProductoRepository extends JpaRepository<Producto, Long> {
    List<Producto> findByNombreContainingIgnoreCaseOrDescripcionContainingIgnoreCaseOrCategoriaIdOrMarcaContainingIgnoreCaseOrCodigoBarrasContainingIgnoreCaseOrProveedorContainingIgnoreCase(
        String nombre,
        String descripcion,
        Long categoriaId,
        String marca,
        String codigoBarras,
        String proveedor
    );

    // Descuenta en una sola operación: dos compras a la vez no pueden dejar el stock negativo
    @Modifying
    @Transactional
    @Query("UPDATE Producto p SET p.stock = p.stock - :cantidad WHERE p.id = :id AND p.stock >= :cantidad")
    int descontarStock(@Param("id") Long id, @Param("cantidad") int cantidad);
}
