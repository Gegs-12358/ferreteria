// Evita que un texto guardado por un usuario se ejecute como HTML
function escaparHtml(texto) {
  const div = document.createElement('div');
  div.textContent = texto ?? '';
  return div.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

// Cada usuario tiene su propio carrito en este navegador; quien no inició sesión usa el de "invitado"
function claveCarrito() {
  const usuario = (document.body && document.body.dataset.usuario) || 'invitado';
  return 'carritoFerremas:' + usuario;
}

// Cabeceras para escribir en esta misma web: Django exige el token CSRF
function cabecerasSeguras(extra) {
  return { 'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content, ...(extra || {}) };
}

// POST a esta misma web, con la protección CSRF de Django
function postSeguro(url, datos) {
  return fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content
    },
    body: JSON.stringify(datos || {})
  });
}

async function obtenerValorDolar() {
  try {
    const res = await fetch('https://mindicador.cl/api/dolar');
    const data = await res.json();
    return data.serie[0].valor;
  } catch {
    return 1000;
  }
}

function formatearCLP(valor) {
  return 'CLP $' + valor.toLocaleString('es-CL');
}
function formatearUSD(valor) {
  return 'USD $' + valor.toFixed(2);
}

async function actualizarPreciosMoneda() {
  const moneda = localStorage.getItem('moneda') || 'clp';
  let valorDolar = 1;
  if (moneda === 'usd') valorDolar = await obtenerValorDolar();

  document.querySelectorAll('.precio-multi').forEach(function(span) {
    const precioCLP = parseFloat(span.dataset.precioClp);
    const precioUSD = parseFloat(span.dataset.precioUsd);

    if (moneda === 'usd') {
      let mostrarUSD = !isNaN(precioUSD) && precioUSD ? precioUSD : (precioCLP / valorDolar);
      span.innerHTML = formatearUSD(mostrarUSD);
    } else {
      span.innerHTML = formatearCLP(precioCLP);
    }
  });
}

document.addEventListener('DOMContentLoaded', function() {
  const selector = document.getElementById('selector-moneda');
  if (selector) {
    selector.value = localStorage.getItem('moneda') || 'clp';
    selector.addEventListener('change', function() {
      localStorage.setItem('moneda', selector.value);
      actualizarPreciosMoneda();
    });
  }
  actualizarPreciosMoneda();
});