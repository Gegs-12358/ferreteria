package com.ferremas.productos.model;

import jakarta.persistence.*;

import java.math.BigDecimal;
import java.sql.Timestamp;

/** Un cambio de precio de un producto: qué precio tenía, cuál quedó, quién lo cambió y cuándo. */
@Entity
@Table(name = "historial_precio", indexes = @Index(name = "idx_historial_producto", columnList = "producto_id"))
public class HistorialPrecio {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "producto_id", nullable = false)
    private Long productoId;

    @Column(name = "precio_anterior", precision = 10, scale = 2)
    private BigDecimal precioAnterior;  // null en el precio con que se creó el producto

    @Column(name = "precio_nuevo", precision = 10, scale = 2, nullable = false)
    private BigDecimal precioNuevo;

    @Column(name = "oferta_anterior", precision = 10, scale = 2)
    private BigDecimal precioOfertaAnterior;

    @Column(name = "oferta_nueva", precision = 10, scale = 2)
    private BigDecimal precioOfertaNuevo;

    @Column(length = 150)
    private String usuario;

    @Column(nullable = false)
    private Timestamp fecha;

    protected HistorialPrecio() {
    }

    public HistorialPrecio(Long productoId, BigDecimal precioAnterior, BigDecimal precioNuevo,
                           BigDecimal precioOfertaAnterior, BigDecimal precioOfertaNuevo, String usuario) {
        this.productoId = productoId;
        this.precioAnterior = precioAnterior;
        this.precioNuevo = precioNuevo;
        this.precioOfertaAnterior = precioOfertaAnterior;
        this.precioOfertaNuevo = precioOfertaNuevo;
        this.usuario = usuario;
        this.fecha = new Timestamp(System.currentTimeMillis());
    }

    public Long getId() { return id; }
    public Long getProductoId() { return productoId; }
    public BigDecimal getPrecioAnterior() { return precioAnterior; }
    public BigDecimal getPrecioNuevo() { return precioNuevo; }
    public BigDecimal getPrecioOfertaAnterior() { return precioOfertaAnterior; }
    public BigDecimal getPrecioOfertaNuevo() { return precioOfertaNuevo; }
    public String getUsuario() { return usuario; }
    public Timestamp getFecha() { return fecha; }
}
