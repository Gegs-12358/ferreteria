package com.ferremas.productos.controller;

import com.ferremas.productos.model.Producto;
import com.ferremas.productos.repository.ProductoRepository;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/productos")
public class ProductoController {
    private final ProductoRepository productoRepository;

    public ProductoController(ProductoRepository productoRepository) {
        this.productoRepository = productoRepository;
    }

    @GetMapping
    public List<Producto> getAll() {
        return productoRepository.findAll();
    }

    @PostMapping(consumes = { "multipart/form-data" })
    public Producto create(
            @RequestParam("nombre") String nombre,
            @RequestParam(value = "descripcion", required = false) String descripcion,
            @RequestParam("precio") BigDecimal precio,
            @RequestParam(value = "precioOferta", required = false) BigDecimal precioOferta,
            @RequestParam("stock") Integer stock,
            @RequestParam("estado") String estado,
            @RequestParam("categoriaId") Long categoriaId,
            @RequestParam(value = "marca", required = false) String marca,
            @RequestParam(value = "modelo", required = false) String modelo,
            @RequestParam(value = "codigoBarras", required = false) String codigoBarras,
            @RequestParam(value = "proveedor", required = false) String proveedor,
            @RequestParam(value = "color", required = false) String color,
            @RequestParam(value = "tamano", required = false) String tamano,
            @RequestParam(value = "unidadMedida", required = false) String unidadMedida,
            @RequestParam(value = "ubicacion", required = false) String ubicacion,
            @RequestParam(value = "oferta", required = false, defaultValue = "0") String oferta,
            @RequestParam(value = "destacado", required = false, defaultValue = "0") String destacado,
            @RequestParam(value = "imagen", required = false) MultipartFile imagen) throws IOException {

        Producto producto = new Producto();
        producto.setNombre(nombre);
        producto.setDescripcion(descripcion);
        producto.setPrecio(precio);
        producto.setPrecioOferta(precioOferta);
        producto.setStock(stock);
        producto.setEstado(estado);
        producto.setCategoriaId(categoriaId);
        producto.setMarca(marca);
        producto.setModelo(modelo);
        producto.setCodigoBarras(codigoBarras);
        producto.setProveedor(proveedor);
        producto.setColor(color);
        producto.setTamano(tamano);
        producto.setUnidadMedida(unidadMedida);
        producto.setUbicacion(ubicacion);
        producto.setOferta("1".equals(oferta));
        producto.setDestacado("1".equals(destacado));

        if (imagen != null && !imagen.isEmpty()) {
            producto.setImagen(imagen.getBytes());
        }

        return productoRepository.save(producto);
    }

