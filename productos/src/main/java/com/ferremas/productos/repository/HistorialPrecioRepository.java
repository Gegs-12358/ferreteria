package com.ferremas.productos.repository;

import com.ferremas.productos.model.HistorialPrecio;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface HistorialPrecioRepository extends JpaRepository<HistorialPrecio, Long> {
    List<HistorialPrecio> findByProductoIdOrderByFechaDescIdDesc(Long productoId);
}