    @GetMapping("/{id}")
    public ResponseEntity<Producto> getById(@PathVariable Long id) {
        return ResponseEntity.of(productoRepository.findById(id));
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> delete(@PathVariable Long id) {
        if (!productoRepository.existsById(id)) {
            return ResponseEntity.notFound().build();
        }
        productoRepository.deleteById(id);
        return ResponseEntity.noContent().build();
    }

    @PutMapping(value = "/{id}", consumes = { "multipart/form-data" })
    public ResponseEntity<Producto> update(
            @PathVariable Long id,
            @RequestParam("nombre") String nombre,
            @RequestParam(value = "descripcion", required = false) String descripcion,
            @RequestParam("precio") BigDecimal precio,
            @RequestParam(value = "precioOferta", required = false) BigDecimal precioOferta,
            @RequestParam("stock") Integer stock,
            @RequestParam("estado") String estado,
            @RequestParam("categoriaId") Long categoriaId,
            @RequestParam(value = "marca", required = false) String marca,
            @RequestParam(value = "modelo", required = false) String modelo,
            @RequestParam(value = "codigoBarras", required = false) String codigoBarras,
            @RequestParam(value = "proveedor", required = false) String proveedor,
            @RequestParam(value = "color", required = false) String color,
            @RequestParam(value = "tamano", required = false) String tamano,
            @RequestParam(value = "unidadMedida", required = false) String unidadMedida,
            @RequestParam(value = "ubicacion", required = false) String ubicacion,
            @RequestParam(value = "oferta", required = false, defaultValue = "0") String oferta,
            @RequestParam(value = "destacado", required = false, defaultValue = "0") String destacado,
            @RequestParam(value = "imagen", required = false) MultipartFile imagen) throws IOException {

        Producto producto = productoRepository.findById(id).orElse(null);
        if (producto == null) return ResponseEntity.notFound().build();

        producto.setNombre(nombre);
        producto.setDescripcion(descripcion);
        producto.setPrecio(precio);
        producto.setPrecioOferta(precioOferta);
        producto.setStock(stock);
        producto.setEstado(estado);
        producto.setCategoriaId(categoriaId);
        producto.setMarca(marca);
        producto.setModelo(modelo);
        producto.setCodigoBarras(codigoBarras);
        producto.setProveedor(proveedor);
        producto.setColor(color);
        producto.setTamano(tamano);
        producto.setUnidadMedida(unidadMedida);
        producto.setUbicacion(ubicacion);
        producto.setOferta("1".equals(oferta));
        producto.setDestacado("1".equals(destacado));

        if (imagen != null && !imagen.isEmpty()) {
            producto.setImagen(imagen.getBytes());
        }

        return ResponseEntity.ok(productoRepository.save(producto));
    }

    @PatchMapping(value = "/{id}", consumes = { "multipart/form-data" })
    public ResponseEntity<Producto> partialUpdate(
            @PathVariable Long id,
            @RequestParam("nombre") String nombre,
            @RequestParam(value = "descripcion", required = false) String descripcion,
            @RequestParam("precio") BigDecimal precio,
            @RequestParam(value = "precioOferta", required = false) BigDecimal precioOferta,
            @RequestParam("stock") Integer stock,
            @RequestParam("estado") String estado,
            @RequestParam("categoriaId") Long categoriaId,
            @RequestParam(value = "marca", required = false) String marca,
            @RequestParam(value = "modelo", required = false) String modelo,
            @RequestParam(value = "codigoBarras", required = false) String codigoBarras,
            @RequestParam(value = "proveedor", required = false) String proveedor,
            @RequestParam(value = "color", required = false) String color,
            @RequestParam(value = "tamano", required = false) String tamano,
            @RequestParam(value = "unidadMedida", required = false) String unidadMedida,
            @RequestParam(value = "ubicacion", required = false) String ubicacion,
            @RequestParam(value = "oferta", required = false, defaultValue = "0") String oferta,
            @RequestParam(value = "destacado", required = false, defaultValue = "0") String destacado,
            @RequestParam(value = "imagen", required = false) MultipartFile imagen) throws IOException {

        Producto producto = productoRepository.findById(id).orElse(null);
        if (producto == null) return ResponseEntity.notFound().build();

        producto.setNombre(nombre);
        producto.setDescripcion(descripcion);
        producto.setPrecio(precio);
        producto.setPrecioOferta(precioOferta);
        producto.setStock(stock);
        producto.setEstado(estado);
        producto.setCategoriaId(categoriaId);
        producto.setMarca(marca);
        producto.setModelo(modelo);
        producto.setCodigoBarras(codigoBarras);
        producto.setProveedor(proveedor);
        producto.setColor(color);
        producto.setTamano(tamano);
        producto.setUnidadMedida(unidadMedida);
        producto.setUbicacion(ubicacion);
        producto.setOferta("1".equals(oferta));
        producto.setDestacado("1".equals(destacado));

        if (imagen != null && !imagen.isEmpty()) {
            producto.setImagen(imagen.getBytes());
        }

        return ResponseEntity.ok(productoRepository.save(producto));
    }

    // Solo lo llama pedidos_ms, con un token de rol SERVICIO
    @PostMapping("/{id}/descontar-stock")
    public ResponseEntity<?> descontarStock(@PathVariable Long id, @RequestParam("cantidad") int cantidad) {
        if (cantidad < 1) {
            return ResponseEntity.badRequest().body(Map.of("error", "La cantidad debe ser mayor que cero"));
        }
        if (productoRepository.descontarStock(id, cantidad) == 0) {
            return ResponseEntity.status(409).body(Map.of("error", "Producto inexistente o sin stock suficiente"));
        }
        return ResponseEntity.ok(Map.of("ok", true));
    }

    @GetMapping("/buscar")
    public List<Producto> buscarProductos(
            @RequestParam(value = "query", required = false, defaultValue = "") String query) {
        if (query.trim().isEmpty()) {
            return List.of();
        }
        Long categoriaId = null;
        try {
            categoriaId = Long.parseLong(query);
        } catch (NumberFormatException ignored) {
        }
        return productoRepository
                .findByNombreContainingIgnoreCaseOrDescripcionContainingIgnoreCaseOrCategoriaIdOrMarcaContainingIgnoreCaseOrCodigoBarrasContainingIgnoreCaseOrProveedorContainingIgnoreCase(
                        query, query, categoriaId, query, query, query);
    }
}